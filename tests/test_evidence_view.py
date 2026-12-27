"""Offline handoff integrity. No browser, network or model needed."""

import hashlib
import json
import re
import unittest

from tools.evidence_view import ROOT, build


class EvidenceViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = (ROOT / "index.html").read_text(encoding="utf-8")
        raw = cls.document.split('id="records">', 1)[1].split("</script>", 1)[0]
        cls.records = json.loads(raw)

    def test_standalone_page_matches_its_sources(self):
        self.assertEqual(build(), self.document)
        self.assertIn("default-src 'none'", self.document)
        self.assertNotIn("<script src", self.document)
        self.assertNotIn("@@RECORDS@@", self.document)

    def test_fixed_draft_and_control(self):
        case = self.records["case"]
        draft_hash = hashlib.sha256(case["draft"].encode()).hexdigest()
        self.assertEqual(case["hash"], draft_hash)
        self.assertEqual(sum(row["origin"] == "solo" for row in case["rows"]), 6)
        failed = [row["origin"] for row in case["rows"] if row["status"] == "fail"]
        self.assertEqual(failed, ["coder-b:mixed-case-duplicates"])
        for label, count in (("control", 2), ("hint", 3)):
            path = case["paths"][label]
            self.assertEqual(path["passed"], 9)
            self.assertEqual(sum(row["status"] == "pass" for row in path["external"]), count)

    def test_all_drafts_and_test_groups(self):
        study = self.records["study"]
        pairs = study["pairs"]
        self.assertEqual(len({(p["task"], p["seed"]) for p in pairs}), 21)
        self.assertEqual(study["repeated"], 21)
        executions, unique = 0, 0
        for pair in pairs:
            for arm in ("solo", "crew"):
                draft = pair[arm]
                self.assertEqual(
                    hashlib.sha256(draft["code"].encode()).hexdigest(), draft["sha256"]
                )
                expressions = []
                for batch in draft["batches"].values():
                    self.assertEqual(len(batch["inputs"]), 3)
                    self.assertEqual(batch["passed"] + len(batch["failures"]), 3)
                    expressions.extend(batch["inputs"])
                executions += len(expressions)
                unique += len(set(expressions))
        self.assertEqual((executions, unique), (378, 252))

    def test_equal_slot_control_reproduces_all_embedded_values(self):
        from agentcrew.matched import verify
        from agentcrew.probes import equal

        summary = verify()
        self.assertTrue(equal(self.records["matched"], summary))
        self.assertEqual(len(summary["pairs"]), 21)
        for p, frozen in zip(summary["pairs"], self.records["study"]["pairs"], strict=True):
            self.assertEqual((p["task"], p["seed"]), (frozen["task"], frozen["seed"]))
            self.assertEqual(p["draft_sha256"], frozen["solo"]["sha256"])
            for arm in ("visible", "blind"):
                self.assertEqual(len(p[arm]["external_misses"]), 3 - p[arm]["external"])

    def test_only_the_viewer_script_is_executable(self):
        scripts = re.findall(r"<script(.*?)>(.*?)</script>", self.document, re.S)
        self.assertEqual(
            [attr for attr, _ in scripts], [' type="application/json" id="records"', ""]
        )
        self.assertNotIn("<", scripts[0][1])
        self.assertNotIn(".innerHTML", scripts[1][1])
