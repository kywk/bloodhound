"""Opt-in integration test. Use an isolated, disposable, migrated Dogstack cluster."""

import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request
from datetime import UTC, datetime

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from dogstack.analyze import analyze
from dogstack.deployment import record_deployment
from dogstack.store import import_snapshot, promote_snapshot

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "docs/examples/ci"))
from service_index import write_bundle


def build(root, service, commit, file, source, config, api=None):
    repo = "https://example.invalid/" + service
    bundle = root / "bundles" / service / commit / "one"
    bundle.mkdir(parents=True)
    tree = root / "checkout" / service
    path = tree / file
    path.parent.mkdir(parents=True)
    path.write_text(source, encoding="utf-8")
    if api:
        route, name = api
        schema = {"type": "object", "properties": {name: {"type": "number"}}}
        response = {"content": {"application/json": {"schema": schema}}}
        operation = {"summary": name, "responses": {"200": response}}
        spec = {"openapi": "3.0.3", "paths": {route: {"get": operation}}}
        (tree / "openapi.json").write_text(json.dumps(spec))
        config["audience_annotations"] = {"Staff": ["staff"]}
    else:
        config.update(service=service, repo=repo)
    (tree / "config.json").write_text(json.dumps(config))
    snapshot = analyze(root=tree, service=service, commit=commit, repo=repo)
    write_bundle(snapshot, tree, bundle, run=bundle.name, with_sources=True)
    return snapshot


def fixtures(root):
    yield build(root, "demo-catalog", "a" * 40, "src/main/java/Catalog.java", """package demo;
@RestController @Staff
class Catalog {
    @GetMapping("/catalog")
    Object load() {
        return Map.of("amount", 42);
    }
}
""", {"client_wrappers": {}}, ("/catalog", "amount"))
    yield build(root, "demo-summary", "b" * 40, "src/main/java/Summary.java", """package demo;
@RestController @Staff
class Summary {
    @Autowired CatalogClient client;
    @GetMapping("/summary")
    Object summary() {
        var item = client.fetch("/catalog");
        return Map.of("gross", item.amount() * 2);
    }
}
""", {"client_wrappers": {"CatalogClient.fetch": {
        "service": "demo-catalog", "method": "GET", "route_arg": 0,
    }}}, ("/summary", "gross"))
    yield build(root, "demo-web", "c" * 40, "pages/summary.vue", """<script setup>
definePageMeta({ assistant: {
  title: "總額明細", summary: "查看總額", audiences: ["staff"], kind: "navigate"
} })
const item = await querySummary("/summary")
</script>
<template><main>{{ item.gross }}</main></template>
""", {"read_wrappers": {"querySummary": "GET"},
      "api_prefixes": [{"prefix": "/summary", "service": "demo-summary"}]})


