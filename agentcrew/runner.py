"""Supervise one closed-input unittest process and check its full manifest."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .probes import manifest


class RunnerError(Exception):
    """Infrastructure fault or unsupported source. Never count as a test pass."""


class UnsupportedProgram(RunnerError):
    """A valid worker reply explicitly reported a bounded-language refusal."""


def verify(report, tests):
    if not isinstance(report, dict):
        raise RunnerError("Malformed runner response.")
    if report.get("error"):
        raise RunnerError(str(report["error"])[:250])
    names = [t["name"] for t in tests]
    rows = report.get("rows", [])
    if (
        report.get("engine") not in ("Bounded AST", "CPython fixture")
        or type(report.get("count")) is not int
        or not names
        or len(set(names)) != len(names)
        or report.get("count") != len(names)
        or not isinstance(rows, list)
        or not all(isinstance(x, dict) for x in rows)
        or any(set(x) != {"name", "actual", "status"} or type(x["actual"]) is not str for x in rows)
        or [x.get("name") for x in rows] != names
        or any(x.get("status") not in ("pass", "fail") for x in rows)
        or [x["name"] for x in rows if x["status"] == "fail"] != report.get("failures")
    ):
        raise RunnerError("Test IDs, counts or outcomes do not match the generated suite.")
    rows = [dict(t, **r) for t, r in zip(tests, rows, strict=True)]
    failed = len(report["failures"])
    summary = [f"{r['name']} ... " + ("ok" if r["status"] == "pass" else "FAIL") for r in rows]
    summary += ["", f"Ran {len(rows)} tests", f"FAILED (failures={failed})" if failed else "OK"]
    return dict(
        engine=report["engine"],
        count=len(rows),
        passed=len(rows) - failed,
        ok=not failed,
        rows=rows,
        output="\n".join(summary),
    )


def run_suite(code, spec, tests, *, native=False, timeout=6):
    payload = dict(key=spec.function_name, code=code, tests=tests, native=native)
    report = verify(run_worker(payload, timeout=timeout), tests)
    if report["engine"] != ("CPython fixture" if native else "Bounded AST"):
        raise RunnerError("Unexpected execution engine.")
    return report


def run_worker(payload, *, timeout=6):
    """Shared bounded transport for fixed policies and differential checks."""
    if timeout <= 0:
        raise RunnerError("Run budget exhausted.")
    body = json.dumps(payload, allow_nan=False).encode("ascii")
    if len(body) > 262144:
        raise RunnerError("Suite exceeds the local runner limit.")
    worker = Path(__file__).with_name("worker.py").resolve()
    env = {k: os.environ[k] for k in ("SystemRoot", "SystemDrive", "WINDIR") if k in os.environ}
    try:
        with tempfile.TemporaryDirectory(prefix="agentcrew-") as tmp:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", str(worker)],
                input=body,
                capture_output=True,
                cwd=tmp,
                env=env,
                timeout=timeout,
                check=False,
            )
        if p.returncode or len(p.stdout) > 262144:
            raise RunnerError("Worker stopped or exceeded its result budget.")
        data = json.loads(p.stdout)
        if not isinstance(data, dict):
            raise RunnerError("Malformed worker response.")
        if data.get("error"):
            if data.get("unsupported") is True:
                raise UnsupportedProgram(str(data["error"])[:250])
            raise RunnerError(str(data["error"])[:250])
        return data
    except subprocess.TimeoutExpired as exc:
        raise RunnerError("Test worker timed out. No result was accepted.") from exc
    except (OSError, UnicodeError, ValueError) as exc:
        raise RunnerError("Worker failed to return a complete result.") from exc


def run_tests(code, spec, test_cases=None, include_coder_b=True):
    """Compatibility entry point. Raw external code always uses the bounded interpreter."""
    if test_cases is None:
        test_cases = list(spec.tests)
        if include_coder_b:
            test_cases.extend(f.to_test_case() for f in spec.edge_findings)
    result = run_suite(
        code, spec, manifest(spec, test_cases), native=code in (spec.draft_code, spec.final_code)
    )
    return result["ok"], result["output"]
