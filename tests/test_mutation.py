"""Mutations must be visible through every alias, including in the exported tests."""

import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase

from agentcrew.challenge import challenge
from agentcrew.core import AgentCrew
from agentcrew.export import render_patch_tests, render_tests
from agentcrew.patchlab import compare_pair
from agentcrew.replay import verify_record
from agentcrew.runner import RunnerError
from agentcrew.subset import Machine, Unsupported, check_tree

REFERENCE = """def counts(tags):
    original = set(tags)
    kept = original - {'old'}
    return [len(original), len(kept)]
"""

MUTATING = """def counts(tags):
    original = set(tags)
    kept = original
    kept -= {'old'}
    return [len(original), len(kept)]
"""

WORDS = """def word_count(text):
    words = text.lower().split()
    unique = set(words)
    regular = unique
    regular -= {'a', 'the'}
    counts = {}
    for word in regular:
        counts[word] = words.count(word)
    for article in ['a', 'the']:
        if article in unique:
            counts[article] = words.count(article)
    return counts
"""


class MutableTargets(TestCase):
    def check_export(self, fixture, tests, total, failures):
        """Only the three trusted fixtures above run as ordinary Python here."""
        self.assertIn(fixture, (REFERENCE, MUTATING, WORDS))
        module = "word_count" if fixture == WORDS else "solution"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / f"{module}.py").write_text(fixture, encoding="utf-8")
            (root / "test_local.py").write_text(tests, encoding="ascii")
            run = subprocess.run(
                [sys.executable, "-E", "-B", "-S", "test_local.py"],
                cwd=root,
                capture_output=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(run.returncode, int(failures > 0), run.stderr)
            self.assertIn(f"Ran {total} test".encode(), run.stderr)
            if failures:
                self.assertIn(f"FAILED (failures={failures})".encode(), run.stderr)

    def test_same_differences_in_patch_lab_and_the_portable_suite(self):
        result = compare_pair(
            dict(reference=REFERENCE, candidate=MUTATING, examples=[["old", "new"]])
        )
        self.assertEqual(result["rows"][0]["reference"]["value"], [2, 1])
        self.assertEqual(result["rows"][0]["candidate"]["value"], [1, 1])
        self.assertEqual((len(result["rows"]), result["differences"]), (8, 6))
        tests = render_patch_tests(result)
        self.check_export(REFERENCE, tests, 8, 0)
        self.check_export(MUTATING, tests, 8, 6)

    def test_catalog_replay_and_new_challenge_preserve_the_failure(self):
        result = AgentCrew(mode="demo").run("word_count", draft=WORDS)
        self.assertEqual(result.status, "failed")
        self.assertFalse(result.tests_passed)
        self.assertEqual(result.versions[-1]["suite"]["passed"], 3)
        self.assertEqual(result.validation["final"]["passed"], 3)
        self.assertTrue(verify_record(result.to_dict())["reproduced"])
        self.check_export(WORDS, render_tests("word_count", result.generated_tests), 7, 1)
        extra = challenge(dict(key="word_count", input="a b a", revisions=[WORDS]))
        self.assertEqual(extra["rows"], [dict(status="fail", actual="{'b': 1}")])
        self.check_export(WORDS, extra["test_source"], 1, 1)

    def test_aliased_subscripts_and_self_subtraction(self):
        for target in ("alias", "items[0]", "mapping['key']"):
            for other, want in [("set([2])", [1, 3]), ("alias", []), ("set()", [1, 2, 3])]:
                with self.subTest(target=target, other=other):
                    code = f"""def keep(x):
    original = set(x)
    alias = original
    items = [alias]
    mapping = {{'key': alias}}
    {target} -= {other}
    return [sorted(original), items[0] is alias, mapping['key'] is original]
"""
                    fn = Machine(check_tree(code, "keep"))
                    self.assertEqual(fn.run([1, 2, 2, 3]), [want, True, True])

    def test_subtraction_preserves_argument_type_errors(self):
        expr = "def keep(x):\n    s = set(x)\n    s -= x\n    return sorted(s)"
        with self.assertRaises(TypeError):
            Machine(check_tree(expr, "keep")).run([2, 4])

    def test_lists_preserve_their_identity_as_well(self):
        for op, want in [("+= [3]", [1, 2, 3]), ("*= 2", [1, 2, 1, 2]), ("+= x", [1, 2, 1, 2])]:
            with self.subTest(op=op):
                code = f"def keep(x):\n    a = [x]\n    a[0] {op}\n    return [x, x is a[0]]"
                self.assertEqual(Machine(check_tree(code, "keep")).run([1, 2]), [want, True])


PAIRED = """def same_items(items):
    middle = len(items) // 2
    return set(items[:middle]) == set(items[middle:])
"""

BY_POSITION = """def same_items(items):
    middle = len(items) // 2
    return list(set(items[:middle])) == list(set(items[middle:]))
"""

SORTED = """def same_items(items):
    middle = len(items) // 2
    return sorted(set(items[:middle])) == sorted(set(items[middle:]))
"""


class SetTraversal(TestCase):
    def test_patch_lab_does_not_sort_independent_sets_into_agreement(self):
        request = dict(reference=PAIRED, candidate=BY_POSITION, examples=[[1, 9, 9, 1]])
        with self.assertRaisesRegex(RunnerError, "iteration order.*sorted"):
            compare_pair(request)
        # Moving the ordering into the actual candidate is safe to export.
        request["candidate"] = SORTED
        pair = compare_pair(request)
        self.assertEqual((len(pair["rows"]), pair["differences"]), (6, 0))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "test_local.py").write_text(render_patch_tests(pair), encoding="ascii")
            for code in (PAIRED, SORTED):
                (root / "solution.py").write_text(code, encoding="utf-8")
                out = subprocess.run(
                    [sys.executable, "-E", "-B", "-S", "test_local.py"],
                    cwd=root,
                    timeout=12,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertIn(b"Ran 6 tests", out.stderr)

    def test_coinciding_native_order_cannot_hide_a_positional_comparison(self):
        fn = Machine(check_tree(BY_POSITION, "same_items"))
        for arg in ([2, 3, 3, 2], ["a", "b", "b", "a"], [1, 9, 9, 1]):
            with self.subTest(arg=arg), self.assertRaisesRegex(Unsupported, "iteration order"):
                fn.run(arg)
        for arg in ([], [1, 1], ["a", "a"]):
            self.assertTrue(fn.run(arg))

    def test_distant_sets_and_repeated_aliases_get_different_treatment(self):
        code = """def same_items(items):
    left = set(items)
    other = [set(items) for i in range(9)]
    first = list(left)
    for source in other:
        list(source)
    return first == list(other[-1])
"""
        with self.assertRaisesRegex(Unsupported, "iteration order"):
            Machine(check_tree(code, "same_items")).run([2, 3])
        safe = code.replace("[set(items) for i in range(9)]", "[left] * 9")
        self.assertTrue(Machine(check_tree(safe, "same_items")).run([1, 2, 3]))

    def test_order_sensitive_error_is_not_scored_as_a_match(self):
        code = """def pair(items):
    a = set(items)
    b = set(items[::-1])
    if list(a) != list(b):
        raise ValueError
    return True
"""
        with self.assertRaisesRegex(Unsupported, "iteration order"):
            Machine(check_tree(code, "pair")).run([2, 3])

    def test_native_order_checked_even_when_fixed_orders_agree(self):
        # Find a benign integer example on the running interpreter, without
        # depending on a particular CPython version's collision layout.
        for n in range(8, 100):
            ordered = list({1, 2, n})
            fixed = sorted(ordered, key=repr)
            samples = [fixed, fixed[::-1], fixed[1:] + fixed[:1]]
            if ordered not in samples and ordered == list(set(ordered)):
                break
        else:
            self.skipTest("No differing integer traversal on this build.")
        code = """def first(items):
    return list(set(items)) == items
"""
        with self.assertRaisesRegex(Unsupported, "iteration order"):
            Machine(check_tree(code, "first")).run(ordered)
