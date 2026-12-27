"""Apply all three input sources to each identical original solo draft, offline."""

from __future__ import annotations

import json
import sys

from .bundled import read_bundled
from .evidence import digest
from .replay import verify_record
from .runner import RunnerError, run_suite
from .study import STUDY_TASKS
from .tasks import SPECS
from .transfer import ROOT


def compare_sources(solo, crew):
    """Run inputs from independently recorded programs against just one fixed source."""
    key = solo["key"]
    spec = SPECS[key]
    if (
        crew["key"] != key
        or (solo["track"], crew["track"]) != ("solo", "crew")
        or any(r["mode"] != "live" or r["fallback_occurred"] for r in (solo, crew))
    ):
        raise ValueError("Mismatched source conditions.")
    if solo["model"] != crew["model"]:
        raise ValueError("Expected the same model in both arms.")
    code = solo["versions"][0]["code"]
    row = {"key": key, "title": spec.title, "sha256": digest(code)}
    for label, source, prefix in [
        ("solo", solo, "solo"),
        ("tester", crew, "tester-baseline"),
        ("edges", crew, "coder-b:"),
    ]:
        tests = [t for t in source["generated_tests"] if t["origin"].startswith(prefix)]
        suite = run_suite(code, spec, tests)
        row[label] = {
            "passed": suite["passed"],
            "count": len(tests),
            "failures": [
                {
                    "expr": t["expr"],
                    "origin": t["origin"],
                    "actual": t["actual"],
                    "expected": ("raises " + t["raises"]) if t["raises"] else t["expected_repr"],
                }
                for t in suite["rows"]
                if t["status"] == "fail"
            ],
        }
    return row


def crossover():
    rows = []
    for key in STUDY_TASKS:

        def read(arm, contract=key):
            record = read_bundled(ROOT, f"runs/{contract}-{arm}.json")
            if (
                record["track"] != arm
                or record["key"] != contract
                or record["mode"] != "live"
                or record["fallback_occurred"]
            ):
                raise ValueError("Invalid source condition.")
            verify_record(record)
            return record

        solo, crew = read("solo"), read("crew")
        rows.append(compare_sources(solo, crew))
    return {"kind": "crossover", "rows": rows}


def main():
    try:
        print(json.dumps(crossover(), indent=2))
        return 0
    except (ValueError, KeyError, OSError, RunnerError, TypeError):
        print("Could not recheck the original pairs.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
