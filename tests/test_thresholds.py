"""Patch lab discovers additional integer inputs without changing the original comparison."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase

from agentcrew.export import render_patch_tests
from agentcrew.patchlab import LIMIT, THRESHOLD_LIMIT, compare_inputs, compare_pair, probes
from agentcrew.runner import RunnerError

SHIPPING = """def shipping_fee(grams):
    if grams >= 500:
        return 0
    return 15
"""
PROPOSAL = SHIPPING.replace(">=", ">")
REQUEST = dict(reference=SHIPPING, candidate=PROPOSAL, examples=[100, 498, 1200])


def check(reference, candidate=None, examples=None):
    return compare_pair(
        dict(reference=reference, candidate=candidate or reference, examples=examples or [100])
    )


def additions(report):
    return [item["arg"] for item in report["rows"] if item["origin"] == "ast"]


class Thresholds(TestCase):
    def test_exact_old_rows_are_the_control(self):
        old = compare_pair(REQUEST, discover=False)
        new = compare_pair(REQUEST)
        self.assertEqual((len(old["rows"]), old["differences"]), (15, 0))
        self.assertEqual(old["rows"], new["rows"][:15])
        self.assertEqual(additions(new), [500, 501])
        self.assertEqual(new["differences"], 1)
        first = new["rows"][15]
        self.assertEqual((first["reference"], first["candidate"]), ({"value": 0}, {"value": 15}))
        self.assertIsNone(first["seed"])
        meta = new["thresholds"]
        self.assertEqual((meta["baseline_inputs"], meta["baseline_differences"]), (15, 0))
        self.assertEqual((meta["added"], meta["added_differences"]), (2, 1))
        self.assertEqual(
            meta["cutoffs"],
            [
                dict(
                    value=500,
                    sources=[
                        dict(version="reference", line=2, op=">="),
                        dict(version="candidate", line=2, op=">"),
                    ],
                    points=[
                        dict(arg=499, origin="local"),
                        dict(arg=500, origin="ast"),
                        dict(arg=501, origin="ast"),
                    ],
                )
            ],
        )

    def test_examples_and_local_variants_keep_their_credit(self):
        for arg, origin in ((500, "example"), (499, "local")):
            with self.subTest(arg=arg):
                result = compare_pair(dict(REQUEST, examples=[100, arg, 1200]))
                failures = [r for r in result["rows"] if not r["match"]]
                self.assertEqual([(x["arg"], x["origin"]) for x in failures], [(500, origin)])
                self.assertEqual(result["thresholds"]["baseline_differences"], 1)
                self.assertEqual(result["thresholds"]["added_differences"], 0)
                self.assertNotIn(500, additions(result))
        self.assertEqual(check(SHIPPING, examples=[500])["thresholds"]["added"], 0)

    def test_both_versions_signed_chains_reversed_operands_and_overlap(self):
        old = "def tier(x):\n    return -50 < x <= +75"
        new = "def tier(total):\n    # revised\n    return 76 >= total > -50"
        result = check(old, new)
        self.assertEqual(additions(result), [76, 75, -50, 77, 74, -51, -49])
        revised, original, shared = result["thresholds"]["cutoffs"]
        self.assertEqual(shared["sources"][0]["op"], ">")
        self.assertEqual(shared["sources"][1]["op"], ">")
        self.assertEqual(revised["sources"], [dict(version="candidate", line=3, op="<=")])
        self.assertEqual(original["sources"], [dict(version="reference", line=2, op="<=")])
        self.assertEqual(revised["points"][0], original["points"][1])
        self.assertEqual([x["arg"] for x in result["rows"] if not x["match"]], [76])

    def test_candidate_only_comparison_and_changed_exception(self):
        old = "def trial(x): return 0"
        new = "def trial(x):\n    if 409 == x: raise ValueError\n    return 0"
        result = check(old, new)
        self.assertEqual(additions(result), [409, 408, 410])
        row = next(r for r in result["rows"] if not r["match"])
        self.assertEqual(row["candidate"], {"raises": "ValueError"})
        self.assertIn("Candidate L2", row["rule"])

    def test_input_types_and_out_of_domain_literals(self):
        code = "def label(x): return x == 700"
        for examples in (["15"], [[55]], [["text", 5], "other"]):
            with self.subTest(examples=examples):
                result = check(code, examples=examples)
                self.assertFalse(result["thresholds"]["integer_examples"])
                self.assertEqual(result["thresholds"]["cutoffs"], [])
                self.assertEqual(additions(result), [])
        self.assertEqual(additions(check(code, examples=["700", [700], 5])), [700, 699, 701])
        big = 2**120
        result = check(f"def tier(n): return -10001 <= n < 10000 and n != {big}")
        self.assertEqual(additions(result), [10000, -10000, 9999])
        low, high, huge = result["thresholds"]["cutoffs"]
        self.assertEqual(low["points"][0], {"origin": "out_of_range"})
        self.assertEqual(high["points"][2], {"origin": "out_of_range"})
        self.assertEqual(huge["value"], str(big))
        self.assertEqual(huge["points"], [{"origin": "out_of_range"}] * 3)
        self.assertEqual(result["thresholds"]["skipped"], [])

    def test_no_guesses_from_booleans_floats_expressions_or_shadowed_names(self):
        code = """def grade(x):
    lower = 77
    flags = [x < 600 for x in [100, 500]]
    allowed = x != True and x != -False and x > 42.0 and x >= lower
    adjusted = 30 < x * 2 and x < 50 + 99
    x = x + 1
    return x >= 900
