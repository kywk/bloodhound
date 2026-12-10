"""Public synthetic checks for BH-04 and BH-06."""

from copy import deepcopy
from datetime import UTC, datetime
import json
import os
from http import HTTPStatus
import re
import sys
import unittest

from dogstack.store import import_snapshot, promote_snapshot

from bloodhound.knowledge import Version, connect
from bloodhound.snapshot import PROVENANCE, read_provenance
from bloodhound_report.adapter import DogstackAdapter
from bloodhound_report.demo import DEFAULTS
from bloodhound_report.evidence import ExcerptGrants
from bloodhound_report.explanation import CommandModel
from bloodhound_report.investigation import Investigation
from bloodhound_report.report import Report
from bloodhound_report.server import ReportApplication
from dogstack_replay import ADMIN_ENV, public_database, public_deployments, public_snapshots


PROVIDER = "catalog@1.0.0"
SUMMARY = "summary@1.0.0"
SEARCH = "search@1.0.0"
OPERATION = {
    "id": "catalog.item", "provider": "catalog", "protocol": "http",
    "method": "GET", "route": "/catalog/v1/items/{itemId}", "version": "v1",
}
B_SCOPE = DEFAULTS["snapshots"]
E_SCOPE = "catalog@1.0.0, sdk-proxy@1.0.0, archive@1.0.0"


def synthetic_report(change: dict) -> dict:
    """A small frozen adapter response for model and rendering tests without JDK."""
    report = {
        "change": change,
        "resolution": {"status": "resolved", "operation": OPERATION},
        "snapshots": [
            {"id": name, "indexed": True, "repo": "example/synthetic", "commit": "a" * 40,
             "content_digest": "sha256:" + digit * 64}
            for name, digit in ((PROVIDER, "1"), (SUMMARY, "2"), (SEARCH, "3"))
        ],
        "coverage_gaps": [],
        "results": [],
    }
    for snapshot, operation, file in (
        (SUMMARY, "summary.item", "synthetic/Summary.java"),
        (SEARCH, "search.item", "synthetic/Search.java"),
    ):
        report["results"].append({
            "snapshot": snapshot,
            "operation": operation,
            "status": "affected",
            "stop": "consumer_output",
            "explanation": "消費端輸出取決於回應欄位。",
            "hops": [{
                "kind": "forward",
                "from": {"snapshot": PROVIDER, "operation": "catalog.item",
                         "direction": "output", "path": ["location"]},
                "to": {"snapshot": snapshot, "operation": operation,
                       "direction": "output", "path": ["region"]},
                "evidence": [
                    {"file": file, "line": 10, "symbol": "item", "method": "java-ast"},
                    {"file": file, "line": 14, "symbol": "item", "method": "java-ast"},
                ],
            }],
        })
    return report


class SyntheticAdapter:
    def analyze(self, selection, change):
        return synthetic_report(change)


class RecordingModel:
    def __init__(self, citation=None):
        self.citation = citation
        self.packets = []

    def complete(self, packet):
        self.packets.append(packet)
        citation = self.citation or packet["evidence"][0]["id"]
        return {
            "explanation": {"text": "公開合成判讀 <b>region</b>。", "evidence_ids": [citation]},
            "verification": [{"text": "移除 location 後重播。", "evidence_ids": [citation]}],
        }


class EvidenceBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.adapter = SyntheticAdapter()
        self.fields = {**DEFAULTS, "detail": "此處只供固定查詢使用。"}
        query = Investigation.from_form(self.fields)
        report = Report(self.adapter.analyze(query.selection, query.change))
        self.summary, self.search = report.paths.values()
        self.approved = self.summary.evidence[1]
        self.other_path = self.search.evidence[0]
        self.grants = ExcerptGrants({
            self.approved: 'return Map.of("region", region);',
            self.other_path: "return syntheticSearchResult;",
        })

    def test_model_only_gets_authorized_excerpts_of_the_selected_path(self):
        model = RecordingModel()
        app = ReportApplication(self.adapter, grants=self.grants, model=model)
        code, initial = app.submit(self.fields)
        self.assertEqual(code, HTTPStatus.OK)
        self.assertFalse(model.packets)
        self.assertIn("產生 AI 判讀", initial)

        code, html = app.submit(
            {**self.fields, "evidence": self.other_path.id, "source": "synthetic/Search.java"},
            path_id=self.summary.id,
        )
        self.assertEqual(code, HTTPStatus.OK)
        self.assertEqual(model.packets, [{
            "path": {"id": self.summary.id, "status": "affected"},
            "change": {"kind": "remove", "direction": "response", "field": ["location"]},
            "evidence": [{"id": self.approved.id, "excerpt": 'return Map.of("region", region);'}],
        }])
        self.assertIn("驗證建議", html)
        self.assertIn("&lt;b&gt;region&lt;/b&gt;", html)
        citations = re.findall(r'class="citation" href="#([^"]+)"', html)
        self.assertEqual(citations, [f"{self.summary.id}-source-2"] * 2)
        self.assertIn(f'id="{citations[0]}"', html)
        self.assertIn("消費端輸出取決於回應欄位。", html)

    def test_model_cannot_cite_denied_or_cross_path_evidence(self):
        for denied in (self.summary.evidence[0], self.other_path):
            with self.subTest(denied=denied):
                model = RecordingModel(denied.id)
                app = ReportApplication(self.adapter, grants=self.grants, model=model)
                _, html = app.submit(self.fields, path_id=self.summary.id)
                self.assertIn("模型回覆缺少有效的證據引用", html)
                self.assertNotIn("公開合成判讀", html)
                self.assertIn("消費端輸出取決於回應欄位。", html)

    def test_no_grant_and_stale_path_do_not_call_the_model(self):
        model = RecordingModel()
        app = ReportApplication(self.adapter, model=model)
        code, html = app.submit(self.fields, path_id=self.summary.id)
        self.assertEqual(code, HTTPStatus.OK)
        self.assertIn("缺少獲准提供給模型的證據", html)
        for changed_fields, path_id in (
            (self.fields, "synthetic/Other.java"),
            ({**self.fields, "field": "title"}, self.summary.id),
        ):
            code, html = app.submit(changed_fields, path_id=path_id)
            self.assertEqual(code, HTTPStatus.CONFLICT)
            self.assertIn("原路徑已失效", html)
        self.assertFalse(model.packets)

    def test_grants_bind_to_commit_and_digest(self):
        class ChangedDigest(SyntheticAdapter):
            def analyze(self, selection, change):
                report = super().analyze(selection, change)
                report["snapshots"][1]["content_digest"] = "sha256:" + "f" * 64
                return report

        model = RecordingModel()
        app = ReportApplication(ChangedDigest(), grants=self.grants, model=model)
        _, html = app.submit(self.fields)
        path = re.search(r'<article class="path" id="([^"]+)"', html)[1]
        _, html = app.submit(self.fields, path_id=path)
        self.assertIn("缺少獲准提供給模型的證據", html)
        self.assertFalse(model.packets)

    def test_offline_timeout_and_disabled_keep_fixed_paths(self):
        modes = (
            (None, "AI 判讀已停用"),
            (CommandModel([sys.executable, "-c", "raise SystemExit(1)"], 1), "模型目前無法使用"),
            (CommandModel([sys.executable, "-c", "import time; time.sleep(1)"], .02), "模型目前無法使用"),
        )
        for model, message in modes:
            with self.subTest(message=message, model=model):
                app = ReportApplication(self.adapter, grants=self.grants, model=model)
                code, html = app.submit(self.fields, path_id=self.summary.id)
                self.assertEqual(code, HTTPStatus.OK)
                self.assertIn(message, html)
                self.assertIn(self.summary.id, html)
                self.assertIn(self.search.id, html)
                self.assertIn("synthetic/Summary.java:14", html)

    def test_form_rejects_empty_field_but_allows_retire_and_exact_path(self):
        app = ReportApplication(self.adapter)
        code, html = app.submit({**self.fields, "field": ""})
        self.assertEqual(code, HTTPStatus.BAD_REQUEST)
        self.assertIn("請指定請求或回應及其欄位路徑", html)
        retire = Investigation.from_form({**self.fields, "kind": "retire", "field": ""}).change
        self.assertNotIn("field", retire)
        path = Investigation.from_form({**self.fields, "field": '["items",null,"a.b",""]'}).change
        self.assertEqual(path["field"], ["items", None, "a.b", ""])


