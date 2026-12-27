"""Local differential testing for pairs outside the built-in contracts.

Compare return values and exception classes against a reference chosen by the user.
No models, program imports, remote calls or automatic replacement.
"""

from __future__ import annotations

import argparse
import ast
import copy
import json
import re
import sys
from itertools import chain, product, zip_longest
from pathlib import Path

from .evidence import diff, digest
from .probes import equal
from .runner import RunnerError, run_worker
from .subset import Machine, Unsupported, check_tree, stable_repr

LIMIT = 16
THRESHOLD_LIMIT = 12
_RELATIONS = {
    ast.Lt: ("<", ">"),
    ast.LtE: ("<=", ">="),
    ast.Gt: (">", "<"),
    ast.GtE: (">=", "<="),
    ast.Eq: ("==", "=="),
    ast.NotEq: ("!=", "!="),
}


def _acceptable(value):
    if type(value) is int:
        return abs(value) <= 10000
    if type(value) is str:
        value.encode("utf-8")
        return len(value) <= 96
    if type(value) is list:
        return len(value) <= 12 and all(type(x) in (str, int) and _acceptable(x) for x in value)
    return False


def _variants(value):
    if type(value) is int:
        yield "one higher", value + 1
        yield "one lower", value - 1
        yield "zero", 0
        yield "opposite sign", -value
        yield "first positive", 1
        yield "first negative", -1
    elif type(value) is str:
        yield "swap case", value.swapcase()
        yield "pad", " " + value + " "
        yield "empty", ""
        yield "trim", value.strip()
        yield "repeat", value + value
        yield "remove last", value[:-1]
        yield "whitespace", "\t"
    else:
        yield "empty", []
        yield "reverse order", value[::-1]
        if value:
            yield "repeat first", value + [value[0]]
            yield "first only", value[:1]
            yield "drop first", value[1:]
            if type(value[0]) is str:
                yield "repeat with case swap", value + [value[0].swapcase()]
                yield "extra blank", value + [" "]
            else:
                yield "add zero", value + [0]


def probes(seeds):
    if (
        type(seeds) is not list
        or not 1 <= len(seeds) <= 8
        or not all(_acceptable(value) for value in seeds)
    ):
        raise ValueError("Use 1–8 integers, short strings or flat lists of those values.")
    if len({repr(x) for x in seeds}) != len(seeds):
        raise ValueError("Give each example once.")
    rows = [dict(arg=x, origin="example", seed=i, rule="provided") for i, x in enumerate(seeds)]
    seen = {repr(x) for x in seeds}
    variants = [list(_variants(x)) for x in seeds]
    for rank in range(max(map(len, variants))):
        for i, suggestions in enumerate(variants):
            if rank >= len(suggestions):
                continue
            rule, x = suggestions[rank]
            if not _acceptable(x) or repr(x) in seen:
                continue
            seen.add(repr(x))
            rows.append(dict(arg=x, origin="local", seed=i, rule=rule))
            if len(rows) >= len(seeds) + LIMIT:
                return rows
    return rows


def _parse(code):
    try:
        module = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise Unsupported("Invalid Python syntax. Use a single, one-argument function.") from exc
    funcs = [n for n in module.body if isinstance(n, ast.FunctionDef)]
    if len(funcs) != 1 or not re.fullmatch("[a-zA-Z][a-zA-Z_0-9]{0,62}", funcs[0].name):
        raise Unsupported("Use one function with a simple ASCII name.")
    return check_tree(code, funcs[0].name), any(isinstance(n, ast.Import) for n in module.body)


def _integer(node):
    """Read a signed literal from a validated tree. Never evaluate an expression."""
    sign = 1
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        sign = -1 if isinstance(node.op, ast.USub) else 1
        node = node.operand
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return sign * node.value
    return None


