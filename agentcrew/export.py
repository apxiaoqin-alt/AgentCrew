"""Generate portable regression tests for a trusted, locally reviewed implementation."""

from __future__ import annotations

import ast

from .probes import decode_probe, expected
from .tasks import SPECS


def render_tests(key, cases):
    """Only a catalog key, fixed method names and literal data can enter the module."""
    if (
        type(key) is not str
        or key not in SPECS
        or type(cases) is not list
        or not 1 <= len(cases) <= 32
    ):
        raise ValueError("Missing contract or checks.")
    spec = SPECS[key]
    lines = _header(key, key)
    return _contract_cases(lines, spec, cases)


def _header(module, key):
    return [
        '"""AgentCrew regression tests. Run beside your reviewed implementation.',
        "This file imports the local module using ordinary Python privileges.",
        "Only run with code you trust. Check the expectations before adopting them.",
        '"""',
        "import unittest",
        "",
        f"from {module} import {key} as subject",
        "",
        "",
        "class Regressions(unittest.TestCase):",
        "    def match(self, actual, expected):",
        "        self.assertIs(type(actual), type(expected))",
        "        self.assertEqual(actual, expected)",
        "        if type(expected) is list:",
        "            for a, b in zip(actual, expected):",
        "                self.match(a, b)",
        "        if type(expected) is dict:",
        "            for k, v in expected.items():",
        "                self.match(actual[k], v)",
    ]


def render_patch_tests(result):
    """Accept only the typed result returned by compare_pair, never browser code."""
    lines = _header("solution", result["key"])
    for i, row in enumerate(result["rows"], 1):
        arg = row["arg"]
        ref = row["reference"]
        lines.extend(["", f"    def test_check_{i:02d}(self):", f"        {row['rule']!a}"])
        if "raises" in ref:
            if ref["raises"] not in (
                "TypeError",
                "ValueError",
                "IndexError",
                "KeyError",
                "ZeroDivisionError",
            ):
                raise ValueError("Unknown exception class.")
            lines.extend(
                [
                    f"        with self.assertRaises({ref['raises']}):",
                    f"            subject({arg!a})",
                ]
            )
        else:
            lines.append(f"        self.match(subject({arg!a}), {ref['value']!a})")
    return "\n".join(lines + ["", "", 'if __name__ == "__main__":', "    unittest.main()", ""])


def render_challenge_test(spec, probe, source):
    """Export exactly one typed follow-up. Keep the recorded suites unchanged."""
    from .evidence import digest

    key = spec.function_name
    lines = _header(key, key)
    lines.insert(1, f"Checked revision SHA-256 {digest(source)}")
    return _contract_cases(
        lines, spec, [dict(origin="user", expr=probe.expr)], include_external=False
    )


def _contract_cases(lines, spec, cases, *, include_external=True):
    external = spec.validation if include_external else ()
    for group, items in (("generated", cases), ("external", external)):
        for i, item in enumerate(items, 1):
            if group == "generated":
                if (
                    type(item) is not dict
                    or type(item.get("origin")) is not str
                    or len(item["origin"]) > 64
                ):
                    raise ValueError("Invalid test data.")
                source, expr = item["origin"], item["expr"]
            else:
                source, expr = "external", item.expr
            value, idx = decode_probe(spec, expr)
            answer, raises = expected(spec, value, idx)
            invocation = f"subject({ascii(value)})" + ("" if idx is None else f"[{idx}]")
            lines.extend(["", f"    def test_{group}_{i:02d}(self):", f"        {ascii(source)}"])
            if raises:
                if raises not in ("TypeError", "ValueError"):
                    raise ValueError("Unsupported exception.")
                lines += [f"        with self.assertRaises({raises}):", f"            {invocation}"]
            else:
                lines.append(f"        self.match({invocation}, {ascii(ast.literal_eval(answer))})")
    return "\n".join(lines + ["", "", 'if __name__ == "__main__":', "    unittest.main()", ""])
