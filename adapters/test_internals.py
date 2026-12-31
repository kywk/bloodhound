"""Synthetic index with the tables and rows CodeGraph 1.6.7 writes for Spring and Vue."""

import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from collections import namedtuple
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace as Row
from unittest import mock

if __package__:
    from . import internals
else:
    import internals


Snapshot = namedtuple("Snapshot", "service commit content_digest")
COMMIT = "a" * 40
READER = Row(user_id="reader")
REQUEST = {"view": "internals", "project": "demo", "user": "reader", "service": "orders",
           "operation": "orders:GET /orders/{id}", "version": COMMIT, "protocol": "http"}
SCHEMA = """
CREATE TABLE nodes (id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, qualified_name TEXT NOT NULL,
                    file_path TEXT NOT NULL, start_line INTEGER NOT NULL, end_line INTEGER NOT NULL,
                    docstring TEXT, signature TEXT);
CREATE TABLE edges (id INTEGER PRIMARY KEY, source TEXT NOT NULL, target TEXT NOT NULL, kind TEXT NOT NULL,
                    line INTEGER, provenance TEXT);
"""
SPRING = [
    # CodeGraph names the route without the class prefix, so it must never be matched.
    ("route", "route", "GET /{id}", "OrderController.java::route:/{id}", "OrderController.java", 12, 12),
    ("class", "class", "OrderController", "demo::OrderController", "OrderController.java", 5, 16),
    ("file", "file", "OrderController.java", "OrderController.java", "OrderController.java", 1, 17),
    ("get", "method", "get", "demo::OrderController::get", "OrderController.java", 12, 15),
    ("load", "method", "load", "demo::OrderService::load", "OrderService.java", 4, 4),
    ("impl", "method", "load", "demo::DefaultOrderService::load", "DefaultOrderService.java", 8, 10),
    ("retry", "method", "retry", "demo::DefaultOrderService::retry", "DefaultOrderService.java", 12, 16),
    ("fetch", "method", "fetch", "demo::OrderClient::fetch", "OrderClient.java", 4, 6),
]
CALLS = [("get", "load", 14, None), ("load", "impl", 4, "heuristic"), ("impl", "retry", 9, None),
         ("retry", "fetch", 14, None), ("retry", "retry", 15, None)]
VUE = [
    ("page", "component", "Page", "pages/Page.vue::Page", "pages/Page.vue", 1, 11),
    ("vue", "file", "Page.vue", "pages/Page.vue", "pages/Page.vue", 1, 11),
    ("submit", "function", "submit", "submit", "pages/Page.vue", 6, 8),
]


def proof(file="OrderController.java", line=12, key="java"):
    return {"id": f"{key}:{file}:{line}", "file": file, "line": line}


class Client:
    def __init__(self, snapshot, *evidence):
        self.snapshot, self.evidence, self.calls = snapshot, evidence, []

    def get(self, db, reader, **options):
        self.calls.append(options)
        if not self.snapshot:
            return Row(snapshot=None, entities=())
        return Row(snapshot=self.snapshot, entities=({"evidence": self.evidence},))


