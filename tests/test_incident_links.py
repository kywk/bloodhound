"""Synthetic, offline incident link tests."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docs/examples/ci"))
from incident_links import enrich


class IncidentLinks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.snapshot = dict(service="demo", entities=[], relations=[], coverage_gaps=[],
                             evidence=[], extractor={"name": "dogstack-spring"})

    def source(self, file, text):
        path = self.root / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def collect(self):
        links = enrich(self.snapshot, self.root)
        saved = deepcopy(self.snapshot)
        self.assertEqual(links, enrich(self.snapshot, self.root))
        self.assertEqual(saved, self.snapshot)
        proofs = {p["id"] for p in saved["evidence"]}
        self.assertEqual(len(proofs), len(saved["evidence"]))
        for link in links:
            self.assertTrue(link["basis"] and link["kind"])
            self.assertIn(link["evidence_id"], proofs)
            if link["evidence_id"].startswith("incident:"):
                self.assertTrue(any(link["source"] == e["id"] and link["evidence_id"] in e["evidence_ids"]
                                    for e in saved["entities"]))
        return links

    def test_api_and_outbound_preserve_sites_and_omit_unknown_targets(self):
        for key in ("one", "two", "helper", "site", "dynamic"):
            self.snapshot["evidence"].append(dict(id=key, file="X.java", method="source-call", line=1))
        page = dict(kind="feature", id="demo:feature/x")
        api = dict(kind="operation", id="api:GET /x", service="api")
        outbound = dict(kind="call", source=dict(kind="operation", id="demo:GET /x"),
                        target=api, evidence_ids=["helper", "site"])
        self.snapshot["relations"] = [
            dict(kind="uses", source=page, target=api, evidence_ids=["one", "two"]),
            outbound, dict(outbound, origin="ai_proposed"), dict(outbound, evidence_ids=["missing"])]
        self.snapshot["coverage_gaps"] = [
            dict(kind="dynamic_call", evidence_ids=["dynamic", "helper"], reason="private"),
            dict(kind="non_http", evidence_ids=["helper", "site"], reason="private")]
        links = self.collect()
        self.assertEqual([(x["kind"], x["evidence_id"]) for x in links],
                         [("api_call", "one"), ("api_call", "two"), ("outbound_call", "site"),
                          ("gap", "dynamic"), ("gap", "site")])
        self.assertEqual(links[2]["target"], api["id"])
        self.assertNotIn("target", links[-1])
        self.assertNotIn("private", str(links))

    def test_vue_guard_and_generic_message(self):
        file = "pages/demo.vue"
        self.source(file, """<script setup>
/* if (e.code === "FAKE") {
    alert("private") } */
