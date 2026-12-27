"""Release review regressions. These surfaced beyond the original green suite."""

import json
from unittest import TestCase

from agentcrew import AgentCrew
from agentcrew.backend import case_schema
from agentcrew.probes import validate_schema
from agentcrew.replay import verify_record
from agentcrew.subset import Machine, Unsupported, check_tree
from agentcrew.tasks import SPECS


class ReviewRegressions(TestCase):
    def test_consumers_need_the_iterator_in_its_only_argument(self):
        for expr in (
            "min(x, reversed(x))",
            "sum([], reversed(x))",
            "max((v for v in x), x)",
            "sum([], {}.values())",
        ):
            with self.subTest(expr=expr), self.assertRaises(Unsupported):
                check_tree("def f(x):\n    return " + expr, "f")

    def test_function_names_cannot_shadow_builtins(self):
        for name in ("sum", "max", "type", "ValueError", "math"):
            with self.subTest(name=name), self.assertRaises(Unsupported):
                check_tree(f"def {name}(x):\n    return {name}(x)", name)

    def test_returning_an_iterator_or_view_cannot_pass_a_list_contract(self):
        for expr in ("reversed(x)", "enumerate(x)", "{}.keys()", "{}.values()", "{}.items()"):
            with self.subTest(expr=expr), self.assertRaises(Unsupported):
                check_tree("def f(x):\n    return " + expr, "f")
        record = AgentCrew(mode="demo").run(
            "clean_checkins",
            draft=(
                "def clean_checkins(rows):\n    names={}\n    for item in rows:\n"
                "        names[item.casefold()]=item\n    return names.values()"
            ),
        )
        self.assertEqual(record.status, "error")
        self.assertIn("iterators", record.error)

    def test_explicit_iterable_consumption_and_start_index(self):
        def compute(code, arg):
            return Machine(check_tree("def f(x):\n    " + code, "f")).run(arg)

        self.assertEqual(compute("return list(reversed(x))", [1, 2]), [2, 1])
        self.assertEqual(compute("return list(x.values())", {"ab": 1}), [1])
        self.assertEqual(compute("return [i for i, w in enumerate(x, 1)]", ["x", "y"]), [1, 2])

    def test_word_count_replay_is_stable_across_processes_and_legacy_order(self):
        draft = (
            "def word_count(text):\n    words=text.lower().split()\n    counts={}\n"
            "    for w in set(words):\n        counts[w]=words.count(w)\n    return counts"
        )
        r = AgentCrew(mode="demo").run("word_count", draft=draft)
        self.assertEqual(r.status, "passed")
        saved = r.to_dict()
        row = saved["versions"][0]["suite"]["rows"][0]
        self.assertEqual(row["actual"], "{'a': 2, 'b': 1}")
        row["actual"] = "{'b': 1, 'a': 2}"
        self.assertTrue(verify_record(saved)["reproduced"])
        row["actual"] = "{'b': True, 'a': 2}"
        with self.assertRaises(ValueError):
            verify_record(saved)

    def test_title_matches_python_including_case_expansion(self):
        code = "def display(x):\n    return [item.title() for item in reversed(x)]"
        values = ["AI tools", "words WITH CAPS", "ǳone", "ß", "don't"]
        self.assertEqual(
            Machine(check_tree(code, "display")).run(values), [s.title() for s in values[::-1]]
        )

    def test_generators_short_circuit_and_preserve_outer_scope(self):
        def answer(line):
            return Machine(check_tree("def f(x):\n    " + line, "f")).run([1, 0])

        self.assertTrue(answer("return any(1 / i for i in x)"))
        self.assertFalse(answer("return all(1 / i < 0 for i in x)"))
        self.assertEqual(answer("i=9\n    return [any(i==1 for i in x),i]"), [True, 9])
        self.assertEqual(answer("return sum(i for i in x if i > 0)"), 1)
        with self.assertRaises(ZeroDivisionError):
            answer("return all(1 / i for i in x)")
        with self.assertRaises(Unsupported):
            check_tree("def f(x):\n    return (i for i in x)", "f")

    def test_schema_duplicates_and_shape(self):
        schema = case_schema(SPECS["fibonacci"], True)
        valid = [dict(id=f"risk_{i}", input=i, finding="argument") for i in range(3)]
        validate_schema(json.dumps({"cases": valid}), schema)
        for record in (
            valid,
            {"cases": valid[:1]},
            {"cases": [{"input": 1}, *valid[1:]]},
            {"cases": [dict(valid[0], extra=1), *valid[1:]]},
            {"cases": [dict(valid[0], input=120), *valid[1:]]},
        ):
            with self.assertRaises(ValueError):
                validate_schema(json.dumps(record), schema)
