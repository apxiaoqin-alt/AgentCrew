"""Checks are data. Generated text never becomes a test program."""

from __future__ import annotations

import ast
import json
import math
import re
from dataclasses import asdict

from .tasks import EdgeFinding, TaskSpec, TestCase

EXCEPTIONS = {"ValueError", "TypeError", "IndexError", "KeyError", "ZeroDivisionError"}


def clean_text(value, limit=240) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Missing or oversized text field")
    value.encode("utf-8")
    return " ".join(value.split())


def unbox(text: str) -> str:
    if not isinstance(text, str) or len(text) > 16000:
        raise ValueError("Missing or oversized reply")
    t = text.strip()
    if t.startswith("~~~") or t.startswith(chr(96) * 3):
        lines = t.splitlines()
        if len(lines) < 3 or lines[-1].strip() != lines[0][:3]:
            raise ValueError("Incomplete code fence")
        t = "\n".join(lines[1:-1]).strip()
    if not t:
        raise ValueError("Empty reply")
    t.encode("utf-8")
    return t


def validate_schema(text, schema):
    """Check the subset of JSON Schema used by our structured provider request."""

    def matches(value, rule):
        if "anyOf" in rule:
            return any(matches(value, option) for option in rule["anyOf"])
        kind = rule["type"]
        if kind == "object":
            props = rule["properties"]
            return (
                type(value) is dict
                and set(value) == set(props)
                and all(matches(value[k], spec) for k, spec in props.items())
            )
        if kind == "array":
            return (
                type(value) is list
                and rule.get("minItems", 0) <= len(value) <= rule["maxItems"]
                and all(matches(x, rule["items"]) for x in value)
            )
        if kind == "string":
            return (
                type(value) is str
                and rule.get("minLength", 0) <= len(value) <= rule.get("maxLength", 1024)
                and ("pattern" not in rule or re.fullmatch(rule["pattern"], value))
            )
        if kind == "integer":
            return type(value) is int and rule["minimum"] <= value <= rule["maximum"]
        return kind == "boolean" and type(value) is bool

    if not matches(json.loads(unbox(text)), schema):
        raise ValueError("Structured answer does not match the requested schema.")


