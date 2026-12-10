"""Replay field compatibility against typed, authorized Dogstack evidence."""

from copy import deepcopy
import os
from pathlib import Path
import unittest

from dogstack.store import import_snapshot, promote_snapshot

from bloodhound.knowledge import Version, connect
from bloodhound_report.adapter import DogstackAdapter, Selection
from bloodhound_report.demo import DEFAULTS
from bloodhound_report.investigation import Investigation
from bloodhound_report.report import Report
from bloodhound_report.server import ReportApplication
from dogstack_replay import ADMIN_ENV, public_database, public_snapshots

PROVIDER = "catalog@1.0.0"
SUMMARY = "summary@1.0.0"
SDK = "sdk-title@1.0.0"


@unittest.skipUnless(os.environ.get(ADMIN_ENV), f"請設定 {ADMIN_ENV}")
class FieldTypeReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshots = public_snapshots()
        cls.adapter, _, cls.ci, _, _ = cls.enterClassContext(public_database(cls.snapshots))

    def test_known_type_compatibility_and_incompatibility_include_both_versions(self):
        for new_type, status in (("string", "excluded"), ("boolean", "affected")):
            with self.subTest(new_type=new_type):
                fields = {**DEFAULTS, "snapshots": f"{PROVIDER}, {SUMMARY}", "kind": "type_change",
                          "new_type": new_type}
                query = Investigation.from_form(fields)
                report = Report(self.adapter.analyze(query.selection, query.change))
                path, = report.paths.values()
                self.assertEqual(path.row["status"], status)
                self.assertEqual(path.row["type_evidence"], {
                    "before": "java.lang.String", "after": new_type, "consumer": "java.lang.String",
                })
                self.assertTrue(any(ref.snapshot == PROVIDER and Path(ref.file).name == "CatalogService.java"
                                    for ref in path.evidence))
                self.assertTrue(any(ref.snapshot == SUMMARY and Path(ref.file).name == "SummaryService.java"
                                    for ref in path.evidence))
                code, html = ReportApplication(self.adapter).submit(fields)
                self.assertEqual(code, 200)
                self.assertIn("型別相容性", html)
                self.assertIn("CatalogService.java", html)

    def test_enum_change_uses_typed_schema_for_acceptance_rejection_and_unknown(self):
        query = Investigation.from_form({
            **DEFAULTS, "snapshots": f"{PROVIDER}, {SDK}", "kind": "add_enum_value",
            "field": "availability", "enum_value": "SOLD_OUT",
        })
        for value, reason in (("SOLD_OUT", "enum_value_accepted"), ("BACKORDERED", "strict_enum_rejection")):
            with self.subTest(value=value):
                report = self.adapter.analyze(query.selection, dict(query.change, value=value))
                result, = report["results"]
                self.assertEqual(result["reason"], reason)
                self.assertEqual(result["type_evidence"]["consumer"], 'enum:["AVAILABLE","SOLD_OUT"]')

        snapshot = deepcopy(self.snapshots[PROVIDER])
        snapshot["commit"] = "f" * 40
        field = next(row for row in snapshot["entities"] if row.get("path") == "availability")
        field["type"] = "string"
        with connect(self.ci["catalog"]) as connection:
            ref = import_snapshot(connection, snapshot)
            promote_snapshot(connection, ref.service, ref.commit)
        adapter = DogstackAdapter(
            versions={**self.adapter.versions, PROVIDER: Version("catalog", ref.commit)},
            dsn=self.adapter.dsn, identity=self.adapter.identity,
        )
        report = adapter.analyze(Selection((PROVIDER, SDK)), dict(query.change, value="BACKORDERED"))
        result, = report["results"]
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["type_evidence"]["before"], "string")
