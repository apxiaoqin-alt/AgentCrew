"""Portable outcomes for local patches and model records."""

from __future__ import annotations

import json
from unittest import TestCase

from agentcrew import rebuild
from agentcrew.challenge import challenge
from agentcrew.patchlab import compare_pair
from agentcrew.runner import RunnerError
from agentcrew.subset import Machine, Unsupported, check_tree, stable_repr
from agentcrew.tasks import SPECS
from agentcrew.worker import _observation
from tests.test_rebuild import Local, ticket


def evaluate(line, arg):
    return Machine(check_tree("def f(x):\n    " + line, "f")).run(arg)


class ReplaySemantics(TestCase):
    def test_assignment_reads_one_level_before_mutating_targets(self):
        self.assertEqual(evaluate("x[1], x[0] = x\n    return x", [1, 2]), [2, 1])
        self.assertEqual(evaluate("(p,(x[1],x[0])) = (0, x)\n    return x", [1, 2]), [2, 1])
        with self.assertRaises(ValueError):
            evaluate("a,b=x\n    return a", [1])
        with self.assertRaises(TypeError):
            evaluate("a,b=x\n    return a", 1)

    def test_assignment_that_used_to_look_like_a_copy(self):
        ref = "def copy_first(xs):\n    if len(xs)==2:\n        xs[1]=xs[0]\n    return xs"
        report = compare_pair(
            dict(
                reference=ref,
                candidate=ref.replace("xs[1]=xs[0]", "xs[1],xs[0]=xs"),
                examples=[[1, 2]],
            )
        )
        self.assertEqual(report["differences"], 2)
        self.assertEqual(report["rows"][0]["candidate"], {"value": [2, 1]})

    def test_set_inserts_each_item_before_producing_the_next_one(self):
        code = "def token_count(lines):\n    return len(set([line.split()[0].split('-') for line in lines]))"
        patch = "def token_count(lines):\n    return len({line.split()[0].split('-') for line in lines})"
        report = compare_pair(dict(reference=code, candidate=patch, examples=[["north-east", ""]]))
        first = report["rows"][0]
        self.assertEqual(first["reference"], {"raises": "IndexError"})
        self.assertEqual(first["candidate"], {"raises": "TypeError"})
        self.assertFalse(first["match"])

    def test_nested_display_preserves_list_order_and_types(self):
        self.assertEqual(
            stable_repr([{"b": {"y": 1.0, "x": True}, "a": [3, 2, 1]}]),
            "[{'a': [3, 2, 1], 'b': {'x': True, 'y': 1.0}}]",
        )
        self.assertEqual(stable_repr(({},)), "({},)")

    def test_replay_set_to_mapping_across_processes(self):
        ref = "def tally(words):\n    d={}\n    for w in words:\n        d[w]=d.get(w,0)+1\n    return [d]"
        impl = "def tally(words):\n    d={}\n    for w in set(words):\n        d[w]=words.count(w)\n    return [d]"
        request = dict(
            name="tally",
            kind="strings",
            brief="Return the counts wrapped in a list.",
            reference=ref,
            examples=[list("hgfedcba")],
        )
        client = Local()
        client.draft = impl
        for proposal, items in zip(
            client.cases["cases"], [list("efacd"), [], ["x", "x"]], strict=True
        ):
            proposal["input"] = items
        data = rebuild.generate(request, client)
        self.assertEqual(data["status"], "passed")
        self.assertEqual(
            data["private"][0]["reference_display"], data["private"][0]["candidate_display"]
        )
        self.assertEqual(data, rebuild.verify(json.loads(json.dumps(data))))
        self.assertEqual(data, rebuild.verify(data))

    def test_order_dependent_results_stop_with_actionable_feedback(self):
        for line in [
            "return list(set(x))",
            "return str(set(x))",
            "return str([set(x)])",
            "return str(dict.fromkeys(set(x),1))",
            "return [k for k in set(x)]",
            "return list(set(x))[1]",
            "return ''.join(set(x))",
            "return list(enumerate(set(x)))",
            "return tuple(w for w in set(x))",
            "return [v for v in {k for k in x}]",
            "items=[]\n    items.extend(set(x))\n    return items",
            "items=[]\n    items += set(x)\n    return items",
            "for k in set(x):\n        return k",
            "for k in set(x):\n        if k=='a':\n            raise ValueError\n        return 0",
        ]:
            with self.subTest(line=line), self.assertRaisesRegex(Unsupported, "[Ss]ort"):
                evaluate(line, list("abc"))
        with self.assertRaisesRegex(RunnerError, "sorted"):
            compare_pair(
                dict(
                    reference="def words(v): return sorted(set(v))",
                    candidate="def words(v): return list(set(v))",
                    examples=[list("zdb")],
                )
            )

    def test_set_and_safe_consumers_remain_supported(self):
        self.assertEqual(evaluate("return sorted(set(x))", [8, 4, 4, 2]), [2, 4, 8])
        self.assertEqual(evaluate("return sum(set(x))", [2, 5, 5, 8]), 15)
        self.assertEqual(evaluate("return list(set(x))", ["same", "same"]), ["same"])
        self.assertEqual(evaluate("return x in {3,7,9}", 7), True)
        self.assertEqual(evaluate("return sorted(k for k in set(x))", list("bbaa")), ["a", "b"])
        self.assertEqual(evaluate("return list(dict.fromkeys(x))", list("bbaa")), ["b", "a"])
        self.assertEqual(evaluate("return sorted(set(x)) if x else []", []), [])
        with self.assertRaises(ValueError):
            evaluate("for k in set(x):\n        raise ValueError", list("abcdef"))

    def test_a_missing_fizzbuzz_tail_is_diagnosed_after_the_common_prefix(self):
        source = SPECS["fizzbuzz"].final_code
        shorter = source.replace("return out", "return out[:-1]")
        result = challenge(dict(key="fizzbuzz", input=100, revisions=[source, shorter]))
        passed, failed = result["rows"]
        self.assertEqual(passed["status"], "pass")
        self.assertEqual(failed["status"], "fail")
        self.assertEqual(passed["actual"], result["expected"][:320])
        self.assertLessEqual(len(failed["actual"]), 320)
        self.assertIn("index 99", failed["actual"])
        self.assertIn("Expected 'Buzz', got <missing>", failed["actual"])
        self.assertIn("Truncated preview", failed["actual"])

    def test_long_observations_report_a_key_or_index_first(self):
        tests = [
            ({"a": "a" * 350, "z": 1}, {"a": "a" * 350, "z": 2}, "Different key 'z'"),
            ("x" * 321 + "a", "x" * 321 + "b", "index 321"),
            (["head"] * 99, ["head"] * 99 + ["tail"], "Expected <missing>, got 'tail'"),
            (None, ["head"] * 99, "Observed type list"),
        ]
        for want, got, part in tests:
            with self.subTest(part=part):
                value = _observation(want, got, False)
                self.assertIn(part, value)
                self.assertLessEqual(len(value), 320)

    def test_small_dict_literal_evaluates_the_later_key_before_hashing(self):
        reference = (
            "def rank_pair(names):\n    if not names: return {}\n"
            "    if ' ' in names[0]: raise TypeError\n"
            "    return {names[0]: 0, names[1]: 1}"
        )
        proposed = (
            "def rank_pair(names):\n    if not names: return {}\n"
            "    first = names[0].split() if ' ' in names[0] else names[0]\n"
            "    return {first: 0, names[1]: 1}"
        )
        report = compare_pair(
            dict(
                reference=reference,
                candidate=proposed,
                examples=[["Ada Lovelace"], ["Grace", "Lin"]],
            )
        )
        row = report["rows"][0]
        self.assertEqual(row["reference"], {"raises": "TypeError"})
        self.assertEqual(row["candidate"], {"raises": "IndexError"})
        self.assertFalse(row["match"])

    def test_literal_evaluation_thresholds_and_side_effects(self):
        for size, expected in [(2, IndexError), (15, IndexError), (16, TypeError)]:
            keys = ["x:0"] + ["0:1"] * (size - 2) + ["x[0]:2"]
            with self.subTest(size=size), self.assertRaises(expected):
                evaluate("return {" + ",".join(keys) + "}", [])
        for size, expected in [(2, IndexError), (30, IndexError), (31, TypeError)]:
            values = ["x"] + ["1"] * (size - 2) + ["x[0]"]
            with self.subTest(size=size), self.assertRaises(expected):
                evaluate("return {" + ",".join(values) + "}", [])
        self.assertEqual(
            evaluate("return {x.pop():x.pop(),x.pop():x.pop()}", [1, 2, 3, 4]), {4: 3, 2: 1}
        )

    def test_constructor_does_not_guess_key_value_order(self):
        reference = "def pair_map(lines): return dict([line.split() for line in lines])"
        candidate = "def pair_map(lines): return dict([set(line.split()) for line in lines])"
        with self.assertRaisesRegex(RunnerError, "key/value order"):
            compare_pair(dict(reference=reference, candidate=candidate, examples=[["red blue"]]))
        with self.assertRaisesRegex(Unsupported, "key/value order"):
            evaluate("return dict([{'red', 'blue'}])", [])
        with self.assertRaises(ValueError):
            # dict stops at the malformed first pair and never consumes the set.
            evaluate("return dict([[], {'red','blue'}])", [])
        self.assertEqual(evaluate("return dict(x)", [["foo", "bar"]]), {"foo": "bar"})
        self.assertEqual(evaluate("return dict({'s': x})", 11), {"s": 11})
        self.assertEqual(evaluate("return dict()", []), {})
        self.assertEqual(evaluate("return dict(enumerate(x))", ["a", "b"]), {0: "a", 1: "b"})

    def test_identity_avoids_interpreter_specific_interning(self):
        with self.assertRaisesRegex(Unsupported, "identity"):
            evaluate("return x is 'something'", "something")
        self.assertTrue(evaluate("return x is None", None))
        self.assertTrue(evaluate("return type(x) is int", 12))
        self.assertTrue(evaluate("return x is not False", 1))
        self.assertTrue(evaluate("v=x\n    return v is x", [1]))

    def test_significant_whitespace_in_contract_survives_every_stage(self):
        data = ticket()
        data["brief"] = 'Replace each "  " with " ".\nPreserve\tthis spacing.'
        client = Local()
        result = rebuild.generate(data, client)
        for _, user, _ in client.history:
            self.assertIn(data["brief"], user)
        self.assertIn(data["brief"], json.loads(rebuild.handoff(result))["contract"])
        self.assertEqual(rebuild.verify(result), result)
