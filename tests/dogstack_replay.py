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
