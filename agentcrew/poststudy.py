"""Check equal-size input batches against both frozen drafts of each saved pair.

Run python -m agentcrew.poststudy to re-execute the 378 additional checks.
Use --full to also verify the original 42 workflows and the earlier crossover.
No model is contacted. The protocol here applies only to the shipped recordings.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .bundled import read_bundled
from .evidence import digest
from .probes import equal
from .replication import ARMS, crossover_rows, filename, verify_folder
from .runner import RunnerError, run_suite
from .tasks import SPECS

ROOT = Path(__file__).resolve().parent.parent / "examples"
SOURCES = ("solo", "tester", "coder_b")
REPORT = "replication/two-way.json"


def identity(row):
    # In Python True == 1. The contract treats an int and a bool differently.
    return json.dumps([row["arg"], row["index"]], sort_keys=True, allow_nan=False)


def batches(solo, crew):
    own = solo["generated_tests"]
    paired = crew["generated_tests"]
    if (
        len(own) != 6
        or len(paired) != 6
        or any(t["origin"] != "solo" for t in own)
        or any(t["origin"] != "tester-baseline" for t in paired[:3])
        or any(not t["origin"].startswith("coder-b:") for t in paired[3:])
    ):
        raise ValueError("Unexpected roles or batch sizes.")
    if list(map(identity, own[:3])) != list(map(identity, own[3:])):
        raise ValueError("Solo did not repeat the first batch. This comparison does not apply.")
    selected = dict(solo=own[:3], tester=paired[:3], coder_b=paired[3:])
    if any(len(set(map(identity, rows))) != 3 for rows in selected.values()):
        raise ValueError("An input batch contains a repeat.")
    return selected


def _exercise(key, record, selected):
    code = record["versions"][0]["code"]
    sha = digest(code)
    if sha != record["versions"][0]["sha256"]:
        raise ValueError("The original draft changed.")
    tests = [
        dict(t, name=f"test_{source}_{i}")
        for source in SOURCES
        for i, t in enumerate(selected[source])
    ]
    suite = run_suite(code, SPECS[key], tests)
    if suite["engine"] != "Bounded AST" or suite["count"] != 9:
        raise ValueError("Unexpected evaluator or suite size.")
    groups = {}
    for i, source in enumerate(SOURCES):
        rows = suite["rows"][3 * i : 3 * i + 3]
        groups[source] = dict(
            inputs=[t["expr"] for t in rows],
            passed=sum(t["status"] == "pass" for t in rows),
            failures=[
                dict(
                    expression=t["expr"],
                    observed=t["actual"],
                    expected="raises " + t["raises"] if t["raises"] else t["expected_repr"],
                )
                for t in rows
                if t["status"] == "fail"
            ],
        )
    return dict(
        seed=record["study_seed"],
        task=key,
        draft_arm=record["track"],
        draft_sha256=sha,
        external={s: record["validation"][s]["passed"] for s in ("draft", "final")},
        batches=groups,
        detecting_sources=[source for source in SOURCES if groups[source]["failures"]],
    )


def read_pair(root, pair):
    key = pair["key"]
    records = [
        read_bundled(root, "replication/" + filename(pair["seed"], key, arm)) for arm in ARMS
    ]
    for arm, rec in zip(ARMS, records, strict=True):
        if rec["track"] != arm or rec["key"] != key or rec["study_seed"] != pair["seed"]:
            raise ValueError("Wrong original pair.")
    return records


def recheck_both(root, index, records):
    """Bind the second comparison to the very same pair the user just replayed."""
    pair = read_bundled(root, "replication/summary.json")["pairs"][index]
    if not equal(records, read_pair(root, pair)):
        raise ValueError("The pair does not match the bundled model runs.")
    selected = batches(*records)
    rows = [_exercise(pair["key"], rec, selected) for rec in records]
    original = read_bundled(root, REPORT)["results"][2 * index : 2 * index + 2]
    if not equal(rows, original):
        raise ValueError("Two-way replay differs.")
    return rows


def audit(root=ROOT, full=False):
    folder = root / "replication"
    saved = read_bundled(root, REPORT)
    read_bundled(root, "replication/protocol.json")
    summary = verify_folder(folder, execute=full)
    if not equal(summary, read_bundled(root, "replication/summary.json")):
        raise ValueError("Bundled summary differs.")
    if full and not equal(
        crossover_rows(folder, summary), read_bundled(root, "replication/crossover.json")
    ):
        raise ValueError("Original crossover differs.")
    rows, omitted = [], []
    totals = {
        arm: dict(
            draft=0,
            final=0,
            prompt_tokens=0,
            completion_tokens=0,
            calls=0,
            repairs=0,
            elapsed_ms=0,
            unique_inputs_by_run=0,
            full_passes=0,
            kept_final=0,
        )
        for arm in ARMS
    }
    external_count = 0
    for pair in summary["pairs"]:
        records = read_pair(root, pair)
        selected = batches(*records)
        generated = {identity(t) for group in selected.values() for t in group}
        for a, b in zip(*(r["validation"]["final"]["rows"] for r in records), strict=True):
            if identity(a) != identity(b):
                raise ValueError("Unmatched external inputs.")
            external_count += 1
            if identity(a) in generated:
                omitted.append(dict(seed=pair["seed"], expression=a["expr"]))
            else:
                totals["solo"]["kept_final"] += a["status"] == "pass"
                totals["crew"]["kept_final"] += b["status"] == "pass"
        for rec in records:
            row = _exercise(pair["key"], rec, selected)
            rows.append(row)
            t = totals[rec["track"]]
            for stage in ("draft", "final"):
                t[stage] += row["external"][stage]
            t["full_passes"] += rec["status"] == "passed"
            t["unique_inputs_by_run"] += len(set(map(identity, rec["generated_tests"])))
            t["calls"] += len(rec["calls"])
            t["repairs"] += len(rec["versions"]) - 1
            t["elapsed_ms"] += rec["elapsed_ms"]
            for field in ("prompt_tokens", "completion_tokens"):
                t[field] += sum(c[field] for c in rec["calls"])
    for arm in ARMS:
        totals[arm]["unique_draft_texts"] = len(
            {r["draft_sha256"] for r in rows if r["draft_arm"] == arm}
        )
    exclusive = {}
    for source in SOURCES:
        catches = [r for r in rows if r["detecting_sources"] == [source]]
        exclusive[source] = dict(
            count=len(catches),
            unique_draft_texts=len({r["draft_sha256"] for r in catches}),
            cases=[{k: r[k] for k in ("seed", "task", "draft_arm")} for r in catches],
        )
    computed = dict(
        pairs=len(summary["pairs"]),
        draft_instances=len(rows),
        test_executions=9 * len(rows),
        only_detecting_source=exclusive,
        recorded_external_per_arm=external_count,
        paired_wins=summary["paired_wins"],
        workflow_totals=totals,
        results=rows,
        overlap_analysis=dict(
            method=saved["overlap_analysis"]["method"],
            excluded=omitted,
            remaining_per_arm=external_count - len(omitted),
        ),
    )
    if not equal(
        computed, {k: v for k, v in saved.items() if k not in ("limits", "scope", "method")}
    ):
        raise ValueError("Recomputed results differ from the bundled two-way audit.")
    return computed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="Recheck the original suites too")
    try:
        report = audit(full=parser.parse_args().full)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RunnerError,
        IndexError,
        RecursionError,
    ) as exc:
        print(f"Verification stopped. {exc}", file=sys.stderr)
        return 2
    print(
        f"Reproduced {report['test_executions']} checks on {report['draft_instances']} frozen drafts. No model calls."
    )
    labels = {"solo": "Solo", "tester": "Tester", "coder_b": "Coder-B"}
    for source, detects in report["only_detecting_source"].items():
        print(
            f"{labels[source]} as sole detector  /  draft instances {detects['count']}"
            f"  /  distinct source texts {detects['unique_draft_texts']}"
        )
    print("The Solo Fibonacci drafts differed only in error-message punctuation.")
    for arm, t in report["workflow_totals"].items():
        n = report["recorded_external_per_arm"]
        kept = report["overlap_analysis"]["remaining_per_arm"]
        print(
            f"{arm} external checks, draft {t['draft']}/{n}, final {t['final']}/{n}, excluding overlap {t['kept_final']}/{kept}."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
