"""Exercise the Bloodhound CLI against the published synthetic Dogstack versions."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from bloodhound_report.demo import DEMO_CONSUMER, demo_grant
from dogstack_replay import ADMIN_ENV, ROOT, public_database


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
