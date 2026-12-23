"""Offline smoke test using the public Nuxt and Spring fixtures of a Dogstack checkout."""

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest


CI = Path(__file__).resolve().parents[1] / "docs/examples/ci"


class ReferenceJobs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(os.environ["DOGSTACK_CHECKOUT"]).resolve()
        cls.sha = subprocess.check_output(
            ["git", "-C", cls.source, "rev-parse", "HEAD"], text=True,
        ).strip()

    def test_jobs(self):
        for name, fixture, service in (
            ("frontend", "nuxt", "demo-nuxt-web"),
            ("backend", "spring", "demo-widgets"),
        ):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                bundle = root / "bundle"
                args = ["--service", service, "--repo", "https://example.invalid/" + service,
                        "--commit", self.sha, "--root", self.source / "fixtures" / fixture]

                def job(action, dest, *options, success=True, overrides=None):
                    cmd = ["sh", CI / f"{name}.sh", action, "--bundle", dest, *args, *options]
                    env = os.environ.copy()
                    env.pop("DOGSTACK_DSN", None)
                    env.update(overrides or {})
                    result = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True)
                    self.assertEqual(result.returncode == 0, success, result.stderr)
                    return result.stderr

                job("build", bundle, "--include-sources", "--incidents")
                snapshot = (bundle / "snapshot.json").read_bytes()
                evidence = json.loads((bundle / "evidence.json").read_bytes())
                self.assertEqual(evidence["snapshot_sha256"], hashlib.sha256(snapshot).hexdigest())
                self.assertIsInstance(evidence["incident"], list)
                self.assertTrue(evidence["sources"])
                for path, digest in evidence["sources"].items():
                    self.assertEqual(hashlib.sha256((bundle / "source" / path).read_bytes()).hexdigest(), digest)
                data = json.loads(snapshot)
                self.assertEqual((data["schema_version"], data["service"], data["commit"]),
                                 (3, service, self.sha))
                self.assertTrue(data["entities"])
                job("verify", bundle)
                source = bundle / "source" / next(iter(evidence["sources"]))
                saved_source = source.read_bytes()
                source.write_bytes(b"other version")
                self.assertIn("source mismatch", job("verify", bundle, success=False))
                source.write_bytes(saved_source)
                mappings = root / "mappings.json"
                mappings.write_text(json.dumps({"service": service, "commit": self.sha, "mappings": [{
                    "status": "reviewed", "evidence_id": data["evidence"][0]["id"],
                    "from": "demo:GET /example", "to": data["entities"][0]["id"],
                    "field": "*", "use": "unknown"
                }]}))
                job("build", root / "mapped", "--mappings", mappings)
                job("verify", root / "mapped")
                mappings.write_text(mappings.read_text().replace(self.sha, "f" * 40))
                self.assertIn("different service or version", job("build", root / "wrong",
                                                                "--mappings", mappings, success=False))
                info = json.loads((bundle / "manifest.json").read_bytes())
                self.assertEqual(info["run"], bundle.name)
                original = (bundle / "manifest.json").read_bytes()
                for key in ("run", "content_digest"):
                    (bundle / "manifest.json").write_text(json.dumps(info | {key: "wrong"}))
                    self.assertIn("wrong run or snapshot digest", job("verify", bundle, success=False))
                (bundle / "manifest.json").write_bytes(original)
                self.assertGreater(info["codegraph"]["nodeCount"], 0)
                with sqlite3.connect((bundle / "codegraph.db").as_uri() + "?mode=ro", uri=True) as db:
                    self.assertEqual(db.execute("PRAGMA quick_check").fetchone(), ("ok",))
                db.close()
                agent = root / "synthetic-agent"
                agent.write_text("""#!/usr/bin/env python3
import json, sys
candidate = json.load(sys.stdin)["candidates"][0]
print(json.dumps({"entries": [{
    "kind": candidate["kind"], "id": candidate["id"], "status": "ai_proposed",
    "field": "keywords", "value": ["demo"], **candidate["locations"][0]
}]}))
""", encoding="utf-8")
                agent.chmod(0o700)
                job("propose", root / "proposed", "--agent", agent)
                self.assertTrue((root / "proposed/metadata.proposed.yaml").is_file())
                self.assertEqual((bundle / "snapshot.json").read_bytes(), snapshot)
                agent.write_text(agent.read_text().replace('"keywords"', '"audiences"'))
                error = job("propose", root / "denied", "--agent", agent, success=False)
                self.assertIn("unapproved AI metadata", error)
                self.assertFalse((root / "denied").exists())
                (bundle / "codegraph.db").write_bytes(b"wrong version")
                error = job("preview", bundle, success=False)
                self.assertIn("artifact mismatch: codegraph.db", error)

                # The two independent indexers must not discard each other's work.
                for tool, saved in (("dogstack", "codegraph.db"), ("codegraph", "snapshot.json")):
                    tools = root / ("missing-" + tool)
                    tools.mkdir()
                    (tools / tool).write_text("#!/bin/sh\nexit 23\n")
                    (tools / tool).chmod(0o700)
                    partial = tools / "partial"
                    job("build", partial, success=tool == "codegraph",
                        overrides={"PATH": str(tools) + os.pathsep + os.environ["PATH"]})
                    manifest = json.loads((partial / "manifest.json").read_bytes())
                    self.assertEqual(manifest["sha256"], {saved: hashlib.sha256((partial / saved).read_bytes()).hexdigest()})
                    status = manifest["codegraph"]["index"] if tool == "codegraph" else manifest[tool]
                    self.assertEqual(status["state"], "unavailable")
                    if tool == "dogstack":
                        self.assertIn("snapshot unavailable", job("release", partial, success=False))


if __name__ == "__main__":
    unittest.main()