def _sites(fn, version):
    """Collect direct comparisons, excluding shadowed names and later reassignments."""
    name = fn.args.args[0].arg

    def assigns(node):
        return isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Store)

    def position(node):
        return node.lineno, node.col_offset

    def walk(node):
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)) and any(
            assigns(target) for gen in node.generators for target in ast.walk(gen.target)
        ):
            return  # This comprehension introduces its own binding for the name.
        yield node
        for child in ast.iter_child_nodes(node):
            yield from walk(child)

    nodes = list(walk(fn))
    # Conservatively stop at the first write, including a loop target. No data-flow guesses.
    stop = min((position(node) for node in nodes if assigns(node)), default=(fn.end_lineno + 1, 0))
    comparisons = (n for n in nodes if isinstance(n, ast.Compare) and position(n) < stop)
    for node in sorted(comparisons, key=position):
        left = node.left
        for op, right in zip(node.ops, node.comparators, strict=True):
            relation = _RELATIONS.get(type(op))
            if relation:
                for arg, literal, symbol in (
                    (left, right, relation[0]),
                    (right, left, relation[1]),
                ):
                    if isinstance(arg, ast.Name) and arg.id == name:
                        value = _integer(literal)
                        if value is not None:
                            yield dict(value=value, version=version, line=literal.lineno, op=symbol)
            left = right


def _boundary_plan(items, sites):
    """Keep every original probe. Add distinct centers before either side of each cutoff."""
    sources = {}
    for pair in zip_longest(*sites):
        for site in pair:
            if site is None:
                continue
            source = dict(version=site["version"], line=site["line"], op=site["op"])
            locations = sources.setdefault(site["value"], [])
            if source not in locations:
                locations.append(source)

    def unchanged(value):
        # A moved line or renamed parameter alone should not consume priority.
        old = sorted(s["op"] for s in sources[value] if s["version"] == "reference")
        new = sorted(s["op"] for s in sources[value] if s["version"] == "candidate")
        return old == new

    order = sorted(sources, key=unchanged)
    origins = {p["arg"]: p["origin"] for p in items if type(p["arg"]) is int}
    integer_examples = "example" in origins.values()
    added = []
    skipped = set()
    offsets = {0: "at", -1: "below", 1: "above"}
    for value, delta in chain(product(order, (0,)), product(order, (-1, 1))):
        arg = value + delta
        if arg in origins or not _acceptable(arg):
            continue
        if len(added) == THRESHOLD_LIMIT:
            skipped.add(arg)
            continue
        origins[arg] = "ast"
        # Keep the portable test description short. The full report lists every site.
        first_lines = {}
        for location in sources[value]:
            first_lines.setdefault(location["version"], location["line"])
        rule = f"AST · {offsets[delta]} {value}"
        for version, line in first_lines.items():
            rule += f" · {version.capitalize()} L{line}"
        added.append(
            dict(arg=arg, origin="ast", seed=None, rule=rule, threshold=value, offset=delta)
        )

    def point(arg):
        if not _acceptable(arg):
            return dict(origin="out_of_range")
        return dict(arg=arg, origin=origins.get(arg, "budget"))

    cutoffs = [
        dict(
            # Large source literals can exceed the browser's exact integer range.
            value=value if abs(value) <= 10001 else str(value),
            sources=sources[value],
            points=[point(value + delta) for delta in (-1, 0, 1)],
        )
        for value in order
    ]
    return items + added, dict(
        integer_examples=integer_examples,
        limit=THRESHOLD_LIMIT,
        added=len(added),
        skipped=sorted(skipped),
        cutoffs=cutoffs,
    )


def _outcome(program, value):
    fn, has_math = program
    machine = Machine(fn)
    machine.math = has_math
    try:
        output = machine.run(copy.deepcopy(value))
    except (TypeError, ValueError, IndexError, KeyError, ZeroDivisionError) as exc:
        return {"raises": type(exc).__name__}
    if not _literal(output) or len(ascii(output)) > 900:
        raise Unsupported("Return a small literal, list or string-keyed dictionary.")
    return {"value": output}


def _literal(v):
    if type(v) in (str, int, bool, float, type(None)):
        return type(v) is not int or abs(v) < 2**53
    if type(v) is dict:
        return all(type(k) is str and _literal(x) for k, x in v.items())
    return type(v) is list and all(_literal(x) for x in v)


