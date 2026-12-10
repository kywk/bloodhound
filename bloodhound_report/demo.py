"""Select the preloaded synthetic Bloodhound replay."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path

from bloodhound.knowledge import Deployment, Version, reader_from_grant

from .adapter import DogstackAdapter


DEFAULTS = {
    "provider": "catalog@1.0.0",
    "protocol": "http",
    "operation": "GET /catalog/v1/items/{itemId}",
    "version": "v1",
    "kind": "remove",
    "direction": "response",
    "field": "location",
    "scope": "snapshots",
    "snapshots": ", ".join((
        "catalog@1.0.0", "summary@1.0.0", "search@1.0.0", "title@1.0.0", "dynamic@1.0.0",
    )),
}
DEMO_CONSUMER = "demo-bloodhound"
DEMO_PROJECT = "demo-bh-project"
DEMO_WORKSPACE = "demo-bh-workspace"
DEMO_DEPLOYMENT = Deployment("demo-parallel", datetime(2026, 11, 30, tzinfo=UTC))
ARCHIVE = "archive@1.0.0"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "bh-01"


def demo_commit(handle):
    return sha256(handle.encode()).hexdigest()[:40]


def demo_versions():
    config = json.loads((FIXTURE / "extract.json").read_text(encoding="utf-8"))
    return {
        **{handle: Version(profile["service"], demo_commit(handle)) for handle, profile in config["snapshots"].items()},
        ARCHIVE: Version("archive", demo_commit(ARCHIVE), DEMO_DEPLOYMENT),
    }


def demo_grant(*, user="demo-reader", project=DEMO_PROJECT, workspace=DEMO_WORKSPACE):
    return {
        "user_id": user, "project": project, "workspace": workspace, "task": "demo-impact",
        "expires_at": (datetime.now(UTC) + timedelta(hours=8)).isoformat(),
    }


def demo_adapter(dsn):
    versions = demo_versions()
    return DogstackAdapter(
        versions=versions, services=dict.fromkeys(item.service for item in versions.values()), dsn=dsn,
        identity=reader_from_grant(demo_grant(), DEMO_CONSUMER),
    )