def parse_object(text: str):
    def unique_object(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Repeated JSON property")
        return dict(pairs)

    return json.loads(text, object_pairs_hook=unique_object)


def parse_list(text: str) -> list:
    raw = parse_object(unbox(text))
    if isinstance(raw, dict) and set(raw) == {"cases"}:
        raw = raw["cases"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= 8 or not all(type(x) is dict for x in raw):
        raise ValueError("Expected 1 to 8 JSON test objects")
    return raw


def input_value(spec: TaskSpec, v):
    """Define a small, predictable input domain before computing expected outputs."""
    name = spec.function_name
    for item in v if type(v) is list else (v,):
        if type(item) is str:
            item.encode("utf-8")
    if name == "clean_checkins":
        if type(v) is list and len(v) <= 24 and all(type(s) is str and len(s) <= 48 for s in v):
            return v
    elif name in ("is_palindrome", "word_count"):
        if type(v) is str and len(v) <= 180:
            return v
    elif type(v) is int and -100 <= v <= (400 if name == "is_prime" else 100):
        return v
    elif name == "fibonacci" and (
        v is None
        or type(v) is bool
        or type(v) is str
        and len(v) <= 32
        or type(v) is float
        and math.isfinite(v)
    ):
        return v
    raise ValueError(f"Input outside the supported domain for {name}")


def decode_probe(spec: TaskSpec, expr: str):
    if type(expr) is not str or not expr or len(expr) > 12288:
        raise ValueError("Invalid probe expression")
    try:
        tree = ast.parse(expr.strip(), mode="eval").body
    except (SyntaxError, RecursionError, ValueError) as exc:
        raise ValueError("Invalid probe expression") from exc
    index = None
    if isinstance(tree, ast.Subscript) and spec.function_name == "fizzbuzz":
        index = ast.literal_eval(tree.slice)
        if type(index) is not int or not -100 <= index <= 100:
            raise ValueError("Invalid result index")
        tree = tree.value
    if (
        not isinstance(tree, ast.Call)
        or not isinstance(tree.func, ast.Name)
        or tree.func.id != spec.function_name
        or len(tree.args) != 1
        or tree.keywords
    ):
        raise ValueError("Expected a single target function call")
    arg = ast.literal_eval(tree.args[0])
    return input_value(spec, arg), index


def reference(spec: TaskSpec, value):
    """Independent task policies. No draft, model or holdout is consulted."""
    k = spec.function_name
    if k == "clean_checkins":
        first = {}
        for label in map(str.strip, value):
            if label:
                first.setdefault(label.casefold(), label)
        return list(first.values())
    if k == "fibonacci":
        if type(value) is not int:
            raise TypeError
        if value < 0:
            raise ValueError
        series = [0, 1]
        for i in range(2, value + 1):
            series.append(series[i - 1] + series[i - 2])
        return series[value]
    if k == "is_prime":
        return value >= 2 and not any(value % i == 0 for i in range(2, value))
    if k == "factorial":
        return math.factorial(value)
    if k == "fizzbuzz":
        if value < 0:
            raise ValueError
        return [
            ("Fizz" * (i % 3 == 0) + "Buzz" * (i % 5 == 0)) or str(i) for i in range(1, value + 1)
        ]
    if k == "is_palindrome":
        chars = [ch.lower() for ch in value if ch.isalnum()]
        return "".join(chars) == "".join(chars)[::-1]
    if k == "word_count":
        words = value.lower().split()
        return {w: words.count(w) for w in dict.fromkeys(words)}
    raise ValueError("Unknown contract")


def expected(spec, arg, idx):
    try:
        result = reference(spec, arg)
        return repr(result if idx is None else result[idx]), ""
    except (TypeError, ValueError) as exc:
        return "", type(exc).__name__
    except IndexError as exc:
        raise ValueError("The requested observation falls outside the result.") from exc


def slug(fid: str):
    return re.sub(r"[^a-zA-Z0-9]+", "_", fid).strip("_").lower()


def parse_model_cases(text: str, spec: TaskSpec, edge: bool):
    items = []
    ids = set()
    calls = set()
    for i, item in enumerate(parse_list(text), 1):
        if "input" in item and "expr" not in item:
            v, idx = input_value(spec, item["input"]), None
        elif "expr" in item and "input" not in item:
            v, idx = decode_probe(spec, item["expr"])
        else:
            raise ValueError("Expected one input per case")
        expr = f"{spec.function_name}({v!r})" + ("" if idx is None else f"[{idx}]")
        if expr in calls:
            raise ValueError("Duplicate probe in one role")
        calls.add(expr)
        answer, error = expected(spec, v, idx)
        # Legacy adapters may include a prediction. It must agree with the contract.
        if item.get("raises") and item["raises"] != error:
            raise ValueError("Exception disagrees with contract")
        if item.get("expected_repr") not in (None, ""):
            raw = item["expected_repr"]
            if not isinstance(raw, str) or len(raw) > 2048 or error:
                raise ValueError("Invalid expectation")
            if not equal(ast.literal_eval(raw), ast.literal_eval(answer)):
                raise ValueError("Prediction disagrees with contract")
        if edge:
            fid = clean_text(item.get("id", f"case-{i}"), 48)
            if not re.fullmatch("[a-zA-Z0-9_-]+", fid) or not slug(fid) or slug(fid) in ids:
                raise ValueError("Duplicate or invalid finding ID")
            ids.add(slug(fid))
            items.append(EdgeFinding(fid, clean_text(item.get("finding")), expr, answer, error))
        else:
            items.append(TestCase(expr, answer, error))
    return items


def equal(a, b):
    """JSON-like strict equality. In particular True must never stand in for 1."""
    if type(a) is not type(b):
        return False
    if type(a) in (tuple, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b, strict=True))
    if type(a) is dict:
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    return a == b


def test_method_name(index, tc):
    if tc.origin.startswith("coder-b:"):
        return "test_coder_b_" + slug(tc.origin.split(":", 1)[1])
    if tc.origin == "validation":
        return f"test_external_{index}"
    return f"test_baseline_{index}"


def manifest(spec: TaskSpec, cases: list[TestCase]) -> list[dict]:
    if not 1 <= len(cases) <= 32:
        raise ValueError("Invalid test count")
    tests, names = [], set()
    for index, tc in enumerate(cases):
        method = test_method_name(index, tc)
        if method in names:
            raise ValueError("Duplicate normalized test ID")
        names.add(method)
        arg, idx = decode_probe(spec, tc.expr)
        if tc.raises:
            if tc.raises not in EXCEPTIONS or tc.expected_repr:
                raise ValueError("Invalid exception expectation")
        elif not tc.expected_repr or len(tc.expected_repr) > 12288:
            raise ValueError("Invalid expectation")
        else:
            ast.literal_eval(tc.expected_repr)
        tests.append(dict(name=method, arg=arg, index=idx, **asdict(tc)))
    return tests