def evaluate_pair(data):
    """Worker entry point. No dispatch to the package's native fixture functions."""
    old, new = (_parse(data[k]) for k in ("reference", "candidate"))
    name = old[0].name
    if name != new[0].name:
        raise Unsupported("Reference and candidate must have the same function name.")

    def display(item):
        return "raises " + item["raises"] if "raises" in item else stable_repr(item["value"])

    items = data["probes"]
    report = dict(key=name)
    if data.get("discover"):
        # Parse and inspect only inside this isolated worker, after both trees pass check_tree.
        sites = [[], []]
        if any(p["origin"] == "example" and type(p["arg"]) is int for p in items):
            sites = [list(_sites(old[0], "reference")), list(_sites(new[0], "candidate"))]
        report["sites"] = sites
        items, _ = _boundary_plan(items, sites)
    rows = []
    for probe in items:
        arg = probe["arg"]
        first = _outcome(old, arg)
        second = _outcome(new, arg)

        rows.append(
            dict(
                **probe,
                reference=first,
                candidate=second,
                reference_display=display(first),
                candidate_display=display(second),
                match=equal(first, second),
            )
        )
    return dict(report, rows=rows)


def compare_pair(data, *, discover=True):
    if type(data) is not dict or set(data) != {"reference", "candidate", "examples"}:
        raise ValueError("Provide a reference, a candidate and examples.")
    for k in ("reference", "candidate"):
        code = data[k]
        if type(code) is not str or not 0 < len(code) <= 8000:
            raise ValueError("Each revision needs 1–8,000 characters.")
        code.encode("utf-8")
    items = probes(data["examples"])
    return compare_inputs(
        data["reference"], data["candidate"], items, len(data["examples"]), discover=discover
    )


def compare_inputs(reference, candidate, items, examples, *, discover=False):
    """Keep fixed manifests intact unless Patch lab explicitly opts into discovery."""
    request = dict(action="compare", reference=reference, candidate=candidate, probes=items)
    if discover:
        request["discover"] = True
    result = run_worker(request)
    rows = result["rows"]
    baseline = len(items)
    if discover:
        items, thresholds = _boundary_plan(items, result.pop("sites"))
    if len(rows) != len(items) or not re.fullmatch("[a-zA-Z][a-zA-Z_0-9]{0,62}", result["key"]):
        raise RunnerError("Incomplete comparison.")
    for row, probe in zip(rows, items, strict=True):
        if any(not equal(row[k], v) for k, v in probe.items()) or row["match"] is not equal(
            row["reference"], row["candidate"]
        ):
            raise RunnerError("Mismatched comparison result.")
    result.update(
        differences=sum(not row["match"] for row in rows),
        examples=examples,
        generated=len(rows) - examples,
        exceptions=sum("raises" in row["reference"] for row in rows),
        reference_sha256=digest(reference),
        candidate_sha256=digest(candidate),
        diff=diff(reference, candidate),
        engine="Bounded AST",
    )
    if discover:
        # A nested comparison on the same outcomes. Every baseline row is still exported.
        thresholds.update(
            baseline_inputs=baseline,
            baseline_differences=sum(not row["match"] for row in rows[:baseline]),
            added_differences=sum(not row["match"] for row in rows[baseline:]),
        )
        result["thresholds"] = thresholds
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("examples", type=Path, help="JSON array of example arguments")
    parser.add_argument(
        "--no-thresholds", action="store_true", help="Run only examples and local variants."
    )
    args = parser.parse_args()
    paths = {k: getattr(args, k) for k in ("reference", "candidate", "examples")}
    try:
        if any(f.stat().st_size > 32000 for f in paths.values()):
            raise ValueError("Input files must each be 32 KB or smaller.")
        request = {k: path.read_text(encoding="utf-8-sig") for k, path in paths.items()}
        request["examples"] = json.loads(request["examples"])
        result = compare_pair(request, discover=not args.no_thresholds)
        print(json.dumps(result, indent=2))
        return 1 if result["differences"] else 0
    except (ValueError, OSError, RunnerError, RecursionError) as exc:
        print(f"Patch check stopped. {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
