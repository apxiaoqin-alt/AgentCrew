"""The evidence checked into this repository is part of the release contract."""

import json
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase

from agentcrew.replay import verify_record
from agentcrew.study import STUDY_TASKS, read_example, summarize
from agentcrew.transfer import ROOT, verify_case, verify_transfer


class RecordedRuns(TestCase):
    def test_all_study_rows_reproduce(self):
        study = read_example("study")
        self.assertEqual([row["key"] for row in study["rows"]], list(STUDY_TASKS))
        for row in study["rows"]:
            for role in ("solo", "crew"):
                key = row["key"]
                f = ROOT / "runs" / f"{key}-{role}.json"
                r = json.loads(f.read_text(encoding="utf-8"))
                with self.subTest(role=role, key=key):
                    self.assertEqual(r["track"], role)
                    self.assertEqual(r["mode"], "live")
                    self.assertFalse(r["fallback_occurred"])
                    self.assertEqual(r["model"], study["model"])
                    self.assertEqual(len(r["calls"]), 4)
                    self.assertEqual(row[role], summarize(SimpleNamespace(**r)))
                    self.assertTrue(verify_record(r)["reproduced"])
                    if role == "crew":
                        coder_a, coder_b = [
                            next(c for c in r["calls"] if c["stage"] == stage)
                            for stage in ("draft", "edges")
                        ]
                        self.assertLess(
                            max(coder_a["start_ms"], coder_b["start_ms"]),
                            min(coder_a["end_ms"], coder_b["end_ms"]),
                        )

    def test_video_run_includes_a_real_repair_path(self):
        live = read_example("live")
        self.assertEqual(live["mode"], "live")
        self.assertFalse(live["fallback_occurred"])
        self.assertEqual(
            [c["stage"] for c in live["calls"]], ["plan", "draft", "edges", "baseline", "repair_1"]
        )
        self.assertEqual(live["comparison"]["extra_failures"], 1)
        self.assertEqual(live["comparison"]["baseline_passed"], 2)
        self.assertEqual(live["status"], "passed")
        data = verify_record(live)
        self.assertEqual([v["passed"] for v in data["revisions"]], [4, 6])

    def test_control_and_diagnosis_preserve_original_data(self):
        result = verify_case()
        self.assertTrue(result["matched_inputs"])
        self.assertEqual(result["new_failures"], ["coder-b:mixed-case-duplicates"])
        self.assertEqual([r["passed"] for r in result["revisions"]], [8, 9])
        self.assertEqual(result["validation"]["final"]["passed"], 3)
        control = result["without_diagnosis"]
        self.assertEqual(control["new_failures"], result["new_failures"])
        self.assertEqual([r["passed"] for r in control["revisions"]], [8, 8, 9])
        self.assertEqual(control["validation"]["final"]["passed"], 2)
        for key, has_hint in (("control", False), ("transfer", True)):
            record = read_example(key)
            self.assertEqual(
                any("Send a static diagnosis" in e["message"] for e in record["events"]), has_hint
            )

    def test_earlier_failed_repair_is_also_replayable(self):
        record = json.loads((ROOT / "transfer-before.json").read_text(encoding="utf-8"))
        self.assertEqual(record["status"], "failed")
        self.assertTrue(verify_transfer(record)["reproduced"])

    def test_modified_source_expected_results_or_attribution_rejected(self):
        original = read_example("live")
        for branch, field, invalid in [
            ("versions", "sha256", "incorrect"),
            ("generated_tests", "name", "absent"),
            ("generated_tests", "expected_repr", "None"),
            ("generated_tests", "arg", "tampered"),
            ("coder_b_findings", "id", "missing"),
        ]:
            record = deepcopy(original)
            record[branch][0][field] = invalid
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_record(record)

    def test_misleading_scores_rejected(self):
        record = read_example("transfer")
        record["comparison"]["extra_failures"] = 99
        with self.assertRaises(ValueError):
            verify_record(record)
        record = read_example("live")
        record["versions"][0]["suite"]["rows"][0]["actual"] = "wrong"
        with self.assertRaises(ValueError):
            verify_record(record)
