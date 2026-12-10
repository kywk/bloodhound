"""Disposable Dogstack database for synthetic Bloodhound replays."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import subprocess
import sys
from uuid import uuid4

import dogstack
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

ADMIN_ENV = "BLOODHOUND_TEST_DSN"
PROJECT = "demo-bh-project"
WORKSPACE = "demo-bh-workspace"
CONSUMER = "demo-bloodhound"
PURPOSE = "impact-analysis"
DATASET = "demo-impact"
ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def database():
    admin_dsn = os.environ[ADMIN_ENV]
    dogstack_root = Path(os.environ.get("BLOODHOUND_DOGSTACK_ROOT", Path(dogstack.__file__).resolve().parents[1]))
    migrations = sorted((dogstack_root / "db/migrations").glob("V*__*.sql"),
                        key=lambda path: tuple(map(int, path.name[1:].split("__")[0].split("."))))
    if not migrations:
        raise ValueError("請設定 BLOODHOUND_DOGSTACK_ROOT 為含 db/migrations 的 Dogstack checkout。")
    prefix = "bloodhound-p3-" + uuid4().hex[:12]
    name = sql.Identifier(prefix)
    with psycopg.connect(admin_dsn, autocommit=True) as maint:
        maint.execute(sql.SQL("CREATE DATABASE {}").format(name))
        dsn = make_conninfo(admin_dsn, dbname=prefix)
        roles = []
        try:
            with psycopg.connect(dsn, autocommit=True) as admin:
                for migration in migrations:
                    with admin.transaction():
                        admin.execute(migration.read_text(encoding="utf-8"))

                def role(group):
                    user = f"{prefix}-{len(roles)}"
                    password = token_urlsafe()
                    identifier = sql.Identifier(user)
                    admin.execute(sql.SQL("CREATE ROLE {} LOGIN NOBYPASSRLS PASSWORD {}").format(
                        identifier, sql.Literal(password),
                    ))
                    roles.append(identifier)
                    admin.execute(sql.SQL("GRANT {} TO {}").format(sql.Identifier(group), identifier))
                    return user, make_conninfo(dsn, user=user, password=password)

                yield admin, role
        finally:
            maint.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(name))
            for identifier in roles:
                maint.execute(sql.SQL("DROP ROLE {}").format(identifier))


def add_consumer(admin, role, *, consumer=CONSUMER, project=PROJECT, workspace=WORKSPACE, dataset=DATASET):
    name, dsn = role("dogstack_app")
    admin.execute(
        "INSERT INTO consumer (id, project_id, workspace_id, audiences, db_role) VALUES (%s, %s, %s, %s, %s)",
        (consumer, project, workspace, ["staff"], name),
    )
    admin.execute("INSERT INTO dataset_reader VALUES (%s, %s, %s)", (dataset, consumer, PURPOSE))
    return dsn


def add_service(admin, role, service, dataset=DATASET):
    name, dsn = role("dogstack_ci")
    admin.execute("INSERT INTO service (id, dataset_id, ci_role) VALUES (%s, %s, %s)", (service, dataset, name))
    return dsn


def cli(dsn, *args, reader=None):
    result = subprocess.run(
        [sys.executable, "-m", "dogstack", *args],
        env={**os.environ, "DOGSTACK_DSN": dsn, **(reader or {})},
        capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)


def import_snapshots(admin, role, snapshots, *, datasets=None):
    from dogstack.store import import_snapshot, promote_snapshot

    dsns = {}
    refs = {}
    for handle, snapshot in snapshots.items():
        service = snapshot["service"]
        if service not in dsns:
            dsns[service] = add_service(admin, role, service, (datasets or {}).get(service, DATASET))
        with psycopg.connect(dsns[service], autocommit=True) as connection:
            ref = import_snapshot(connection, snapshot)
            promote_snapshot(connection, ref.service, ref.commit)
        refs[handle] = ref
    return refs, dsns


def public_snapshots():
    from bloodhound.extractor import extract_java_snapshots
    from bloodhound_report.demo import demo_commit

    config = json.loads((ROOT / "fixtures/bh-01/extract.json").read_text(encoding="utf-8"))
    snapshots = extract_java_snapshots(ROOT, config, config["snapshots"], commit="a" * 40)
    for handle, snapshot in snapshots.items():
        snapshot["commit"] = demo_commit(handle)
    return snapshots


def public_deployments(admin, role, dataset=DATASET, *, environment=None, start=None, end=None, extra=()):
    from dogstack.deployment import record_deployment
    from bloodhound_report.demo import ARCHIVE, DEMO_DEPLOYMENT, demo_versions

    versions = demo_versions()
    archive = versions[ARCHIVE]
    # The public replay has an authorized deployment without a release.
    if not admin.execute("SELECT 1 FROM service WHERE id=%s", (archive.service,)).fetchone():
        add_service(admin, role, archive.service, dataset)
    chosen = ("catalog@1.0.0", "summary@1.0.0", "summary@2.0.0", "sdk-proxy@1.0.0", ARCHIVE, *extra)
    for handle in chosen:
        version = versions[handle]
        record_deployment(
            admin, environment=environment or DEMO_DEPLOYMENT.environment,
            service=version.service, artifact=handle, commit=version.commit,
            started_at=start or DEMO_DEPLOYMENT.at, ended_at=end, instance=handle,
        )


@contextmanager
def public_database(snapshots=None):
    from bloodhound_report.demo import demo_adapter

    with database() as (admin, role):
        admin.execute("INSERT INTO dataset VALUES (%s, 'demo-owner')", (DATASET,))
        dsn = add_consumer(admin, role)
        refs, ci = import_snapshots(admin, role, public_snapshots() if snapshots is None else snapshots)
        public_deployments(admin, role)
        yield demo_adapter(dsn), refs, ci, admin, role
