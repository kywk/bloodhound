"""Full service CI/CD replay. Requires an empty, migrated, disposable Dogstack database."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import unittest

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "docs/examples/ci"
sys.path.insert(0, str(ROOT / "adapters"))
from ci_evidence import directory
from types import SimpleNamespace


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/v1/embeddings":
            reply = {"data": [{"index": i, "embedding": [1, 2, 3, 4]}
                              for i in range(len(body["input"]))]}
        elif self.path == "/v1/chat/completions" and self.headers.get("Authorization") == "Bearer demo":
            candidate = json.loads(body["messages"][1]["content"])["candidates"][0]
            entry = {"kind": candidate["kind"], "id": candidate["id"], "status": "ai_proposed",
                     "field": "keywords", "value": ["合成測試"], **candidate["locations"][0]}
            reply = {"choices": [{"message": {"content": json.dumps({"entries": [entry]})}}]}
        else:
            self.send_error(403)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())


class Pipeline(unittest.TestCase):
    def test_jobs(self):
        dsn = os.environ.pop("BH_TEST_ADMIN_DSN")
        checkout = Path(os.environ["DOGSTACK_CHECKOUT"]).resolve()
        commit = subprocess.check_output(["git", "-C", checkout, "rev-parse", "HEAD"], text=True).strip()
        with tempfile.TemporaryDirectory() as tmp, psycopg.connect(dsn) as admin:
            gateway = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Gateway))
            threading.Thread(target=gateway.serve_forever, daemon=True).start()
            self.addCleanup(gateway.shutdown)
            url = "http://127.0.0.1:%d/v1" % gateway.server_port
            admin.execute("INSERT INTO dataset VALUES ('ci-demo', 'demo-owner')")
            for profile, fixture, service in (("frontend", "nuxt", "demo-nuxt-web"),
                                               ("backend", "spring", "demo-widgets")):
                role, password = "ci_" + secrets.token_hex(6), secrets.token_hex(16)
                admin.execute(sql.SQL("CREATE ROLE {} LOGIN NOBYPASSRLS PASSWORD {} IN ROLE dogstack_ci").format(
                    sql.Identifier(role), sql.Literal(password)))
                admin.execute("INSERT INTO service (id, dataset_id, ci_role) VALUES (%s,'ci-demo',%s)",
                              (service, role))
                admin.commit()
                reader = make_conninfo(dsn, dbname=admin.info.dbname, user=role, password=password)
                storage = Path(tmp).resolve()
                env = {k: v for k, v in os.environ.items()
                       if not k.startswith(("CI_", "BH_", "DOGSTACK_", "PG", "DEPLOYED_", "REMOVED_"))}
                env.update(CI_PROJECT_DIR=str(checkout), CI_PROJECT_URL="https://example.invalid/" + service,
                           CI_COMMIT_SHA=commit, CI_PIPELINE_SOURCE="push", CI_DEFAULT_BRANCH="main",
                           CI_COMMIT_BRANCH="main", CI_COMMIT_REF_PROTECTED="true", DOGSTACK_DSN=reader,
                           DOGSTACK_SERVICE=service, BH_PROFILE=profile, BH_SERVICE_DIR="fixtures/" + fixture,
                           BH_PRIVATE_ROOT=str(storage / "release"), BH_INCLUDE_SOURCES="1", BH_INCIDENT_INDEX="1",
                           BH_AI_COMMAND=str(CI / "llm_gateway.py"), BH_AI_ENDPOINT=url + "/chat/completions",
                           BH_AI_MODEL="demo", BH_AI_KEY="demo", BH_CD_DSN=reader,
                           DOGSTACK_EMBED_BASE_URL=url, DOGSTACK_EMBED_MODEL="demo", DOGSTACK_EMBED_DIMENSIONS="4",
                           DEPLOYED_AT="2026-02-01T10:00:00+08:00", DEPLOYED_COMMIT=commit,
                           DEPLOYED_ENVIRONMENT="test", DEPLOYED_ARTIFACT="demo", DEPLOYED_INSTANCE="one",
                           DEPLOYED_RELEASE="r1")

                def job(action, number, ok=True, **more):
                    proc = subprocess.run([sys.executable, "-B", CI / "pipeline.py", action],
                                          env=dict(env, CI_JOB_ID=str(number)) | more, cwd=storage,
                                          capture_output=True, text=True, timeout=90)
                    self.assertEqual(proc.returncode == 0, ok, proc.stderr.replace(password, "***"))
                    return proc.stderr

                mr = dict(CI_PIPELINE_SOURCE="merge_request_event", CI_MERGE_REQUEST_SOURCE_PROJECT_ID="1",
                          CI_PROJECT_ID="1", CI_COMMIT_REF_PROTECTED="false", DOGSTACK_DSN="invalid")
                job("index", 1, False, **(mr | {"CI_PROJECT_ID": "2"}))
                job("index", 2, **mr)
                job("index", 3, **mr, BH_PREVIEW_ROOT=str(storage / "preview"), BH_PREVIEW_DSN=reader)
                job("propose", 4, False, **mr)
                job("record", 5, False, **mr)
                job("index", 6, False, CI_COMMIT_REF_PROTECTED="false")
                job("record", 7)
                job("record", 8)
                version = storage / "release" / service / commit
                self.assertFalse(version.exists())
                job("propose", 9)
                self.assertTrue((version / "proposals/9/metadata.proposed.yaml").is_file())
                self.assertIn("missing DOGSTACK_EMBED_MODEL", job("index", 10, False, DOGSTACK_EMBED_MODEL=""))
                self.assertEqual(json.loads((version / "published.json").read_bytes())["run"], "10")
                args = ["--service", service, "--repo", env["CI_PROJECT_URL"], "--commit", commit]
                subprocess.run(["sh", CI / (profile + ".sh"), "embed", *args, "--bundle", version / "10"],
                               cwd=storage, env=env, check=True)
                job("index", 11)
                ref = SimpleNamespace(service=service, commit=commit)
                selected = directory({"bundle_root": storage / "release"}, ref)
                self.assertEqual(selected, version / "11")
                evidence = json.loads((selected / "evidence.json").read_bytes())
                self.assertTrue(evidence["sources"])
                self.assertEqual(evidence["snapshot_sha256"],
                                 hashlib.sha256((selected / "snapshot.json").read_bytes()).hexdigest())
                job("record", 12, False, DEPLOYED_COMMIT="0" * 40)
                for i in (13, 14):
                    job("record", i, REMOVED_AT="2026-02-01T10:15:00+08:00")

            for table in ["snapshot", "snapshot_release", "deployment"]:
                self.assertEqual(admin.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(
                    sql.Identifier(table))).fetchone()[0], 2)
            rows = admin.execute("SELECT EXTRACT(EPOCH FROM ended_at - started_at),release_label FROM deployment")
            self.assertEqual(rows.fetchall(), [(900, "r1")] * 2)
            count = admin.execute("SELECT COUNT(*) FROM entity_embedding").fetchone()[0]
            self.assertGreater(count, 0)
            print(f"Published 2 snapshots and {count} embeddings. Closed two 900-second intervals.")


if __name__ == "__main__":
    unittest.main()
