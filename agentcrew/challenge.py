"""Post-run experiments. Inputs and drafts always stay local."""

from __future__ import annotations

from .evidence import digest
from .export import render_challenge_test
from .probes import expected, input_value, manifest
from .runner import run_suite
from .tasks import SPECS, TestCase


def challenge(data):
    if type(data) is not dict or set(data) != {"key", "input", "revisions"}:
        raise ValueError("Expected a contract, one input and one or two revisions.")
    if type(data["key"]) is not str or data["key"] not in SPECS:
        raise ValueError("Unsupported contract.")
    spec = SPECS[data["key"]]
    sources = data["revisions"]
    if (
        type(sources) is not list
        or not 1 <= len(sources) <= 2
        or any(type(code) is not str or not 0 < len(code) <= 8000 for code in sources)
    ):
        raise ValueError("Expected one or two small Python functions.")
    value = input_value(spec, data["input"])
    repr(value).encode("utf-8")
    answer, raises = expected(spec, value, None)
    probe = TestCase(f"{spec.function_name}({value!r})", answer, raises, origin="user")
    tests = manifest(spec, [probe])
    rows = []
    for code in sources:
        code.encode("utf-8")
        # The worker dispatches only exact shipped fixtures to native functions.
        result = run_suite(code, spec, tests, native=code in (spec.draft_code, spec.final_code))
        rows.append({k: result["rows"][0][k] for k in ("status", "actual")})
    return {
        "expr": probe.expr,
        "expected": "raises " + raises if raises else answer,
        "rows": rows,
        "final_sha256": digest(sources[-1]),
        "test_source": render_challenge_test(spec, probe, sources[-1]),
    }
