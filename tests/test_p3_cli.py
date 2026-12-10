"""Exercise the Bloodhound CLI against the published synthetic Dogstack versions."""

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from bloodhound_report.adapter import Selection
from bloodhound_report.demo import DEMO_CONSUMER, demo_grant
from dogstack_replay import ADMIN_ENV, ROOT, public_database, public_snapshots


@unittest.skipUnless(os.environ.get(ADMIN_ENV), f"請設定 {ADMIN_ENV}")
class DogstackCLIReplayTests(unittest.TestCase):
    def test_change_query_reads_selected_releases_and_grant(self):
        local = ROOT / "local"
        local.mkdir(mode=0o700, exist_ok=True)
        with public_database() as (adapter, refs, *_), TemporaryDirectory(dir=local) as directory:
            change, grant = Path(directory) / "change.json", Path(directory) / "grant.json"
            change.write_text(json.dumps({
                "providerSnapshot": "catalog", "operation": "catalog:GET /catalog/v1/items/{itemId}",
                "kind": "remove", "direction": "response", "field": "location",
            }), encoding="utf-8")
            grant.write_text(json.dumps(demo_grant()), encoding="utf-8")
            summary = f"summary@{refs['summary@1.0.0'].commit}"
            result = subprocess.run(
                [sys.executable, "-B", "-m", "bloodhound", "analyze", "--snapshot", "catalog",
                 "--snapshot", summary, "--snapshot", "search", "--consumer", DEMO_CONSUMER,
                 "--grant", str(grant), "--change", str(change)],
                cwd=ROOT, env={**os.environ, "BLOODHOUND_DSN": adapter.dsn},
                capture_output=True, text=True, check=True,
            )
            report = json.loads(result.stdout)
            self.assertEqual(report["resolution"]["status"], "resolved")
            self.assertEqual({(row["snapshot"], row["status"]) for row in report["results"]},
                             {(summary, "affected"), ("search", "affected")})
            self.assertTrue(all(row["authorization"] for row in report["snapshots"]))
            self.assertEqual({item[0] for row in report["snapshots"] for item in row["authorization"]},
                             {"catalog", "summary", "search"})

    def test_pins_old_provider_field_across_parallel_consumer_versions(self):
        snapshots = public_snapshots()
        old_provider = "catalog@1.0.0"
        latest = deepcopy(snapshots[old_provider])
        latest["commit"] = "c" * 40
        latest["entities"] = [row for row in latest["entities"] if row.get("path") != "location"]
        snapshots["catalog@2.0.0"] = latest
        consumer_versions = ("summary@1.0.0", "summary@2.0.0")
        change = {
            "providerSnapshot": old_provider, "operation": "catalog.item",
            "kind": "remove", "direction": "response", "field": "location",
        }
        with public_database(snapshots) as (adapter, refs, *_):
            report = adapter.analyze(Selection((old_provider, *consumer_versions)), change)
            self.assertEqual({(row["snapshot"], row["status"]) for row in report["results"]}, {
                ("summary@1.0.0", "affected"), ("summary@2.0.0", "excluded"),
            })
            affected = next(row for row in report["results"] if row["status"] == "affected")
            self.assertTrue(any(source["file"].endswith("/SummaryService.java") and source["line"] == 15
                                for source in affected["hops"][0]["evidence"]))
            self.assertEqual({row["commit"] for row in report["snapshots"]},
                             {refs[handle].commit for handle in (old_provider, *consumer_versions)})
            current = adapter.analyze(
                Selection(("catalog", *consumer_versions)), {**change, "providerSnapshot": "catalog"},
            )
            self.assertEqual(current["snapshots"][0]["commit"], latest["commit"])
            self.assertEqual([row["reason"] for row in current["results"]], ["field_not_indexed"])
