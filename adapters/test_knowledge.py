"""Synthetic client and immutable CI fixtures, no database server required."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from collections import namedtuple
from contextlib import ExitStack, closing
from pathlib import Path
from types import SimpleNamespace as Row

if __package__:
    from . import ci_evidence as ci, knowledge
else:
    import ci_evidence as ci
    import knowledge


Snapshot = namedtuple("Snapshot", "service commit content_digest")
Node = namedtuple("Node", "snapshot kind id")
API = Snapshot("api", "a" * 40, "a")
WEB = Snapshot("web", "b" * 40, "b")
GET = Node(API, "operation", "api:GET /x")
PAGE = Node(WEB, "feature", "web:feature/x")
SITE = {"services": ["api", "web"]}
REQUEST = {"environment": "demo", "at": "2026-01-02T10:00:00+08:00",
           "versions": {"api": [API.commit]}, "query": "明細"}
PROOF = {"id": "call", "file": "pages/x.vue", "line": 2}


def relation(source, target, kind, proof=PROOF):
    return Row(snapshot=WEB, ordinal=1, source=source, target=target, kind=kind,
               evidence_ids=[proof["id"]], evidence=[proof], origin=None)


class Client:
    def __init__(self):
        self.visible = {
            GET: {"title": "查詢", "attributes": {
                "params": [{"name": "id"}], "response_fields": [{"path": "price", "type": "number"}]}},
            PAGE: {"title": "明細", "attributes": {}},
        }
        self.resolved, self.queries, self.selections = [], [], []

    def resolve_deployment(self, db, reader, **options):
        self.resolved.append(options)
        return Row(candidates=[Row(snapshot=WEB, commit=WEB.commit), Row(snapshot=None, commit="c" * 40)])

    def find(self, db, reader, *, service, kind, commit, **kwargs):
        return Row(hits=[ref for ref in self.visible if
                         (ref.snapshot.service, ref.kind, ref.snapshot.commit) == (service, kind, commit)])

    def search(self, db, reader, **options):
        self.queries.append(options)
        return Row(hits=[PAGE] if options["service"] == "web" else [], degraded=None)

    def graph(self, db, reader, *, versions, entity_id, **kwargs):
        self.selections.append(set(versions))
        roots = [ref for ref in self.visible if ref.id == entity_id and ref.snapshot in versions]
        links = [relation(PAGE, r, "uses") for r in self.visible
                 if PAGE in roots and r.id == GET.id and r.snapshot in versions]
        return Row(roots=roots, nodes=[Row(ref=r, entity=self.visible[r]) for r in roots],
                   paths=[Row(relations=links)], coverage_gaps=[])


class Query(unittest.TestCase):
    def test_pins_deployment_retrieval_and_revocation(self):
        client = Client()
        result = knowledge.read(client, None, Row(user_id="reader"), SITE, REQUEST)
        self.assertEqual([r["service"] for r in client.resolved], ["web"])
        self.assertEqual(client.resolved[0]["at"].utcoffset().total_seconds(), 28800)
        self.assertEqual({q["mode"] for q in client.queries}, {"hybrid"})
        self.assertEqual(client.selections, [{WEB, API}] * 2)
        self.assertEqual([o["protocol"] for o in result["operations"]], ["ui", "http"])
        self.assertEqual(result["edges"], [{
            "from": GET.id, "to": PAGE.id, "upstream": API.commit, "version": WEB.commit,
            "direction": "output", "use": "unknown", "field": "*", "file": "pages/x.vue", "line": 2,
            "relation": "call",
        }])
        self.assertTrue(any("正式快照" in gap for gap in result["gaps"]))
        del client.visible[PAGE]
        denied = knowledge.read(client, None, Row(user_id="reader"), dict(SITE, search_mode="lexical"), REQUEST)
        self.assertEqual(denied["edges"], [])
        self.assertNotIn("web", json.dumps(denied))
        self.assertEqual(client.queries[-1]["mode"], "lexical")

    def test_invalid_version_selection_does_not_fall_back(self):
        for change in ({"at": "2026-01-01T08:00:00"}, {"versions": {"api": []}},
                       {"versions": {"api": ["HEAD"]}}, {"versions": {"other": [API.commit]}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                list(knowledge.select_versions(Client(), None, None, SITE, REQUEST | change, set()))

    def test_parallel_pins_and_field_flow(self):
        other = API._replace(commit="d" * 40)
        client = Client()
        client.visible[GET._replace(snapshot=other)] = client.visible[GET]
        result = knowledge.read(client, None, Row(user_id="reader"), SITE,
                                dict(REQUEST, versions={"api": [API.commit, other.commit]}))
        self.assertEqual(len(result["operations"]), 3)
        self.assertEqual({e["upstream"] for e in result["edges"]}, {API.commit, other.commit})
        self.assertTrue(all(s == {API, other, WEB} for s in client.selections))

        out = Node(API, "schema_field", "source")
        renamed = Node(WEB, "schema_field", "target")
        operation = Node(WEB, "operation", "web:GET /y")
        nodes = {GET: client.visible[GET], operation: {"attributes": {}},
                 out: {"attributes": dict(operation_id=GET.id, direction="output", path="price", type="number")},
                 renamed: {"attributes": dict(operation_id=operation.id, direction="output",
                                              path="gross", type="number")}}
        ops = knowledge.operations_for(nodes, {})
        edge, = knowledge.convert(relation(out, renamed, "forward"), nodes, ops, {}, set())
        self.assertEqual((edge["from"], edge["to"], edge["field"], edge["target"]),
                         (GET.id, operation.id, "price", "gross"))
        self.assertEqual(edge["upstream"], API.commit)

    def test_relations_are_graded_without_adding_edges(self):
        source, target = Node(API, "schema_field", "source"), Node(WEB, "schema_field", "target")
        operation = Node(WEB, "operation", "web:GET /y")
        fields = {"direction": "output", "path": "price", "type": "number"}
        nodes = {GET: {"title": "", "attributes": {}}, operation: {"title": "", "attributes": {}},
                 source: {"attributes": dict(fields, operation_id=GET.id)},
                 target: {"attributes": dict(fields, operation_id=operation.id)}}
        ops = knowledge.operations_for(nodes, {})

        def edges(*kinds):
            for kind in kinds:
                call = kind in ("uses", "call")
                ends = (operation, GET) if call else (source, target)
                yield from knowledge.convert(relation(*ends, kind), nodes, ops, {}, set())

        for kind, expected in dict(uses="call", call="call", forward="flow", derive="flow", validate="flow",
                                   read="flow", deserialize="flow", supplies="supply").items():
            with self.subTest(kind=kind):
                self.assertEqual([e["relation"] for e in knowledge.merge(edges(kind))], [expected])
        # A dropped generic call marks the specific edge that replaces it.
        kept, = knowledge.merge(edges("uses", "forward"))
        self.assertEqual((kept["use"], kept["relation"]), ("forward", "call"))
        # Kinds that analysis cannot tell apart remain one edge, in any order.
        for kinds in (("read", "supplies"), ("supplies", "read")):
            kept, = knowledge.merge(edges(*kinds))
            self.assertEqual(kept["relation"], "flow")

    def test_verified_snapshot_skip_keeps_foreign_field_relations(self):
        field = Node(API, "schema_field", "price")
        client = Client()
        client.visible[field] = {"attributes": {"operation_id": GET.id, "direction": "output",
                                                "path": "price", "type": "number"}}
        versions = {(s.service, s.commit): s for s in (API, WEB)}
        roots = {(API.service, field.kind, field.id): {API}}
        bundles = {API: Row(embedded={"price"}, referenced=set()), WEB: Row(embedded=set(), referenced=set())}
        nodes, _ = knowledge.collect(client, None, None, versions, roots, {}, bundles, set())
        self.assertNotIn(field, nodes)
        bundles[WEB].referenced.add(("api", "price"))
        nodes, _ = knowledge.collect(client, None, None, versions, roots, {}, bundles, set())
        self.assertIn(field, nodes)


class Artifacts(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.stack = stack
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.site = {"bundles": {"web": {WEB.commit: str(self.root)}}, "source_users": ["reader"]}
        header = {"service": WEB.service, "commit": WEB.commit, "schema_version": 3,
                  "repo": "https://example.invalid/web", "extractor": {"name": "demo", "version": "1"}}
        snapshot = dict(header, entities=[{"title": "非授權資料不應送出"}], coverage_gaps=[])
        self.write("snapshot.json", snapshot)
        canonical = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        self.ref = WEB._replace(content_digest="sha256:" + hashlib.sha256(canonical.encode()).hexdigest())
        with closing(sqlite3.connect(self.root / "codegraph.db")) as db:
            db.execute("CREATE TABLE nodes (name, kind, file_path, start_line, end_line)")
            db.execute("INSERT INTO nodes VALUES ('load', 'method', 'Demo.java', 1, 4)")
            db.commit()
        hashes = {p: hashlib.sha256((self.root / p).read_bytes()).hexdigest()
                  for p in ("snapshot.json", "codegraph.db")}
        self.write("manifest.json", dict(header, sha256=hashes, codegraph={"index": {"state": "complete"}}))
        path = self.root / "source/pages/x.vue"
        path.parent.mkdir(parents=True)
        path.write_text('<script setup>\nconst x = await query("/x")\n</script>\n'
                        '<template><p v-if="x.price">{{ x.price }}</p></template>')
        self.extra = dict(service="web", commit=WEB.commit, snapshot_sha256=hashes["snapshot.json"],
                          sources={PROOF["file"]: hashlib.sha256(path.read_bytes()).hexdigest()})
        self.gaps = set()

    def write(self, name, data):
        (self.root / name).write_text(json.dumps(data))

    def bundle(self, user="reader"):
        self.write("evidence.json", self.extra)
        manifest = json.loads((self.root / "manifest.json").read_text())
        manifest["sha256"]["evidence.json"] = hashlib.sha256((self.root / "evidence.json").read_bytes()).hexdigest()
        self.write("manifest.json", manifest)
        return ci.bundle_for(self.stack, self.site, user, self.ref, self.gaps)

    def flows(self, user="reader"):
        upstream = {"id": GET.id, "fields": [{"direction": "output", "path": "price"}]}
        consumer = {"id": PAGE.id, "protocol": "ui", "fields": []}
        return list(ci.enrich(self.bundle(user), PROOF, upstream, consumer, {}, self.gaps))

    def test_only_authorized_verified_source_and_read_only_index(self):
        bundle = self.bundle()
        self.assertEqual(ci.method_at(bundle.graph, {"file": "Demo.java", "line": 2}), ("load", 1, 4))
        with self.assertRaises(sqlite3.OperationalError):
            bundle.graph.execute("INSERT INTO nodes VALUES ('a','b','c',1,2)")
        self.assertEqual(self.flows("other"), [])
        flows = self.flows()
        self.assertEqual({e["use"] for e in flows}, {"display", "branch"})
        self.assertTrue(all(e["line"] == 4 and "excerpt" not in e for e in flows))
        self.site["excerpt_users"] = ["reader"]
        self.assertIn("x.price", self.flows()[0]["excerpt"])
        (self.root / "source/pages/x.vue").write_text("stale")
        self.assertEqual(self.flows(), [])
        self.assertTrue(self.gaps)

    def test_evidence_must_be_listed_in_the_manifest(self):
        self.write("evidence.json", self.extra)
        bundle = ci.bundle_for(self.stack, self.site, "reader", self.ref, self.gaps)
        self.assertEqual((bundle.sources, bundle.mappings), ({}, []))
        self.assertTrue(self.gaps)

    def test_unmatched_snapshot_or_database(self):
        self.assertIsNone(ci.bundle_for(self.stack, self.site, "reader", WEB, self.gaps))
        (self.root / "codegraph.db").write_bytes(b"mismatch")
        self.assertIsNone(self.bundle().graph)
        (self.root / "snapshot.json").write_bytes(b"{}")
        self.assertIsNone(self.bundle())

    def test_mappings_cannot_supply_arbitrary_endpoints_or_excerpts(self):
        mapping = {"from": GET.id, "to": PAGE.id, "evidence_id": "call", "use": "display",
                   "field": "price", "status": "reviewed", "excerpt": "untrusted"}
        self.extra["mappings"] = [mapping, dict(mapping, field="hidden"), dict(mapping, to="other"),
                                  dict(mapping, status="ai_proposed"), dict(mapping, evidence_id="hidden")]
        self.assertEqual(self.flows("other"), [dict(direction="output", field="price", use="display")])
        self.extra["commit"] = API.commit
        self.assertEqual(self.flows("other"), [])

    def test_method_range_filters_unrelated_reads(self):
        source = ['var r = client.fetch("/x");', 'return Map.of("gross", r.getPrice() * 2);',
                  'return Map.of("gross", r.price);']
        self.assertEqual(list(ci.java_uses(source, 0, 2, {"price"}, {"gross"})),
                         [(1, dict(field="price", use="derive", target="gross"))])
        self.assertEqual(list(ci.java_uses(['return transform(client.fetch("/x"));'], 0, 1, set(), set())), [])

    def test_parser_evidence_requires_review(self):
        mapping = dict(evidence_id="call", to=PAGE.id, field="price", status="reviewed",
                       use="strict", complete=True, accepts=["decimal"])
        mapping["from"] = GET.id
        self.extra["mappings"] = [mapping]
        self.assertTrue(self.flows("other")[0]["complete"])
        self.assertEqual(self.flows("other")[0]["accepts"], ["decimal"])
        mapping["status"] = "extracted"
        self.assertNotIn("complete", self.flows("other")[0])


if __name__ == "__main__":
    unittest.main()
