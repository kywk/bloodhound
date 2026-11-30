"""Persist saved reports and their Corgi outbox in the site's private SQLite database."""

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

from .access import AgentBinding, Reader
from .evidence import canonical_json, digest


_SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    fields TEXT NOT NULL,
    analysis TEXT NOT NULL,
    UNIQUE (tenant_id, user_id, fingerprint)
);
CREATE TABLE IF NOT EXISTS jobs (
    report_id TEXT NOT NULL REFERENCES reports(id),
    path_id TEXT NOT NULL,
    binding TEXT NOT NULL,
    payload TEXT NOT NULL,
    task_id TEXT,
    status TEXT NOT NULL,
    reason TEXT,
    result_ref TEXT,
    failures INTEGER NOT NULL DEFAULT 0,
    revision INTEGER NOT NULL DEFAULT 0,
    due_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    PRIMARY KEY (report_id, path_id)
);
CREATE INDEX IF NOT EXISTS jobs_due ON jobs(due_at) WHERE due_at IS NOT NULL;
"""


@dataclass(frozen=True)
class SavedReport:
    id: str
    fields: dict
    analysis: dict


@dataclass(frozen=True)
class Job:
    report_id: str
    path_id: str
    binding: AgentBinding
    payload: str
    task_id: str | None
    status: str
    reason: str | None
    result_ref: str | None
    failures: int
    revision: int

    @property
    def input(self) -> dict:
        return json.loads(self.payload)["input"]

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Job":
        return cls(
            row["report_id"], row["path_id"], AgentBinding(**json.loads(row["binding"])),
            row["payload"], row["task_id"], row["status"], row["reason"], row["result_ref"],
            row["failures"], row["revision"],
        )


class JobStore:
    def __init__(self, path: Path):
        self.path = path
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        with self._connection() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def _connection(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    def save(self, reader: Reader, fields: dict, analysis: dict) -> str:
        fingerprint = digest(analysis)
        owner = reader.tenant_id, reader.user_id, fingerprint
        with self._connection() as db:
            db.execute("""
                INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (tenant_id, user_id, fingerprint) DO NOTHING
            """, (uuid4().hex, *owner, canonical_json(fields), canonical_json(analysis)))
            return db.execute("""
                SELECT id FROM reports WHERE tenant_id = ? AND user_id = ? AND fingerprint = ?
            """, owner).fetchone()["id"]

    def report(self, report_id: str, reader: Reader) -> SavedReport | None:
        with self._connection() as db:
            row = db.execute("""
                SELECT * FROM reports WHERE id = ? AND tenant_id = ? AND user_id = ?
            """, (report_id, reader.tenant_id, reader.user_id)).fetchone()
        if row is None:
            return None
        return SavedReport(row["id"], json.loads(row["fields"]), json.loads(row["analysis"]))

    def enqueue(self, report_id: str, path_id: str, binding: AgentBinding, task_input: dict, now: float):
        payload = canonical_json({
            "workspace_id": binding.workspace_id,
            "agent_id": binding.agent_id,
            "input": task_input,
            "idempotency_key": uuid4().hex,
        })
        with self._connection() as db:
            db.execute("""
                INSERT INTO jobs (report_id, path_id, binding, payload, status, due_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'pending', ?, ?, ?)
                ON CONFLICT (report_id, path_id) DO NOTHING
            """, (report_id, path_id, canonical_json(asdict(binding)), payload, now, now, now))

    def jobs(self, report_id: str) -> list[Job]:
        with self._connection() as db:
            return [Job.from_row(row) for row in db.execute(
                "SELECT * FROM jobs WHERE report_id = ?", (report_id,),
            )]

    def due(self, now: float) -> list[tuple[Reader, Job]]:
        with self._connection() as db:
            return [
                (Reader(row["tenant_id"], row["user_id"]), Job.from_row(row))
                for row in db.execute("""
                    SELECT jobs.*, reports.tenant_id, reports.user_id FROM jobs
                    JOIN reports ON reports.id = jobs.report_id
                    WHERE due_at <= ? ORDER BY due_at, report_id, path_id LIMIT 16
                """, (now,))
            ]

    def update(
        self, job: Job, *, status: str, now: float, delay: float | None, reason: str | None = None,
        task_id: str | None = None, result_ref: str | None = None, failures: int = 0,
    ):
        with self._connection() as db:
            # Another worker can observe the same job. The key deduplicates at
            # Gateway and this revision prevents overwriting a newer receipt.
            db.execute("""
                UPDATE jobs SET status = ?, reason = ?, task_id = ?, result_ref = ?, failures = ?,
                    updated_at = ?, due_at = ?, revision = revision + 1
                WHERE report_id = ? AND path_id = ? AND revision = ?
            """, (
                status, reason, task_id or job.task_id, result_ref, failures, now,
                None if delay is None else now + delay, job.report_id, job.path_id, job.revision,
            ))