@unittest.skipUnless(os.getenv("BH_TEST_ADMIN_DSN"), "requires disposable Dogstack cluster")
class Integration(unittest.TestCase):
    def through_server(self, root, site, env):
        proxy = secrets.token_hex(24)
        source = root / "sap.json"
        source.write_text(json.dumps({
            "operations": [{"id": "sap:SD:DEMO", "protocol": "sap", "service": "erp",
                            "name": "DEMO", "version": "1", "module": "SD",
                            "fields": [{"direction": "output", "path": "PRICE", "type": "decimal"}]}],
            "edges": [{"from": "sap:SD:DEMO", "to": "demo-catalog:GET /catalog", "upstream": "1",
                       "version": "a" * 40, "field": "PRICE", "direction": "output",
                       "use": "forward", "target": "amount", "file": "demo-map.json", "line": 1}],
        }))
        cfg = root / "go.json"
        cfg.write_text(json.dumps({"proxyKeyEnv": "BH_PROXY", "projects": [{
            "id": "demo", "readers": {"reader": "reader"}, "environments": ["demo"],
            "adapter": [sys.executable, "-B", str(HERE / "knowledge.py"), str(site)],
            "sources": [str(source)],
        }]}))
        proc = subprocess.Popen([os.environ["BH_TEST_SERVER"], "-site", cfg, "-data", root / "reports",
                                 "-listen", "127.0.0.1:0"], env=dict(env, BH_PROXY=proxy),
                                cwd=root, stderr=subprocess.PIPE, text=True)
        self.addCleanup(proc.stderr.close)
        self.addCleanup(proc.wait, timeout=10)
        self.addCleanup(proc.terminate)
        address = proc.stderr.readline().strip().split()[-1]
        self.assertTrue(address.startswith("http://127.0.0.1:"))
        opener = build_opener(ProxyHandler({}))

        def query(path, body=None):
            request = Request(address + "/api/" + path, headers={
                "Authorization": "Bearer " + proxy, "Content-Type": "application/json",
                "X-Bloodhound-Project": "demo", "X-Bloodhound-User": "reader",
            }, data=json.dumps(body).encode() if body else None)
            with opener.open(request, timeout=50) as response:
                return json.load(response)

        report = query("reports", {"operation": "sap:SD:DEMO", "version": "1",
                                  "at": "2026-02-01T08:00:00+08:00",
                                  "changes": [{"field": "PRICE", "direction": "output", "kind": "remove"}]})
        self.assertEqual([h["service"] for h in report["paths"][-1]["hops"]],
                         ["erp", "demo-catalog", "demo-summary", "demo-web"])
        self.assertEqual(report["stats"]["features"], 1)
        self.assertEqual(report["stats"]["apis"], 2)
        def reopen():
            return query("reports/" + report["id"])
        self.assertEqual(reopen(), report)
        return reopen

    def test_extract_to_authorized_graph(self):
        # Extractor and CodeGraph subprocesses must not inherit the admin DSN.
        admin_dsn = os.environ.pop("BH_TEST_ADMIN_DSN")
        role = "bh_demo_" + secrets.token_hex(5)
        password = secrets.token_hex(20)
        env = os.environ.copy()
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as tmp, psycopg.connect(admin_dsn) as admin:
            root = Path(tmp).resolve()
            env["DEMO_DSN"] = make_conninfo(admin_dsn, dbname=admin.info.dbname, user=role, password=password)
            snapshots = list(fixtures(root))
            admin.execute(sql.SQL("CREATE ROLE {} LOGIN NOBYPASSRLS PASSWORD {}").format(
                sql.Identifier(role), sql.Literal(password)))
            admin.execute(sql.SQL("GRANT dogstack_app TO {}").format(sql.Identifier(role)))
            admin.execute("INSERT INTO dataset VALUES ('bh-demo', 'demo-owner')")
            admin.execute("""INSERT INTO consumer (id, project_id, workspace_id, audiences, db_role)
                             VALUES ('bh-demo', 'demo', 'demo-space', ARRAY['staff'], %s)""", (role,))
            admin.execute("INSERT INTO dataset_reader VALUES ('bh-demo', 'bh-demo', 'impact-analysis')")
            for snap in snapshots:
                service = snap["service"]
                admin.execute("INSERT INTO service (id, dataset_id) VALUES (%s, 'bh-demo')", (service,))
                ref = import_snapshot(admin, snap)
                promote_snapshot(admin, service, ref.commit)
                record_deployment(admin, environment="demo", service=service, artifact="demo",
                                  commit=ref.commit, started_at=datetime(2026, 1, 1, tzinfo=UTC))
            admin.commit()
            site = root / "site.json"
            site.write_text(json.dumps({"projects": {"demo": {
                "workspace": "demo-space", "consumer": "bh-demo", "dsn_env": "DEMO_DSN",
                "services": [s["service"] for s in snapshots], "bundle_root": str(root / "bundles"),
                "search_mode": "lexical", "source_users": ["reader"], "excerpt_users": ["reader"],
            }}}))

            def read(**options):
                request = dict(project="demo", user="reader", environment="demo", query="總額明細",
                               at="2026-02-01T08:00:00+08:00", **options)
                return json.loads(subprocess.check_output(
                    [sys.executable, "-B", HERE / "knowledge.py", site], cwd=root, env=env,
                    input=json.dumps(request).encode(), timeout=60,
                ))

            result = read()
            self.assertEqual(len(result["operations"]), 3, result)
            self.assertFalse(any("demo-summary@" in gap for gap in result["gaps"]), result)
            self.assertEqual(result["operations"][0]["protocol"], "ui")
            self.assertEqual(
                {(e["upstream"], e["version"], e["field"], e["use"], e["line"]) for e in result["edges"]},
                {("a" * 40, "b" * 40, "amount", "derive", 8),
                 ("b" * 40, "c" * 40, "gross", "display", 7)}, result,
            )
            self.assertTrue(all(e.get("excerpt") for e in result["edges"]))
            self.assertEqual(read(versions={"demo-catalog": ["a" * 40]}), result)
            if os.getenv("BH_TEST_SERVER"):
                reopen = self.through_server(root, site, env)
            admin.execute("UPDATE consumer SET audiences = '{}' WHERE id = 'bh-demo'")
            admin.commit()
            if os.getenv("BH_TEST_SERVER"):
                with self.assertRaises(HTTPError) as denied_report:
                    reopen()
                self.assertEqual(denied_report.exception.code, 404)
            denied = read(versions={"demo-summary": ["b" * 40]})
            self.assertEqual((denied["operations"], denied["edges"]), ([], []))
            self.assertNotIn("summary", json.dumps(denied))


if __name__ == "__main__":
    unittest.main()