if (e.code === 'E42') { toast.error("private") }
alert("generic")
if (e.errorCode === 'E' + n) return
const short = e.traceId.substring(0, 6)
const tail = traceId.slice(-8)
traceId.slice(0, n)
</script>""")
        self.snapshot["evidence"] = [dict(id="page", file=file, line=1, method="page-metadata")]
        self.snapshot["entities"] = [dict(kind="feature", id="demo:feature/demo", evidence_ids=["page"])]
        links = self.collect()
        by_basis = {x["basis"]: x for x in links}
        self.assertEqual(len(links), 6)
        error = by_basis["guarded_message"]
        self.assertEqual(error["code"], "E42")
        self.assertEqual(error["message_sha256"], sha256(b"private").hexdigest())
        self.assertEqual(self.snapshot["evidence"][1]["line"], 4)
        self.assertNotIn("private", str((links, self.snapshot)))
        self.assertNotIn("target", by_basis["unattributed_message"])
        self.assertIn("dynamic_error_code", by_basis)
        self.assertEqual(by_basis["substring"]["length"], 6)
        self.assertEqual(by_basis["slice"]["part"], "suffix")
        self.assertIn("unresolved_trace_slice", by_basis)
        self.assertEqual(len(self.snapshot["entities"]), 1)

    def test_async_sites_are_not_paired_or_deduplicated_by_topic(self):
        self.source("src/main/java/Events.java", '''class Events {
@KafkaListener(topics = "demo.items") void first(Event event) {}
@KafkaListener(topics = "demo.items") void second(Event retry) {}
@KafkaListener(topics = "${config}") void other(Event event) {}
void publish(Event event) {
 kafkaTemplate.send("demo.items", event.id);
 kafkaTemplate.send("demo.items", event.id);
 kafkaTemplate.send("demo." + suffix, event);
 // kafkaTemplate.send("fake", event);
}
}''')
        links = self.collect()
        self.assertEqual([x.get("field") for x in links], ["event", "retry", None, "event.id", "event.id", None])
        self.assertEqual([x["kind"] for x in links],
                         ["message_receive"] * 2 + ["gap"] + ["message_send"] * 2 + ["gap"])
        self.assertEqual([x["channel"] for x in links if "channel" in x], ["demo.items"] * 4)
        self.assertNotIn("config", str(links))
        self.assertTrue(all(e["audiences"] == [] for e in self.snapshot["entities"]))

    def test_symbols_around_a_site_do_not_compete(self):
        self.source("src/main/java/Send.java", 'class Send {\n  void go(String body) {\n'
                    '    kafkaTemplate.send("demo", body);\n  }\n}\n')
        self.source("pages/x.vue", '<script setup>\nfunction go() {\n'
                    '  headers.set("X-Trace-Id", unknown)\n}\n</script>\n')
        java, page = "src/main/java/Send.java", "pages/x.vue"
        def symbol(kind, name, file, first, last):
            return dict(kind="symbol", id=name, symbol_kind=kind, file=file, range=[first, last], evidence_ids=[])
        self.snapshot["evidence"] = [dict(id="page", file=page, line=1, method="page-metadata")]
        self.snapshot["entities"] = [
            symbol("module", "Send.java", java, 1, 5), symbol("class", "Send", java, 1, 5),
            symbol("method", "go", java, 2, 4), symbol("component", "x", page, 1, 5),
            symbol("function", "x.go", page, 2, 4),
            dict(kind="feature", id="demo:feature/x", evidence_ids=["page"])]
        links = self.collect()
        self.assertIn(("message_send", "go"), [(x["kind"], x["source"]) for x in links])
        self.assertEqual({x["source"] for x in links}, {"go", "demo:feature/x"})

    def test_trace_requires_value_flow(self):
        file = "src/main/java/Headers.java"
        self.source(file, '''String id = request.getHeader("X-Trace-Id");
response.setHeader("X-Correlation-ID", id);
response.setHeader("TraceId", UUID.randomUUID().toString());
response.setHeader("TraceId", similarTraceId);
String traceId = "traceId.slice(0,8)";
String platform = "demo";
''')
        self.snapshot["entities"] = [dict(kind="symbol", id="demo:headers", file=file,
                                          range=[1, 6], audiences=["staff"], evidence_ids=[])]
        links = self.collect()
        self.assertEqual([x["kind"] for x in links],
                         ["trace_receive", "trace_forward", "trace_reissue", "gap"])
        self.assertEqual(links[1]["source_field"], "X-Trace-Id")
        self.assertEqual(links[1]["field"], "X-Correlation-ID")
        self.assertTrue(all(x["source"] == "demo:headers" for x in links))
        self.assertEqual(self.snapshot["entities"][0]["audiences"], ["staff"])

    def test_no_symlink_or_parent_traversal(self):
        self.source("other.java", 'kafkaTemplate.send("demo", item);')
        (self.root / "alias.java").symlink_to(self.root / "other.java")
        self.snapshot["evidence"] = [dict(id=file, file=file, line=1, method="source-call")
                                     for file in ("alias.java", "sub/../other.java")]
        self.assertEqual(self.collect(), [])


if __name__ == "__main__":
    unittest.main()
