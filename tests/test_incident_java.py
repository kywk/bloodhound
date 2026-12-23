"""Synthetic Spring incident sites. Run with Dogstack v3 on PYTHONPATH."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

try:
    from dogstack.snapshot import validate_snapshot
except ModuleNotFoundError as exc:
    if exc.name != "dogstack":
        raise
    validate_snapshot = None

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docs/examples/ci"))
from incident_java import enrich


class IncidentJava(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.java = self.root / "src/main/java"
        self.java.mkdir(parents=True)
        self.snapshot = dict(schema_version=3, service="demo", repo="demo", commit="a" * 40,
                             extractor=dict(name="dogstack-spring", version="1"),
                             config_digest="sha256:" + "a" * 64, entities=[], relations=[],
                             evidence=[], coverage_gaps=[])

    def collect(self):
        extra = enrich(self.snapshot, self.root)
        if validate_snapshot:
            validate_snapshot(self.snapshot)
        self.refs = {e["id"]: e for e in self.snapshot["evidence"]}
        for item in extra:
            self.assertIn(item["evidence_id"], self.refs)
            self.assertTrue(item["kind"] and item["basis"])
        self.codes = {e["code"]: e for e in self.snapshot["entities"] if e["kind"] == "error_code"}
        return extra

    def test_shared_code_and_existing_grants(self):
        (self.java / "Codes.java").write_text('package demo; class Codes {\n'
                                             'static final String LOST = "DEMO_404"; }')
        (self.java / "Api.java").write_text('''package demo;
class Api {
  void first() { throw new Fault(Codes.LOST); }
  void second() { throw new Fault(
      "DEMO_404", "message"); }
}''')
        for line, name, audiences in [(3, "first", ["staff", "sales_agent"]), (4, "second", ["staff"])]:
            file = "src/main/java/Api.java"
            self.snapshot["evidence"].append(dict(id=name, file=file, line=line, method="source-call"))
            self.snapshot["entities"].append(dict(
                kind="symbol", id=name, title=name, summary="", keywords=[], symbol="demo.Api#" + name,
                language="java", symbol_kind="method", signature=name + "()", file=file,
                range=[line, line + 1], evidence_ids=[name], audiences=audiences, required_roles=[name]))
        before = deepcopy(self.snapshot["entities"])
        self.collect()
        self.assertEqual(self.snapshot["entities"][:2], before)
        self.assertEqual(list(self.codes), ["DEMO_404"])
        entry = self.codes["DEMO_404"]
        self.assertEqual(entry["audiences"], ["staff"])
        self.assertEqual(entry["required_roles"], ["first", "second"])
        self.assertCountEqual([self.refs[k]["line"] for k in entry["evidence_ids"]], [2, 3, 4])
        self.assertEqual([r["source"]["id"] for r in self.snapshot["relations"]], ["first", "second"])
        saved = deepcopy(self.snapshot)
        self.collect()
        self.assertEqual(saved, self.snapshot)

    def test_conversion_scopes(self):
        (self.java / "Advice.java").write_text('''class Advice {
  @ExceptionHandler(Lost.class)
  Reply handle(Lost ex) { return new Reply("DEMO_MISSING"); }
  void wrap() {
    try { load(); } catch (Failure ex) { throw new Fault("E401", ex); }
    throw new Fault("E402");
  }
}''')
        extra = self.collect()
        self.assertEqual([(x["exception"], x["code"]) for x in extra if x["kind"] == "exception_conversion"],
                         [("Lost", "DEMO_MISSING"), ("Failure", "E401")])
        self.assertEqual([r["target"]["id"] for r in self.snapshot["relations"]], ["E401", "E402"])
        self.assertTrue(all(e["audiences"] == [] for e in self.snapshot["entities"]))

    def test_distinct_offsets_and_unreferenced_fields(self):
        (self.java / "Example.java").write_text('''class Example {
  static final String MODE = "LIVE";
  static final String ERROR_UNUSED = "DEMO_UNUSED";
  static final String MISSING = "DEMO_LOST";
  void run(boolean flag) { if (flag) throw new Fault(MISSING); throw new Fault(MISSING); }
}''')
        self.collect()
        self.assertCountEqual(self.codes, ["DEMO_UNUSED", "DEMO_LOST"])
        refs = [r["evidence_ids"][0] for r in self.snapshot["relations"]]
        self.assertEqual(len(set(refs)), 2)
        self.assertEqual([self.refs[k]["line"] for k in refs], [5, 5])

    def test_dynamic_and_non_code(self):
        (self.java / "Example.java").write_text(r'''class Example {
  // throw new Fault("E001");
  /* static final String ERROR = "E002"; */
  String s = "throw new Fault(\\"E003\\");";
  void run(String suffix) {
    throw new Fault("E004" + suffix);
    throw new Fault(resolve("E005"));
    throw new Fault(Other.UNKNOWN);
    throw new Fault("ordinary message");
  }
}''')
        self.collect()
        self.assertFalse(self.codes or self.snapshot["relations"])
        self.assertEqual([self.refs[g["evidence_ids"][0]]["line"] for g in self.snapshot["coverage_gaps"]],
                         [6, 7, 8, 9])

    def test_shadowed_constant_and_dynamic_conversion(self):
        (self.java / "Api.java").write_text('''class Api {
  static final String ERROR_CODE = "E100";
  void run(String ERROR_CODE) {
    try { throw new Fault(ERROR_CODE); }
    catch (Fault ex) { throw new Wrapped(ex.getCode()); }
  }
}''')
        extra = self.collect()
        self.assertFalse(self.snapshot["relations"])
        self.assertEqual(len(self.snapshot["coverage_gaps"]), 2)
        conversion, = [x for x in extra if x["kind"] == "exception_conversion"]
        self.assertNotIn("code", conversion)
        self.assertEqual(conversion["exception"], "Fault")

    def test_skip_untrusted_paths_and_other_framework(self):
        outside = self.root / "Test.java"
        outside.write_text('class Test { void test() { throw new Fault("TEST_1"); } }')
        (self.java / "Link.java").symlink_to(outside)
        self.assertEqual(self.collect(), [])
        (self.java / "Api.java").write_text(outside.read_text())
        self.snapshot["extractor"]["name"] = "dogstack-nuxt"
        self.assertEqual(self.collect(), [])
        self.assertFalse(self.snapshot["entities"])


if __name__ == "__main__":
    unittest.main()