class Internals(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.site = {"services": ["orders"], "bundles": {"orders": {COMMIT: str(self.root)}},
                     "source_users": ["reader"]}
        self.build(SPRING, CALLS)

    def build(self, nodes, calls):
        header = {"service": "orders", "commit": COMMIT, "schema_version": 3,
                  "repo": "https://example.invalid/orders", "extractor": {"name": "demo", "version": "1"}}
        snapshot = dict(header, entities=[], coverage_gaps=[])
        text = json.dumps(snapshot, sort_keys=True, separators=(",", ":"))
        self.snapshot = Snapshot("orders", COMMIT, "sha256:" + hashlib.sha256(text.encode()).hexdigest())
        (self.root / "snapshot.json").write_text(text)
        (self.root / "codegraph.db").unlink(missing_ok=True)
        with closing(sqlite3.connect(self.root / "codegraph.db")) as db:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO nodes VALUES (?,?,?,?,?,?,?,'secret doc','secret signature')", nodes)
            db.executemany("INSERT INTO edges (source, target, kind, line, provenance) VALUES (?,?,'calls',?,?)", calls)
            db.execute("INSERT INTO edges (source, target, kind) VALUES ('get', 'class', 'references')")
            db.commit()
        hashes = {p: hashlib.sha256((self.root / p).read_bytes()).hexdigest()
                  for p in ("snapshot.json", "codegraph.db")}
        (self.root / "manifest.json").write_text(json.dumps(
            dict(header, sha256=hashes, codegraph={"index": {"state": "complete"}})))

    def read(self, *evidence, reader=READER, **change):
        self.client = Client(self.snapshot, *(evidence or [proof()]))
        return internals.read(self.client, None, reader, self.site, REQUEST | change)

    def lines(self, result):
        names = [n["name"].removeprefix("demo::") for n in result["nodes"]]
        return [f"{names[e['caller']]} > {names[e['callee']]} {e['basis']} {e['lines']}" for e in result["links"]]

    def test_walks_from_the_handler_through_an_interface(self):
        contract = {"id": "openapi:#/paths", "file": "openapi.json", "symbol": "#/paths"}
        result = self.read(contract, proof())
        self.assertEqual((result["state"], result["entry"], result["truncated"], result["gaps"]),
                         ("available", 0, False, []))
        self.assertEqual(result["nodes"][0], {"name": "demo::OrderController::get", "kind": "method",
                                              "file": "OrderController.java", "line": 12, "endLine": 15})
        self.assertEqual(self.lines(result), [
            "OrderController::get > OrderService::load call [14]",
            "OrderService::load > DefaultOrderService::load inferred [4]",
            "DefaultOrderService::load > DefaultOrderService::retry call [9]",
            "DefaultOrderService::retry > OrderClient::fetch call [14]",
            "DefaultOrderService::retry > DefaultOrderService::retry call [15]"])
        self.assertNotIn("secret", json.dumps(result))
        self.assertEqual(self.client.calls, [dict(service="orders", commit=COMMIT, kind="operation",
                                                  entity_id=REQUEST["operation"])])

    def test_starts_a_page_at_its_component(self):
        self.build(VUE + SPRING[-1:], [("page", "submit", 1, "heuristic"), ("submit", "fetch", 7, None),
                                       ("submit", "fetch", 8, None)])
        result = self.read(proof("pages/Page.vue", 2, "page-metadata"), protocol="ui", operation="orders:feature/x")
        self.assertEqual(self.lines(result), ["Page > submit inferred [1]", "submit > OrderClient::fetch call [7, 8]"])
        self.assertEqual(self.client.calls[0]["kind"], "feature")

    def test_denied_readers_never_open_the_artifacts(self):
        restricted = {"state": "restricted", "entry": 0, "truncated": False, "nodes": [], "links": [], "gaps": []}
        with mock.patch.object(internals, "bundle_for", side_effect=AssertionError("opened")):
            self.assertEqual(self.read(reader=Row(user_id="other")), restricted)
            for users in ([], "reader", None):
                self.site["source_users"] = users
                self.assertEqual(self.read(), restricted)
            self.site["source_users"] = ["reader"]
            self.snapshot = None
            self.assertEqual(self.read()["state"], "unavailable")
            for change in ({"service": "other"}, {"version": "HEAD"}):
                self.assertEqual(self.read(**change)["state"], "unavailable")
                self.assertEqual(self.client.calls, [])

    def test_unusable_index_or_entry(self):
        empty = internals.unavailable()
        for evidence in ([{"id": "openapi:x", "file": "openapi.json"}], [proof(key="page:call-scan:read")],
                         [proof(line=99)], [proof("../OrderController.java")],
                         [proof(), proof("OrderClient.java", 5)]):
            with self.subTest(evidence=evidence):
                self.assertEqual(self.read(*evidence) | {"gaps": [], "gapCodes": []}, empty | {"gaps": [], "gapCodes": []})
        self.assertEqual(self.read(proof(), proof(line=13))["state"], "available")
        (self.root / "codegraph.db").write_bytes(b"mismatch")
        self.assertEqual(self.read()["state"], "unavailable")
        self.site["bundles"] = {}
        self.assertEqual(self.read()["state"], "unavailable")

    def test_limits_end_the_walk(self):
        def method(key, file="A.java", line=1):
            return key, "method", key, key, file, line, line
        chain = [method(f"m{i}", line=i + 1) for i in range(12)]
        self.build(chain, [(f"m{i}", f"m{i + 1}", i + 1, None) for i in range(11)])
        result = self.read(proof("A.java", 1))
        self.assertEqual((len(result["nodes"]), result["truncated"]), (9, True))
        # A loop at the deepest level is not an unfinished branch.
        self.build(chain[:9], [(f"m{i}", f"m{(i + 1) % 9}", i + 1, None) for i in range(9)])
        result = self.read(proof("A.java", 1))
        self.assertEqual((len(result["nodes"]), len(result["links"]), result["truncated"]), (9, 9, False))
        wide = [method("root")] + [method(f"w{i:03}", "B.java") for i in range(400)]
        self.build(wide, [("root", f"w{i:03}", 1, None) for i in range(400)])
        result = self.read(proof("A.java", 1))
        self.assertEqual((len(result["nodes"]), result["truncated"]), (300, True))
        dense = [method("root")] + [method(f"w{i:03}", "B.java") for i in range(60)]
        self.build(dense, [("root", f"w{i:03}", 1, None) for i in range(60)]
                   + [(f"w{i:03}", f"w{j:03}", 1, None) for i in range(60) for j in range(60)])
        result = self.read(proof("A.java", 1))
        self.assertEqual((len(result["links"]), result["truncated"]), (1000, True))

    def test_unsafe_paths_are_dropped(self):
        for path in ("/srv/demo/A.java", "../A.java", "src/../A.java", "C:\\A.java"):
            with self.subTest(path=path):
                self.build([SPRING[3], ("x", "method", "x", "x", path, 1, 2)], [("get", "x", 13, None)])
                result = self.read()
                self.assertEqual((len(result["nodes"]), result["links"], len(result["gaps"])), (1, [], 1))
                self.assertNotIn(path, json.dumps(result))

    def test_command_hides_failures(self):
        command = [sys.executable, "-B", str(Path(internals.__file__).with_name("knowledge.py")), "/missing/site.json"]
        result = json.loads(subprocess.check_output(command, input=json.dumps(REQUEST).encode()))
        self.assertEqual(result, internals.unavailable())


if __name__ == "__main__":
    unittest.main()