"""
        result = check(code)
        self.assertEqual(result["thresholds"]["cutoffs"], [])
        self.assertEqual(additions(result), [])
        with self.assertRaises(ValueError):
            check(code, examples=[True])
        with self.assertRaises(RunnerError):
            check(code, "def grade(x): return x < mystery(190)")

    def test_budget_prioritizes_centers_from_both_versions_without_eviction(self):
        old = "def fee(x): return " + " or ".join(f"x == {n * 10}" for n in range(20, 40))
        new = "def fee(x): return x != -500"
        examples = [3 * k + 2 for k in range(8)]
        result = check(old, new, examples)
        self.assertEqual(result, check(old, new, examples))
        meta = result["thresholds"]
        self.assertEqual(meta["baseline_inputs"], len(examples) + LIMIT)
        self.assertEqual(meta["added"], THRESHOLD_LIMIT)
        self.assertEqual(additions(result), [200, -500, *range(210, 310, 10)])
        self.assertEqual(len(meta["skipped"]), 21 * 3 - THRESHOLD_LIMIT)
        self.assertEqual(meta["cutoffs"][-1]["points"][1], dict(arg=390, origin="budget"))
        self.assertTrue(set(additions(result)).isdisjoint(meta["skipped"]))
        self.assertEqual(meta["baseline_differences"], meta["baseline_inputs"])
        self.assertEqual(result["differences"], meta["baseline_differences"])

    def test_fixed_comparison_manifests_never_gain_extra_rows(self):
        inputs = probes(REQUEST["examples"])
        original = compare_inputs(SHIPPING, PROPOSAL, inputs, 3)
        self.assertEqual(compare_pair(REQUEST, discover=False), original)
        self.assertNotIn("thresholds", original)
        self.assertEqual(len(original["rows"]), len(inputs))

    def test_edited_cutoff_at_end_gets_priority_even_with_a_full_budget(self):
        prefix = "def fee(x):\n    if " + " or ".join(f"x == {n * 10}" for n in range(20, 40))
        old = prefix + ": return 9\n    if x >= 789: x = 0\n    return x"
        new = old.replace(">=", ">")
        result = check(old, new)
        self.assertEqual(additions(result)[0], 789)
        self.assertEqual([x["arg"] for x in result["rows"] if not x["match"]], [789])
        self.assertTrue(result["thresholds"]["skipped"])

    def test_cli_switch_and_downloaded_tests_reproduce_both_outcomes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = [root / name for name in ("old.py", "new.py", "examples.json")]
            contents = (SHIPPING, PROPOSAL, json.dumps(REQUEST["examples"]))
            for path, text in zip(files, contents, strict=True):
                path.write_text(text, encoding="ascii")
            cmd = [sys.executable, "-B", "-m", "agentcrew.patchlab", *files]
            for flags, status in [(["--no-thresholds"], 0), ([], 1)]:
                run = subprocess.run(
                    cmd + flags,
                    cwd=Path(__file__).resolve().parents[1],
                    capture_output=True,
                    timeout=15,
                    check=False,
                )
                self.assertEqual(run.returncode, status, run.stderr)
                report = json.loads(run.stdout)
                self.assertEqual(report["differences"], status)
                (root / "test_solution.py").write_text(render_patch_tests(report), encoding="ascii")
                for source in (SHIPPING, PROPOSAL):
                    (root / "solution.py").write_text(source, encoding="ascii")
                    trial = subprocess.run(
                        [sys.executable, "-B", "-S", "test_solution.py"],
                        cwd=root,
                        capture_output=True,
                        timeout=15,
                        check=False,
                    )
                    self.assertEqual(
                        trial.returncode, status if source == PROPOSAL else 0, trial.stderr
                    )
                    self.assertIn(b"Ran 17 tests" if status else b"Ran 15 tests", trial.stderr)
                    if trial.returncode:
                        self.assertIn(b"subject(500)", trial.stderr)
