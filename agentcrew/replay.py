"""Check a portable run using installed policies. No model or network access."""

from __future__ import annotations

import ast
from dataclasses import replace
from types import SimpleNamespace

from .evidence import attribute, diff, digest
from .probes import decode_probe, equal, expected, manifest
from .runner import run_suite
from .tasks import SPECS, TestCase


def verify_record(record):
    """Reconstruct checks from literal data, not code snippets, prompts or recorded claims."""
    spec = SPECS[record["key"]]
    versions = record["versions"]
    if not isinstance(versions, list) or not 1 <= len(versions) <= 3:
        raise ValueError("Expected 1–3 revisions")
    raw = record["generated_tests"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= 32:
        raise ValueError("Missing or excessive checks")
    cases = []
    for t in raw:
        v, idx = decode_probe(spec, t["expr"])
        value, raises = expected(spec, v, idx)
        if raises != t["raises"] or t["expected_repr"] != value:
            raise ValueError("Saved expectation differs from the installed contract.")
        cases.append(TestCase(t["expr"], value, raises, t["origin"], t["source_finding"]))
    tests = manifest(spec, cases)
    if not equal(tests, raw):
        raise ValueError("Test manifest changed.")
    findings = [
        dict(
            id=t["origin"].split(":", 1)[1],
            text=t["source_finding"],
            expr=t["expr"],
            raises=t["raises"],
            expected_repr=t["expected_repr"],
        )
        for t in tests
        if t["origin"].startswith("coder-b:")
    ]
    if not equal(findings, record["coder_b_findings"]) or record["coder_b_enabled"] is not bool(
        findings
    ):
        raise ValueError("Attribution differs from the saved findings.")
    if (
        record["signature"] != spec.signature
        or record["contract"] != spec.description
        or record["spec_title"] != spec.title
    ):
        raise ValueError("The contract changed.")
    validation = manifest(spec, [replace(t, origin="validation") for t in spec.validation])
    metadata = []

    def verify(code, tests, original):
        native = (
            code in (spec.draft_code, spec.final_code) and original["engine"] == "CPython fixture"
        )
        result = run_suite(code, spec, tests, native=native)
        if not equal(original, result):
            # Legacy word-count records can have a different insertion order. Compare
            # complete dictionary literals strictly, retaining every other recorded field.
            if spec.function_name != "word_count":
                raise ValueError("Saved outcomes did not reproduce.")
            normalized = []
            for old, new in zip(original["rows"], result["rows"], strict=True):
                if old["actual"] != new["actual"]:
                    if (
                        old["status"] != "pass"
                        or type(old["actual"]) is not str
                        or len(old["actual"]) > 320
                        or not old["actual"].startswith("{")
                        or not old["actual"].endswith("}")
                        or not equal(
                            ast.literal_eval(old["actual"]), ast.literal_eval(new["actual"])
                        )
                    ):
                        raise ValueError("Saved outcomes did not reproduce.")
                normalized.append(dict(old, actual=new["actual"]))
            if not equal(dict(original, rows=normalized), result):
                raise ValueError("Saved outcomes did not reproduce.")
        return dict(passed=result["passed"], count=result["count"])

    for i, v in enumerate(versions):
        if type(v["code"]) is not str or len(v["code"]) > 8001:
            raise ValueError("Invalid revision length.")
        if digest(v["code"]) != v["sha256"] or v["diff"] != (
            diff(versions[0]["code"], v["code"]) if i else ""
        ):
            raise ValueError("Revision digest mismatch.")
        metadata.append(verify(v["code"], tests, v["suite"]))
    derived = SimpleNamespace(versions=versions, contributions=[])
    attribute(derived)
    if not equal(derived.comparison, record["comparison"]) or not equal(
        derived.contributions, record["contributions"]
    ):
        raise ValueError("Contribution scores changed.")
    if (
        versions[-1]["code"] != record["final_code"]
        or versions[-1]["suite"]["output"] != record["test_output"]
    ):
        raise ValueError("Wrong final revision.")
    checks = {
        label: verify(v["code"], validation, record["validation"][label])
        for label, v in (("draft", versions[0]), ("final", versions[-1]))
    }
    complete = metadata[-1]["passed"] == metadata[-1]["count"]
    clean = checks["final"]["passed"] == checks["final"]["count"]
    if (
        record["tests_passed"] is not complete
        or not equal(record["fix_rounds"], len(versions) - 1)
        or record["status"] != ("failed" if not complete else "passed" if clean else "missed")
    ):
        raise ValueError("Summary differs from reproduced outcomes.")
    return dict(
        reproduced=True,
        key=spec.function_name,
        revisions=metadata,
        validation=checks,
        note="Local checks reproduced. Model identity is not attested.",
    )
