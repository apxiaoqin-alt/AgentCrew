"""Keep the editor, Patch lab and exported Python on the same side of a boundary."""

from unittest import TestCase

from agentcrew.core import AgentCrew
from agentcrew.patchlab import compare_pair
from agentcrew.runner import RunnerError
from agentcrew.subset import Machine, Unsupported, check_tree

REFERENCE = """def next_positions(stops):
    last = 'START'
    after = {}
    for i, stop in enumerate(stops):
        after[last] = i
        last = stop
    return after
"""
COMPACT = """def next_positions(stops):
    last = 'START'
    after = {}
    %s
    return after
"""


class BindingScope(TestCase):
    def test_comprehension_target_cannot_read_an_unbound_local_as_an_outer_value(self):
        item = "last for after[last], last in enumerate(stops)"
        for expression in (
            "[" + item + "]",
            "{" + item + "}",
            "list(" + item + ")",
            "[last for [after[last], last] in enumerate(stops)]",
            "[last for ((after[last], last), group) in stops]",
        ):
            code = COMPACT % expression
            with self.subTest(expression=expression):
                with self.assertRaisesRegex(Unsupported, "Line 4.*regular for loop"):
                    check_tree(code, "next_positions")
                with self.assertRaisesRegex(RunnerError, "Line 4.*regular for loop"):
                    compare_pair(dict(reference=REFERENCE, candidate=code, examples=[["A", "B"]]))

    def test_catalog_stops_before_recording_a_misleading_pass(self):
        code = """def is_palindrome(s):
    previous = ''
    positions = {}
    letters = [previous.lower() for positions[previous], previous in enumerate(s) if previous.isalnum()]
    return letters == letters[::-1]
"""
        result = AgentCrew(mode="demo").run("is_palindrome", draft=code)
        self.assertEqual(result.status, "error")
        self.assertIn("Line 4", result.error)
        self.assertFalse(result.versions)
        self.assertFalse(result.validation)
        self.assertFalse(result.tests_passed)

    def test_regular_loop_can_still_write_items_and_update_a_previous_key(self):
        code = COMPACT % "for after[last], last in enumerate(stops):\n        pass"
        out = compare_pair(dict(reference=REFERENCE, candidate=code, examples=[["A", "B"]]))
        self.assertEqual(out["differences"], 0)
        self.assertEqual(out["rows"][0]["candidate"]["value"], {"START": 0, "A": 1})

    def test_names_unpacking_and_local_shadowing_are_valid_in_all_three_forms(self):
        expressions = [
            "[last for i,last in enumerate(last)]",
            "sorted({last for [i,last] in enumerate(last)})",
            "list(last for i,last in enumerate(last))",
            "[last for (i,(last,z)) in enumerate([[s,0] for s in last])]",
        ]
        for expr in expressions:
            source = f"def labels(last):\n    out = {expr}\n    return [out, last]\n"
            fn = check_tree(source, "labels")
            self.assertEqual(Machine(fn).run("AB"), [["A", "B"], "AB"])

    def test_encoding_of_a_downloaded_file_cannot_conflict_with_the_editor(self):
        body = "def join_name(name): return 'café ' + name\n"
        for prefix in ["# coding: ascii\n", "#!python\r\n# -*- coding: latin-1 -*-\r\n"]:
            with self.assertRaisesRegex(Unsupported, "UTF-8"):
                check_tree(prefix + body, "join_name")
        for prefix in ["", "# coding: utf-8\n", "# coding=utf8\n", "#!python\n# coding: UTF_8\n"]:
            fn = check_tree(prefix + body, "join_name")
            self.assertEqual(Machine(fn).run("test"), "café test")

    def test_normalized_keyword_is_rejected_before_export(self):
        for name in ("ｉｆ", "ｆｏｒ"):
            code = f"def {name}(items): return len(items)"
            with self.subTest(name=name), self.assertRaisesRegex(RunnerError, "keyword"):
                compare_pair(dict(reference=code, candidate=code, examples=[["aa"]]))

    def test_reserved_parameter_cannot_create_an_unimportable_function(self):
        with self.assertRaisesRegex(Unsupported, "reserved"):
            check_tree("def price(__debug__): return 3", "price")
