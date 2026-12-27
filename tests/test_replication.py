"""Keep the complete replication in scope, including stopped or unsuccessful results."""

from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from agentcrew import replication as study
from agentcrew.probes import equal
from agentcrew.transfer import ROOT

FOLDER = ROOT / "replication"


class Replication(TestCase):
    def test_summary_preserves_all_42_arms_and_paired_order(self):
        data = study.verify_folder(FOLDER, execute=False)
        self.assertEqual(len(data["pairs"]), 21)
        self.assertEqual(sum(data["paired_wins"].values()), 21)
        tasks = list(study.schedule())
        self.assertEqual(len(set(tasks)), 42)
        for index, row in enumerate(data["pairs"]):
            first, second = tasks[index * 2 : index * 2 + 2]
            self.assertEqual(first[:2], (row["seed"], row["key"]))
            self.assertEqual(first[:2], second[:2])
            self.assertEqual(first[2], "crew" if index % 2 else "solo")
        for arm, t in data["totals"].items():
            self.assertEqual(t["runs"], 21)
            self.assertEqual(t["available"], 63)
            self.assertEqual(t["external"], sum(row[arm]["points"] for row in data["pairs"]))

    def test_stopped_arm_is_worth_zero_and_never_rerun(self):
        original = study._load

        def load(path):
            record = original(path)
            if path.name == "17-clean_checkins-solo.json":
                record.update(
                    status="error",
                    mode="stopped",
                    backend="incomplete",
                    error="Interrupted",
                    calls=[],
                    versions=[],
                    fix_rounds=0,
                    validation={},
                    generated_tests=[],
                    sources={},
                )
            return record

        with patch.object(study, "_load", side_effect=load):
            data = study.aggregate(FOLDER, execute=False)
            self.assertEqual(data["totals"]["solo"]["stopped"], 1)
            self.assertEqual(data["pairs"][0]["solo"], {"status": "error", "points": 0})
            self.assertTrue(
                study._combine(study._read_pair(FOLDER, data["pairs"][0]), data["pairs"][0])[
                    "incomplete"
                ]
            )

    def test_budget_and_role_inconsistencies_are_rejected(self):
        orig = study._load(FOLDER / "17-clean_checkins-crew.json")
        for field, val in [
            ("agent", "Solo"),
            ("stage", "unrelated"),
            ("completion_tokens", 641),
            ("start_ms", -10),
            ("end_ms", True),
            ("response", False),
        ]:
            r = deepcopy(orig)
            r["calls"][0][field] = val
            with self.subTest(field=field), self.assertRaises(ValueError):
                study._check_trace(r)
        r = deepcopy(orig)
        r["generated_tests"][3]["origin"] = "tester-baseline"
        with self.assertRaises(ValueError):
            study._check_trace(r)
        orig["sources"]["edges"] = "fixture"
        with self.assertRaises(ValueError):
            study._check_trace(orig)

    def test_replay_exposes_a_crew_miss_and_both_reports(self):
        d = study.recheck_pair(FOLDER, 11)
        self.assertEqual((d["key"], d["seed"]), ("is_prime", 59))
        self.assertEqual((d["solo"]["external"], d["crew"]["external"]), (3, 2))
        self.assertEqual(
            d["crew"]["misses"][0],
            dict(expr="is_prime(-7)", actual="raises ValueError", expected="False"),
        )
        self.assertEqual(d["cross"]["solo"]["count"], 6)
        self.assertEqual(d["cross"]["tester"]["count"], 3)
        self.assertEqual(d["cross"]["edges"]["count"], 3)

    def test_summary_and_crossover_tampering_raise(self):
        real = study._load
        original = real(FOLDER / "summary.json")
        altered = deepcopy(original)
        altered["totals"]["solo"]["stopped"] = False
        self.assertFalse(equal(original, altered))
        with (
            patch.object(
                study,
                "_load",
                side_effect=lambda p: altered if p.name == "summary.json" else real(p),
            ),
            self.assertRaises(ValueError),
        ):
            study.verify_folder(FOLDER, execute=False)
        with (
            patch.object(study, "verify_record"),
            patch.object(study, "_combine", return_value={}),
            self.assertRaises(ValueError),
        ):
            study.recheck_pair(FOLDER, 0)

    def test_incomplete_schedule_and_existing_directory(self):
        with patch.object(study, "schedule", return_value=iter([])), self.assertRaises(ValueError):
            study.verify_folder(FOLDER, execute=False)
        with patch.object(study, "LLMBackend") as client, self.assertRaises(FileExistsError):
            client.return_value.endpoint = "127.0.0.1"
            study.measure(FOLDER)

    def test_loopback_required_for_collecting_a_new_study(self):
        with patch.object(study, "LLMBackend") as client, self.assertRaises(ValueError):
            client.return_value.local = False
            study.measure(FOLDER)
