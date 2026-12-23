"""Synthetic, versioned service builds used by the incident integration replay."""
from argparse import Namespace
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from dogstack.analyze import analyze

CI = Path(__file__).resolve().parents[1] / "docs/examples/ci"
sys.path.insert(0, str(CI))
import service_index as index


def build(storage, service, commit, run, *, code="E-17", offset=0):
    """Build from a synthetic tree with explicit test version labels. No publication."""
    repo = "https://example.invalid/" + service
    bundle = storage / service / commit / run
    bundle.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "project"
        shutil.copytree(Path(os.environ["DOGSTACK_CHECKOUT"]) / "fixtures/spring", root)
        config = root / "config.json"
        config.write_text(json.dumps(json.loads(config.read_bytes()) | {"max_call_depth": 4}))
        controller = root / "src/main/java/demo/spring/WidgetController.java"
        body = ('kafkaTemplate.send("demo.items", filters);\n'
                '        kafkaTemplate.send(filters.get("channel"), filters);\n'
                '        try { if (limit < 0) throw new IllegalArgumentException(); }\n'
                '        catch (IllegalArgumentException ex) { throw new IllegalStateException("' + code + '"); }')
        controller.write_text(controller.read_text().replace(
            'return Map.of("items"', '\n' * offset + body + '\n        return Map.of("items"', 1))
        snapshot = analyze(root=root, commit=commit, service=service, repo=repo)
        index.write_bundle(snapshot, root, bundle, run=run, incidents=True)
    args = Namespace(service=service, repo=repo, commit=commit, bundle=bundle, framework="spring")
    state, digest = index.check_bundle(args)
    if state != "complete":
        raise RuntimeError("incident replay requires CodeGraph")
    return args, digest


class IncidentBundles(unittest.TestCase):
    def test_two_builds_and_two_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            a, first = build(root, "portal", "1" * 40, "one")
            b, repeat = build(root, "portal", "1" * 40, "two")
            other, changed = build(root, "portal", "2" * 40, "three", offset=4)
            self.assertEqual(first, repeat)
            self.assertNotEqual(first, changed)
            lines = []
            for item in (a, b, other):
                snapshot = json.loads((item.bundle / "snapshot.json").read_bytes())
                errors = {e["id"] for e in snapshot["entities"]
                          if e["kind"] == "error_code" and e["code"] == "E-17"}
                refs = {k for r in snapshot["relations"] if r["kind"] == "raises"
                        and r["target"]["id"] in errors for k in r["evidence_ids"]}
                records = json.loads((item.bundle / "evidence.json").read_bytes())["incident"]
                self.assertTrue(any(r["kind"] == "exception_conversion" and r["evidence_id"] in refs
                                    for r in records))
                self.assertIn(("message_send", "demo.items"),
                              {(r["kind"], r.get("channel")) for r in records})
                self.assertIn("dynamic_send", {r["basis"] for r in records if r["kind"] == "gap"})
                lines.append([e["line"] for e in snapshot["evidence"] if e["id"] in refs])
            self.assertEqual(lines[0], lines[1])
            self.assertNotEqual(lines[0], lines[2])
            pointer = b.bundle.parent / "published.json"
            index.select_run(b, pointer, "complete")
            index.select_run(a, pointer.with_name("preview.json"), "complete")
            self.assertEqual(json.loads(pointer.read_bytes()), {
                "run": "two", "manifest_sha256": index.digest(b.bundle / "manifest.json")})
            shutil.copyfile(other.bundle / "manifest.json", b.bundle / "manifest.json")
            with self.assertRaises(ValueError):
                index.check_bundle(b)


if __name__ == "__main__":
    unittest.main()