@unittest.skipUnless(os.environ.get(ADMIN_ENV), f"請設定 {ADMIN_ENV}")
class PublicReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshots = public_snapshots()
        cls.adapter, _, cls.ci, cls.admin, cls.role = cls.enterClassContext(public_database(cls.snapshots))

    def analyze(self, **overrides):
        fields = {**DEFAULTS, **overrides}
        query = Investigation.from_form(fields)
        return Report(self.adapter.analyze(query.selection, query.change))

    def test_a_and_b_keep_independent_consumers_and_evidence(self):
        first = self.analyze(snapshots=f"{PROVIDER}, {SUMMARY}, {SEARCH}")
        self.assertEqual(first.counts, {"affected": 2})
        for path in first.paths.values():
            self.assertEqual(len(path.row["hops"]), 1)
            self.assertTrue(path.evidence[0].versioned)
        report = self.analyze()
        self.assertEqual(report.counts, {"affected": 2, "excluded": 1, "unknown": 1})
        _, html = ReportApplication(self.adapter).submit(DEFAULTS)
        for expected in ("query.location", "region", "TitleService.java", "DynamicFieldService.java"):
            self.assertIn(expected, html)

    def test_c_groups_two_entry_paths_and_keeps_cycle(self):
        report = self.analyze(snapshots=f"{B_SCOPE}, entry@1.0.0, relay@2.0.0")
        entry = report.groups["entry@1.0.0", "entry.item"]
        self.assertEqual(len(entry), 2)
        self.assertEqual(len({path.id for path in entry}), 2)
        self.assertCountEqual(
            [path.row["hops"][-1]["to"]["path"] for path in entry], [["region"], ["item", "location"]],
        )
        self.assertTrue(any(path.row["stop"] == "cycle" for path in report.paths.values()))

    def test_d_parser_and_replay_are_visible(self):
        fields = {
            **DEFAULTS, "snapshots": f"{PROVIDER}, sdk-title@1.0.0", "kind": "add_enum_value",
            "field": "availability", "enum_value": "BACKORDERED",
            "example_response": '{"availability":"BACKORDERED"}',
        }
        status, html = ReportApplication(self.adapter).submit(fields)
        self.assertEqual(status, HTTPStatus.OK)
        for expected in ("嚴格解析", "IllegalArgumentException", "重播輸入", "StrictCatalogSdk.java"):
            self.assertIn(expected, html)

    def test_e_selects_versions_and_keeps_missing_snapshot(self):
        for version, status in ((SUMMARY, "affected"), ("summary@2.0.0", "excluded")):
            with self.subTest(version=version):
                report = self.analyze(snapshots=f"{E_SCOPE}, {version}")
                self.assertEqual(report.groups[version, "summary.item"][0].row["status"], status)
                self.assertFalse(report.snapshots["archive@1.0.0"]["indexed"])
        parallel = self.analyze(scope="deployment", environment="demo-parallel", at="2026-11-30T08:00:00Z")
        self.assertIn(SUMMARY, parallel.snapshots)
        self.assertIn("summary@2.0.0", parallel.snapshots)
        self.assertEqual(parallel.counts, {"affected": 1, "excluded": 1, "unknown": 2})

    def test_overlapping_deployments_retain_both_versions(self):
        public_deployments(
            self.admin, self.role, environment="demo",
            start=datetime(2026, 11, 30, 6, tzinfo=UTC), end=datetime(2026, 11, 30, 10, tzinfo=UTC),
        )
        app = ReportApplication(self.adapter)
        fields = {**DEFAULTS, "scope": "deployment", "environment": "demo"}
        code, html = app.submit({**fields, "at": "2026-11-30T16:00:00+08:00"})
        self.assertEqual(code, HTTPStatus.OK)
        self.assertIn(SUMMARY, html)
        self.assertIn("summary@2.0.0", html)
        code, _ = app.submit({**fields, "at": "2026-11-30T18:00:00+08:00"})
        self.assertEqual(code, HTTPStatus.BAD_REQUEST)

    def test_operator_selects_ambiguous_name_and_protocol_is_respected(self):
        catalog = deepcopy(self.snapshots[PROVIDER])
        catalog["commit"] = "d" * 40
        operation = next(item for item in catalog["entities"] if item["kind"] == "operation")
        source = next(item for item in catalog["evidence"] if item["id"] in operation["evidence_ids"])
        metadata = read_provenance(source)
        metadata["operation"]["name"] = "Find item"
        source["method"] = PROVENANCE + json.dumps(metadata)
        metadata["operation"].update(alias="catalog.item-v2", version="v2")
        catalog["evidence"].append({**source, "id": "v2-op", "method": PROVENANCE + json.dumps(metadata)})
        catalog["entities"].append({
            **operation, "id": "catalog:GET /catalog/v2/items/{itemId}", "route": "/catalog/v2/items/{itemId}",
            "evidence_ids": ["v2-op"],
        })
        with connect(self.ci["catalog"]) as connection:
            ref = import_snapshot(connection, catalog)
            promote_snapshot(connection, ref.service, ref.commit)
        app = ReportApplication(DogstackAdapter(
            versions={**self.adapter.versions, PROVIDER: Version("catalog", ref.commit)},
            dsn=self.adapter.dsn, identity=self.adapter.identity,
        ))
        code, html = app.submit({**DEFAULTS, "version": "", "operation": "Find item"})
        self.assertEqual(code, HTTPStatus.OK)
        self.assertIn("請選擇操作", html)
        self.assertIn('name="operation" value="catalog.item-v2"', html)
        self.assertNotIn("Fetch", html)
        code, html = app.submit({**DEFAULTS, "version": "", "operation": "catalog.item-v2"})
        self.assertEqual(code, HTTPStatus.OK)
        self.assertIn("· v2", html)
        code, html = app.submit({**DEFAULTS, "protocol": "amqp"})
        self.assertEqual(code, HTTPStatus.OK)
        self.assertIn("找不到對應操作", html)
        self.assertNotIn("消費端輸出取決於", html)


if __name__ == "__main__":
    unittest.main()
