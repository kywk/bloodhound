"""Replay the manually annotated BH-01 fixtures through extraction and analysis."""

import json
import os
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path

from dogstack.store import import_snapshot, promote_snapshot

from bloodhound.knowledge import Version, connect
from bloodhound.snapshot import PROVENANCE, read_provenance
from bloodhound_report.adapter import DogstackAdapter, Selection
from dogstack_replay import ADMIN_ENV, public_database, public_snapshots


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures/bh-01"
CATALOG = "catalog@1.0.0"
SUMMARY = "summary@1.0.0"
SEARCH = "search@1.0.0"
TITLE = "title@1.0.0"
DYNAMIC = "dynamic@1.0.0"
ENTRY = "entry@1.0.0"
RELAY = "relay@1.0.0"
CALLBACK = "relay@2.0.0"
SDK_TITLE = "sdk-title@1.0.0"


def read_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def path_of(row):
    return [
        (hop["to"]["snapshot"], hop["to"].get("path"))
        for hop in row["hops"]
    ]


@unittest.skipUnless(os.environ.get(ADMIN_ENV), f"請設定 {ADMIN_ENV}")
class FixtureAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case_e = read_fixture("case-e.json")
        cls.change = cls.case_e["change"]
        cls.snapshots = public_snapshots()
        cls.adapter, cls.refs, cls.ci, _, _ = cls.enterClassContext(public_database(cls.snapshots))

    def analyze(self, scope, change, **options):
        return self.adapter.analyze(Selection(scope), change, **options)

    def rows_by_consumer(self, report):
        rows = report["results"]
        self.assertEqual(len({row["snapshot"] for row in rows}), len(rows))
        return {row["snapshot"]: row for row in rows}

    def assert_source(self, evidence, filename, code):
        for item in evidence:
            path = Path(item["file"])
            if path.name == filename and "line" in item:
                self.assertFalse(path.is_absolute())
                self.assertNotIn("..", path.parts)
                source_line = (ROOT / path).read_text(encoding="utf-8").splitlines()[item["line"] - 1]
                if code in source_line:
                    return
        self.fail(f"Missing source evidence in {filename} for {code}")

    def test_a_independent_consumers_keep_alias_and_request_sink(self):
        scope = (CATALOG, SUMMARY, SEARCH)
        report = self.analyze(scope, self.change)
        self.assertEqual(report["resolution"]["status"], "resolved")
        rows = self.rows_by_consumer(report)
        self.assertEqual(set(rows), {SUMMARY, SEARCH})
        self.assertEqual({row["status"] for row in rows.values()}, {"affected"})

        summary, = rows[SUMMARY]["hops"]
        search, = rows[SEARCH]["hops"]
        for hop in (summary, search):
            self.assertEqual(hop["from"]["snapshot"], CATALOG)
            self.assertEqual(hop["from"]["path"], ["location"])
            self.assertTrue(hop["call_site"])
        self.assertEqual(summary["to"]["path"], ["region"])
        self.assertNotEqual(summary["call_site"], search["call_site"])
        self.assert_source(summary["evidence"], "SummaryService.java", 'get("location")')
        self.assert_source(summary["evidence"], "SummaryService.java", '"region", region')

        self.assertEqual(search["kind"], "derive")
        self.assertEqual(search["sink"]["direction"], "input")
        self.assertEqual(search["sink"]["path"], ["query", "location"])
        self.assertEqual(rows[SEARCH]["stop"], "request_sink")
        self.assert_source(search["evidence"], "SearchService.java", "URLEncoder.encode")
        self.assert_source(search["evidence"], "SearchService.java", "http.get(indexPath)")

        snapshots = {snapshot["id"]: snapshot for snapshot in report["snapshots"]}
        for snapshot_id in scope:
            self.assertEqual(snapshots[snapshot_id]["commit"], self.refs[snapshot_id].commit)
            self.assertEqual(
                snapshots[snapshot_id]["content_digest"], self.refs[snapshot_id].content_digest,
            )
        self.assertEqual(report, self.analyze(tuple(reversed(scope)), self.change))

    def test_b_exclusion_requires_projection_and_dynamic_key_stays_unknown(self):
        report = self.analyze((CATALOG, SUMMARY, SEARCH, TITLE, DYNAMIC), self.change)
        rows = self.rows_by_consumer(report)
        self.assertEqual(
            {key: row["status"] for key, row in rows.items()},
            {SUMMARY: "affected", SEARCH: "affected", TITLE: "excluded", DYNAMIC: "unknown"},
        )
        evidence = [item for hop in rows[TITLE]["hops"] for item in hop["evidence"]]
        self.assertTrue(any(item.get("projection") == [["title"]] for item in evidence))
        self.assert_source(evidence, "TitleService.java", 'get("title")')
        dynamic_gaps = [gap["evidence"] for gap in report["coverage_gaps"]
                        if gap["snapshot"] == DYNAMIC]
        self.assert_source(dynamic_gaps, "DynamicFieldService.java", "get(fieldName)")

    def test_c_nested_forwarding_and_rename_reach_two_paths_for_same_operation(self):
        report = self.analyze((CATALOG, SUMMARY, SEARCH, ENTRY, RELAY), self.change)
        entries = [row for row in report["results"] if row["snapshot"] == ENTRY]
        self.assertEqual(len(entries), 2)
        self.assertEqual({row["operation"] for row in entries},
                         {entries[0]["hops"][-1]["to"]["operation"]})
        self.assertEqual({row["status"] for row in entries}, {"affected"})
        self.assertCountEqual(
            [path_of(row) for row in entries],
            [
                [(SUMMARY, ["region"]), (ENTRY, ["region"])],
                [(RELAY, ["item", "location"]), (ENTRY, ["item", "location"])],
            ],
        )
        nested = next(row for row in entries if path_of(row)[0][0] == RELAY)
        self.assert_source(nested["hops"][0]["evidence"], "RelayService.java", 'Map.of("item"')
        self.assert_source(nested["hops"][1]["evidence"], "EntryService.java", 'relay.get("item")')

    def test_c_callback_keeps_back_edge_and_finishes(self):
        report = self.analyze((CATALOG, SUMMARY, SEARCH, ENTRY, CALLBACK), self.change)
        cycle_path = [(CALLBACK, ["item", "location"]), (ENTRY, ["item", "location"]),
                      (CALLBACK, ["item", "location"])]
        cycles = [row for row in report["results"]
                  if row["stop"] == "cycle" and path_of(row) == cycle_path]
        self.assertTrue(cycles)
        back_edge = cycles[0]["hops"][-1]
        self.assert_source(back_edge["evidence"], "CallbackRelayService.java", 'entry.get("item")')
        entries = [row for row in report["results"]
                   if row["snapshot"] == ENTRY and row["status"] == "affected"]
        self.assertCountEqual([path_of(row) for row in entries], [
            [(SUMMARY, ["region"]), (ENTRY, ["region"])],
            [(CALLBACK, ["item", "location"]), (ENTRY, ["item", "location"])],
        ])

    def test_d_strict_enum_has_parser_evidence_and_replay_input(self):
        example = {
            "id": "lantern-1", "title": "Paper Lantern", "location": "North Pier",
            "availability": "BACKORDERED",
        }
        change = dict(self.change, field="availability", kind="add_enum_value",
                      value=example["availability"], example_response=example)
        rows = self.rows_by_consumer(self.analyze((CATALOG, SDK_TITLE), change))
        self.assertEqual(set(rows), {SDK_TITLE})
        parser = rows[SDK_TITLE]
        self.assertEqual(parser["status"], "affected")
        self.assertEqual(parser["reason"], "strict_enum_rejection")
        self.assertIn("IllegalArgumentException", parser["exception"])
        self.assertEqual(parser["replay"]["value"], "BACKORDERED")
        self.assertEqual(parser["replay"]["example_response"], example)
        evidence = [item for hop in parser["hops"] for item in hop["evidence"]]
        self.assert_source(evidence, "StrictCatalogSdk.java", "Availability.valueOf")

    def test_e_versions_coverage_and_model_availability(self):
        common = [snapshot["id"] for snapshot in self.case_e["commonSnapshots"]]
        for versions in self.case_e["summarySelections"]:
            with self.subTest(versions=versions):
                scope = (*common, *versions)
                reports = [
                    self.analyze(scope, self.change, model_available=available)
                    for available in self.case_e["modelAvailability"]
                ]
                for available, report in zip(self.case_e["modelAvailability"], reports):
                    self.assertEqual(report["model"]["available"], available)
                    self.assertEqual(
                        {key: value for key, value in report.items() if key != "model"},
                        {key: value for key, value in reports[0].items() if key != "model"},
                    )
                report = reports[0]
                expected = {
                    "sdk-proxy@1.0.0": "unknown", "archive@1.0.0": "unknown",
                    **{version: "affected" if version == SUMMARY else "excluded"
                       for version in versions},
                }
                self.assertEqual(
                    Counter((row["snapshot"], row["status"]) for row in report["results"]),
                    Counter(expected.items()),
                )
                gaps = {gap["snapshot"]: gap for gap in report["coverage_gaps"]}
                self.assertEqual(gaps["archive@1.0.0"]["kind"], "unindexed_snapshot")
                self.assert_source(
                    [gaps["sdk-proxy@1.0.0"]["evidence"]], "UnmappedSdkService.java",
                    "catalog.item(itemId)",
                )
                snapshots = {snapshot["id"]: snapshot for snapshot in report["snapshots"]}
                self.assertFalse(snapshots["archive@1.0.0"]["indexed"])
                if len(versions) == 2:
                    self.assertNotEqual(
                        snapshots[versions[0]]["content_digest"],
                        snapshots[versions[1]]["content_digest"],
                    )

    def test_projection_without_completeness_does_not_exclude(self):
        limited = deepcopy(self.snapshots[TITLE])
        limited["commit"] = "e" * 40
        ids = {identifier for relation in limited["relations"] if relation["kind"] == "call"
               for identifier in relation["evidence_ids"]}
        for item in limited["evidence"]:
            if item["id"] in ids:
                provenance = read_provenance(item)
                provenance["parameters"].pop("response_complete")
                item["method"] = PROVENANCE + json.dumps(provenance)
        with connect(self.ci["title"]) as connection:
            ref = import_snapshot(connection, limited)
            promote_snapshot(connection, ref.service, ref.commit)
        adapter = DogstackAdapter(
            versions={**self.adapter.versions, TITLE: Version("title", ref.commit)},
            dsn=self.adapter.dsn, identity=self.adapter.identity,
        )
        rows = self.rows_by_consumer(adapter.analyze(Selection((CATALOG, TITLE)), self.change))
        self.assertEqual(rows[TITLE]["status"], "unknown")

    def test_depth_limit_marks_unexpanded_paths(self):
        report = self.analyze((CATALOG, SUMMARY, ENTRY, RELAY), self.change, max_depth=1)
        self.assertTrue(report["limits"]["truncated"])
        self.assertFalse(any(row["status"] == "affected" and row["snapshot"] == ENTRY
                             for row in report["results"]))
        self.assertTrue(any(row["status"] == "unknown" and row["stop"] == "depth_limit"
                            for row in report["results"]))


if __name__ == "__main__":
    unittest.main()
