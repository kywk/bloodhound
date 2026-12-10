"""Validate the external Java extractor and run one native graph replay."""

from hashlib import sha1
import json
import os
from pathlib import Path
import unittest

from bloodhound.extractor import extract_java_snapshots
from dogstack.snapshot import validate_snapshot

from dogstack_replay import (
    ADMIN_ENV, CONSUMER, DATASET, PROJECT, PURPOSE, ROOT, WORKSPACE, add_consumer, add_service, cli, database,
)


def synthetic_snapshots():
    config = json.loads((ROOT / "fixtures/bh-01/extract.json").read_text(encoding="utf-8"))
    snapshots = extract_java_snapshots(ROOT, config, config["snapshots"], commit="a" * 40)
    for handle, snapshot in snapshots.items():
        # A synthetic version handle stands in for the distinct commit each CI would pass.
        snapshot["commit"] = sha1(handle.encode(), usedforsecurity=False).hexdigest()
    return snapshots


class SnapshotV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshots = synthetic_snapshots()

    def test_all_public_profiles_validate(self):
        for snapshot in self.snapshots.values():
            validate_snapshot(snapshot)
            self.assertEqual(snapshot["schema_version"], 2)
        catalog = self.snapshots["catalog@1.0.0"]
        field = next(entity for entity in catalog["entities"] if entity.get("path") == "availability")
        self.assertEqual(field["type"], 'enum:["AVAILABLE","SOLD_OUT"]')

    @unittest.skipUnless(os.environ.get(ADMIN_ENV), f"請設定 {ADMIN_ENV}")
    def test_cli_import_and_field_consumers(self):
        from tempfile import TemporaryDirectory

        local = ROOT / "local"
        local.mkdir(mode=0o700, exist_ok=True)
        with database() as (admin, role), TemporaryDirectory(dir=local) as directory:
            admin.execute("INSERT INTO dataset VALUES (%s, 'demo-owner')", (DATASET,))
            consumer_dsn = add_consumer(admin, role)
            services = {}
            # Import the older summary last so the native graph selects its release for A.
            for handle, snapshot in sorted(self.snapshots.items(), key=lambda pair: pair[0] == "summary@1.0.0"):
                service = snapshot["service"]
                if service not in services:
                    services[service] = add_service(admin, role, service)
                dsn = services[service]
                path = Path(directory) / f"{handle}.json"
                path.write_text(json.dumps(snapshot), encoding="utf-8")
                imported = cli(dsn, "import", str(path))
                self.assertEqual(imported["status"], "complete")
                self.assertEqual(cli(dsn, "promote", "--service", service, "--commit", snapshot["commit"]), imported)
            args = {
                "DOGSTACK_CONSUMER": CONSUMER, "DOGSTACK_PROJECT": PROJECT, "DOGSTACK_WORKSPACE": WORKSPACE,
                "DOGSTACK_PURPOSE": PURPOSE, "DOGSTACK_USER_ID": "demo-reader",
            }
            result = cli(
                consumer_dsn, "graph", "--service", "catalog", "--kind", "operation",
                "--id", "catalog:GET /catalog/v1/items/{itemId}", "--direction", "outgoing",
                "--field-path", "location", "--relation-kind", "forward", "--relation-kind", "derive",
                "--relation-kind", "read",
                "--max-depth", "1", reader=args,
            )
            relations = [edge for path in result["paths"] for edge in path["relations"]]
            lines = {(Path(evidence["file"]).name, evidence["line"])
                     for relation in relations for evidence in relation["evidence"]}
            self.assertTrue({("SummaryService.java", 15), ("SearchService.java", 20)} <= lines, lines)
