"""Send and reconcile saved explanations independently of the report request."""

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
from threading import Event, Thread
from time import time

from .access import FileAccess, Reader, ReaderAccess, Tenant
from .evidence import digest
from .explanation import Explanation, evidence_packet, validate_reply
from .gateway import GatewayError, is_id
from .job_store import Job, JobStore, SavedReport
from .report import Report, ReportPath


_FINAL = {"succeeded", "failed", "cancelled"}
_MAX_RESULT = 64 * 1024


def result_metadata(task_id: str, task_input: dict) -> dict:
    return {
        "schema_version": 1,
        "task_id": task_id,
        "report_id": task_input["report_id"],
        "path_id": task_input["path"]["id"],
        "input_digest": task_input["input_digest"],
    }


class ResultDirectory:
    """Resolve opaque Corgi references inside the host's per-tenant result directory."""

    def __init__(self, root: Path):
        self.root = root.resolve()

    def path(self, tenant_id: str, result_ref: str) -> Path:
        if not is_id(tenant_id) or not is_id(result_ref):
            raise ValueError("結果參照格式不符。")
        name = hashlib.sha256(result_ref.encode("ascii")).hexdigest() + ".json"
        return self.root / tenant_id / name

    def read(self, tenant_id: str, result_ref: str) -> object:
        path = self.path(tenant_id, result_ref)
        if path.resolve() != path:
            raise ValueError("結果檔須位於租戶的結果目錄內。")
        with path.open("rb") as stream:
            body = stream.read(_MAX_RESULT + 1)
        if len(body) > _MAX_RESULT:
            raise ValueError("結果超過可接受的大小。")
        return json.loads(body.decode("utf-8"))


class Background:
    def __init__(self, store: JobStore, access: FileAccess, results: ResultDirectory, *, enabled=True):
        self.store = store
        self.access = access
        self.results = results
        self.enabled = enabled

    def enqueue(
        self, reader: Reader, saved: SavedReport, path: ReportPath, access: ReaderAccess,
    ) -> Explanation | None:
        if not self.enabled or not access.may_dispatch:
            return Explanation("disabled")
        packet = evidence_packet(path, saved.analysis["change"], access.grants)
        if not packet["evidence"]:
            return Explanation("no_evidence")
        task_input = {"schema_version": 1, "report_id": saved.id, **packet}
        task_input["input_digest"] = "sha256:" + digest(task_input)
        self.store.enqueue(saved.id, path.id, self.access.tenants[reader.tenant_id].binding, task_input, time())
        return None

    def explanations(
        self, reader: Reader, saved: SavedReport, report: Report, access: ReaderAccess,
    ) -> dict[str, Explanation]:
        if not self.enabled:
            return {}
        return {
            job.path_id: self._explanation(job, report.paths[job.path_id], reader, access)
            for job in self.store.jobs(saved.id) if job.path_id in report.paths
        }

    def _explanation(self, job: Job, path: ReportPath, reader: Reader, access: ReaderAccess) -> Explanation:
        if not self._permitted(job, path, self.access.tenants.get(reader.tenant_id), access):
            return Explanation("restricted")
        if job.status != "succeeded":
            return Explanation(job.status)
        if not job.result_ref:
            return Explanation("invalid")
        try:
            result = self.results.read(reader.tenant_id, job.result_ref)
        except OSError:
            return Explanation("result_pending")
        except (ValueError, RuntimeError):
            return Explanation("invalid")
        expected = result_metadata(job.task_id, job.input)
        if (not isinstance(result, dict) or result.keys() != expected.keys() | {"output"}
                or type(result.get("schema_version")) is not int
                or any(result[key] != value for key, value in expected.items())):
            return Explanation("invalid")
        return validate_reply(result["output"], job.input)

    @staticmethod
    def _permitted(job: Job, path: ReportPath | None, tenant: Tenant | None, access: ReaderAccess) -> bool:
        if not access.may_dispatch or path is None or tenant is None:
            return False
        if job.binding.destination() != tenant.binding.destination():
            return False
        if job.task_id is None and job.binding != tenant.binding:
            return False
        current = {ref.id: access.grants.read(ref) for ref in path.evidence}
        return all(current.get(item["id"]) == item["excerpt"] for item in job.input["evidence"])

    def tick(self, now: float | None = None):
        if not self.enabled:
            return
        now = time() if now is None else now
        for reader, job in self.store.due(now):
            self._advance(reader, job, now)

    def _advance(self, reader: Reader, job: Job, now: float):
        saved = self.store.report(job.report_id, reader)
        access = self.access.read(reader)
        tenant = self.access.tenants.get(reader.tenant_id)
        if (saved is None or access is None or not access.can_read(saved.analysis)
                or not self._permitted(job, Report(saved.analysis).paths.get(job.path_id), tenant, access)):
            self.store.update(job, status="restricted", now=now, delay=10)
            return
        client = tenant.client
        if client is None:
            self._retry(job, now, "credential_unavailable")
            return
        try:
            if job.task_id is None:
                task_id = client.submit(reader.user_id, job.payload)
                self.store.update(job, status="submitted", task_id=task_id, now=now, delay=0)
                return
            task = client.task(
                reader.user_id, job.task_id, project_id=job.binding.project_id,
                workspace_id=job.binding.workspace_id, agent_id=job.binding.agent_id,
            )
        except GatewayError as error:
            if error.retryable:
                self._retry(job, now, error.code)
            elif job.task_id is None:
                self.store.update(job, status="rejected", reason=error.code, now=now, delay=None)
            else:
                self.store.update(job, status="restricted", reason=error.code, now=now, delay=10)
            return
        self.store.update(
            job, status=task.status, reason=task.reason, result_ref=task.result_ref, now=now,
            delay=None if task.status in _FINAL else 2,
        )

    def _retry(self, job: Job, now: float, reason: str):
        failures = job.failures + 1
        self.store.update(
            job, status="retrying", reason=reason, now=now,
            delay=min(60, 2 ** min(6, failures)), failures=failures,
        )

    @contextmanager
    def worker(self):
        stop = Event()

        def run():
            while not stop.is_set():
                try:
                    self.tick()
                except sqlite3.Error:
                    # The next pass can reconcile without changing the outbox key.
                    pass
                stop.wait(1)

        thread = Thread(target=run, name="bloodhound-background", daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join(timeout=4)
