"""Behavioral and export checks for user-defined patches."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase

from agentcrew.crossover import crossover
from agentcrew.export import render_patch_tests
from agentcrew.patchlab import compare_pair, probes
from agentcrew.runner import RunnerError
from agentcrew.study import read_example

BASE = "def queue_for(minutes):\n    return 'priority' if minutes >= 30 else 'standard'\n"
PATCH = BASE.replace(">=", ">")
REQUEST = {"reference": BASE, "candidate": PATCH, "examples": [5, 29, 75]}


class PatchLab(TestCase):
    def test_unchanged_examples_and_a_new_witness(self):
        report = compare_pair(REQUEST)
        self.assertEqual(report["differences"], 1)
        self.assertEqual(report["generated"], 13)
        self.assertEqual(report["thresholds"]["baseline_inputs"], 15)
        self.assertEqual(report["thresholds"]["added_differences"], 0)
        self.assertEqual([r["arg"] for r in report["rows"] if r["origin"] == "ast"], [31])
        failed = [r for r in report["rows"] if not r["match"]]
        self.assertEqual(
            (failed[0]["arg"], failed[0]["origin"], failed[0]["seed"]), (30, "local", 1)
        )

    def test_custom_returns_and_types(self):
        base = "def divide(x):\n    return x // 1"
        report = compare_pair(dict(reference=base, candidate=base.replace("//", "/"), examples=[2]))
        first = report["rows"][0]
        self.assertFalse(first["match"])
        self.assertEqual((first["reference_display"], first["candidate_display"]), ("2", "2.0"))

    def test_independent_inputs(self):
        f = "def consume(xs):\n    return xs.pop() if xs else None"
        request = dict(reference=f, candidate=f, examples=[[1, 2], ["A"]])
        result = compare_pair(request)
        self.assertEqual(result["differences"], 0)
        self.assertEqual(result["rows"][0]["arg"], [1, 2])

    def test_exception_is_visible(self):
        f = "def lookup(xs):\n    return xs[0]"
        r = compare_pair(dict(reference=f, candidate=f, examples=[["hello"]]))
        self.assertGreater(r["exceptions"], 0)
        self.assertEqual(r["differences"], 0)

    def test_budgets_guard_invalid_data(self):
        for seeds in ([], [None], [True], [1, 1], [[{}]], ["x" * 97], [10001], list(range(9))):
            with self.subTest(seeds=seeds), self.assertRaises(ValueError):
                probes(seeds)
        self.assertLessEqual(len(probes(["Name" + str(i) for i in range(8)])), 24)

    def test_mismatched_or_unsupported_functions_stop(self):
        for candidate in ("def other(x):\n    return x", "def queue_for(x):\n    return foo(x)"):
            with self.assertRaises(RunnerError):
                compare_pair(dict(REQUEST, candidate=candidate))

    def test_downloaded_regressions_pass_reference_and_fail_patch(self):
        report = compare_pair(REQUEST)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "test_solution.py").write_text(render_patch_tests(report), encoding="ascii")
            for code, expected in [(BASE, 0), (PATCH, 1)]:
                (p / "solution.py").write_text(code, encoding="ascii")
                r = subprocess.run(
                    [sys.executable, "-B", "-S", "test_solution.py"],
                    cwd=p,
                    capture_output=True,
                    timeout=15,
                    check=False,
                )
                self.assertEqual(r.returncode, expected, r.stderr)
                self.assertIn(b"Ran 16 tests", r.stderr)
                if expected:
                    self.assertIn(b"failures=1", r.stderr)

    def test_patch_cli_exit_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            for n, source in (("base", BASE), ("new", PATCH), ("in", "[5,29,75]")):
                (p / n).write_text(source, encoding="ascii")
            r = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "agentcrew.patchlab",
                    str(p / "base"),
                    str(p / "new"),
                    str(p / "in"),
                ],
                capture_output=True,
                timeout=15,
                cwd=Path(__file__).resolve().parents[1],
                check=False,
            )
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertEqual(json.loads(r.stdout)["differences"], 1)

    def test_study_crossover_on_frozen_drafts(self):
        d = crossover()
        self.assertEqual(d, read_example("crossover"))
        fib = next(r for r in d["rows"] if r["key"] == "fibonacci")
        self.assertEqual(fib["tester"]["failures"], [])
        self.assertEqual(fib["edges"]["failures"][0]["expr"], "fibonacci(True)")
