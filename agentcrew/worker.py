"""One-shot unittest runner. Parent starts us with -I -S -B and a clean env."""

import ast
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

# Standalone entry point, with no current directory or third-party imports.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agentcrew import drafts, solutions
from agentcrew.probes import equal
from agentcrew.subset import Machine, Unsupported, check_tree, stable_repr
from agentcrew.tasks import SPECS


def limits():
    if os.name == "posix":
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
        if sys.platform.startswith("linux"):
            resource.setrlimit(resource.RLIMIT_AS, (192 * 1024**2, 192 * 1024**2))


def implementation(spec, text, native):
    # The native path only dispatches to functions already present in the package.
    if native:
        for module, known in ((drafts, spec.draft_code), (solutions, spec.final_code)):
            if text == known:
                return getattr(module, spec.function_name), "CPython fixture"
        raise Unsupported("Unrecognized native fixture.")
    tree = check_tree(text, spec.function_name)
    uses_math = any(isinstance(n, ast.Import) for n in ast.walk(ast.parse(text)))

    def compute(value):
        machine = Machine(tree)
        machine.math = uses_math
        return machine.run(value)

    return compute, "Bounded AST"


PREVIEW_LIMIT = 320


def _short(value):
    text = stable_repr(value)
    return text if len(text) <= 41 else text[:37] + " …"


def _difference(expected, actual):
    """Identify a mismatch even when it is past the displayed prefix."""
    if type(expected) is not type(actual):
        return f"Observed type {type(actual).__name__}."
    if type(actual) in (list, tuple, str):
        for index in range(max(len(expected), len(actual))):
            if (
                index >= len(actual)
                or index >= len(expected)
                or not equal(expected[index], actual[index])
            ):
                old = _short(expected[index]) if index < len(expected) else "<missing>"
                new = _short(actual[index]) if index < len(actual) else "<missing>"
                return (
                    f"First difference at index {index} (zero-based). Expected {old}, got {new}. "
                    f"Lengths {len(expected)} expected, {len(actual)} observed."
                )
    if type(actual) is dict:
        for key in sorted(expected.keys() | actual.keys(), key=stable_repr):
            if key not in expected or key not in actual or not equal(expected[key], actual[key]):
                old = _short(expected[key]) if key in expected else "<missing>"
                new = _short(actual[key]) if key in actual else "<missing>"
                return f"Different key {_short(key)}. Expected {old}, got {new}."
    return "Values differ."


def _observation(expected, value, ok):
    if ok:
        # Keep the on-disk representation of historical pass records identical.
        # The workbench labels partial views using the complete expected value.
        return repr(expected)[:PREVIEW_LIMIT]
    text = stable_repr(value)
    if max(len(text), len(repr(expected))) <= PREVIEW_LIMIT:
        return text
    note = _difference(expected, value)
    if len(note) + 1 + len(text) <= PREVIEW_LIMIT:
        return note + "\n" + text
    lead = note + "\nTruncated preview  "
    return lead + text[: PREVIEW_LIMIT - len(lead) - 1] + "…"


def execute(data):
    spec = SPECS[data["key"]]
    fn, engine = implementation(spec, data["code"], data["native"])
    suite = unittest.TestSuite()
    rows = []
    blocked = []

    def make_test(record, item):
        def test(self):
            try:
                actual = fn(item["arg"])
                if item["index"] is not None:
                    actual = actual[item["index"]]
            except Unsupported as exc:
                blocked.append(str(exc))
                record.update(status="blocked", actual=str(exc))
                self.fail("Outside execution subset")
            except Exception as exc:
                record["actual"] = "raises " + type(exc).__name__
                record["status"] = "pass" if item["raises"] == type(exc).__name__ else "fail"
            else:
                prediction = None if item["raises"] else ast.literal_eval(item["expected_repr"])
                ok = not item["raises"] and equal(actual, prediction)
                record["actual"] = _observation(prediction, actual, ok)
                record["status"] = "pass" if ok else "fail"
            self.assertEqual(record["status"], "pass")

        return test

    for item in data["tests"]:
        rec = {"name": item["name"], "status": "not-run", "actual": ""}
        rows.append(rec)
        case = type("Probe", (unittest.TestCase,), {item["name"]: make_test(rec, item)})
        suite.addTest(case(item["name"]))
    result = unittest.TestResult()
    suite.run(result)
    if result.errors or result.skipped or result.unexpectedSuccesses:
        raise RuntimeError("The test harness could not complete every check.")
    if blocked:
        raise Unsupported(blocked[0])
    return dict(
        engine=engine,
        count=result.testsRun,
        rows=rows,
        failures=[test._testMethodName for test, _ in result.failures],
    )


def main():
    try:
        limits()
        data = json.loads(sys.stdin.buffer.read(262145))
        with redirect_stdout(io.StringIO()):
            if data.get("action") == "compare":
                from agentcrew.patchlab import evaluate_pair

                report = evaluate_pair(data)
            else:
                report = execute(data)
    except Unsupported as exc:
        report = {"error": str(exc)[:240], "unsupported": True}
    except Exception as exc:
        report = {"error": f"Runner stopped ({type(exc).__name__})."}
    sys.stdout.write(json.dumps(report, ensure_ascii=True, allow_nan=False))


if __name__ == "__main__":
    main()
