import json
import unittest
from pathlib import Path
from types import SimpleNamespace as Row

if __package__:
    from . import knowledge
    from .gaps import GAPS, Gap, listed
    from .test_knowledge import REQUEST, SITE, Client
else:
    import knowledge
    from gaps import GAPS, Gap, listed
    from test_knowledge import REQUEST, SITE, Client

MESSAGES = Path(__file__).parents[1] / "tests/server-messages.json"


class Gaps(unittest.TestCase):
    def test_every_code_is_in_the_shared_list(self):
        self.assertEqual(json.loads(MESSAGES.read_text())["adapters"], GAPS)

    def test_sentence_and_code_stay_together(self):
        pinned = Gap("gap_ci_codegraph_missing", service="web", version="abc")
        self.assertEqual(pinned, "web@abc 缺少可用的同版 CodeGraph。")
        self.assertEqual(listed([pinned, Gap("gap_entity_limit")]), {
            "gaps": ["web@abc 缺少可用的同版 CodeGraph。", "部分實體超過查詢上限，關聯可能不完整。"],
            "gapCodes": [{"code": "gap_ci_codegraph_missing", "params": {"service": "web", "version": "abc"}},
                         {"code": "gap_entity_limit"}]})
        self.assertEqual(listed([]), {"gaps": []})
        self.assertEqual(len({Gap("gap_entity_limit"), Gap("gap_entity_limit")}), 1)

    def test_a_catalog_lists_a_code_for_each_gap(self):
        result = json.loads(json.dumps(knowledge.read(Client(), None, Row(user_id="reader"), SITE, REQUEST)))
        self.assertTrue(result["gaps"])
        self.assertEqual(result["gaps"], [GAPS[note["code"]].format(**note.get("params", {})) for note in result["gapCodes"]])


if __name__ == "__main__":
    unittest.main()
