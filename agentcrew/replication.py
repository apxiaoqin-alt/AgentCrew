"""Repeat the paired study under a fixed protocol. Execution requires an explicit local endpoint."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from .backend import LLMBackend, case_schema
from .core import AgentCrew
from .probes import equal, validate_schema
from .replay import verify_record
from .runner import RunnerError
from .study import summarize
from .tasks import SPECS

SEEDS = (17, 59, 103)
TASKS = (
    "clean_checkins",
    "fibonacci",
    "fizzbuzz",
    "is_palindrome",
    "is_prime",
    "factorial",
    "word_count",
)
ARMS = ("solo", "crew")


def schedule():
    for index, (seed, key) in enumerate((s, k) for s in SEEDS for k in TASKS):
        for arm in ARMS if index % 2 == 0 else ARMS[::-1]:
            yield seed, key, arm


def protocol():
    return {
        "version": 1,
        "seeds": list(SEEDS),
        "tasks": list(TASKS),
        "order": "solo first in pair 1, then alternate",
        "per_run": {
            "max_calls": 6,
            "max_repairs": 2,
            "temperature": 0.1,
            "max_tokens_each": 640,
            "deadline_seconds": 240,
            "per_request_seconds": 90,
            "fallback": False,
        },
        "score": "3 external checks per scheduled run. An incomplete run earns 0. Count full passes separately.",
        "records": [filename(*args) for args in schedule()],
    }


def filename(seed, key, arm):
    return f"{seed}-{key}-{arm}.json"


def _save(path, record):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def _load(path):
    if path.stat().st_size > 2_000_000:
        raise ValueError("Unexpectedly large record.")
    return json.loads(path.read_text(encoding="utf-8"))


def measure(folder):
    """Sequential runs. Never retry a stopped arm or replace a previous study."""
    probe = LLMBackend()
    if not (
        probe.local and probe.structured and probe.endpoint in ("localhost", "127.0.0.1", "::1")
    ):
        raise ValueError("Set up a loopback model with structured output before starting.")
    folder.mkdir(parents=True, exist_ok=False)
    _save(
        folder / "protocol.json",
        dict(
            protocol(),
            model=probe.model,
            started_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        ),
    )
    for i, (seed, key, arm) in enumerate(schedule(), 1):
        config = AgentCrew(
            llm=LLMBackend(seed=seed),
            mode="live",
            strict=True,
            solo=arm == "solo",
            enable_coder_b=arm == "crew",
        )
        r = config.run(key)
        data = r.to_dict()
        data.update(study_seed=seed, sequence=i)
        _save(folder / filename(seed, key, arm), data)
        print(i, seed, key, arm, r.status, r.elapsed_ms, flush=True, file=sys.stderr)
    summary = aggregate(folder, execute=False)
    _save(folder / "summary.json", summary)
    return summary


def _check_trace(data):
    """Validate protocol consistency. The provider's identity and timing cannot be attested."""

    def natural(v):
        return type(v) is int and v >= 0

    if (
        not natural(data["elapsed_ms"])
        or not natural(data["fix_rounds"])
        or type(data["calls"]) is not list
        or data["fallback_reasons"]
        or data["endpoint"] not in ("localhost", "127.0.0.1", "::1")
    ):
        raise ValueError("Invalid run metadata.")
    for call in data["calls"]:
        if (
            not all(natural(call[k]) for k in ("start_ms", "end_ms"))
            or not call["start_ms"] <= call["end_ms"] <= data["elapsed_ms"] + 1
            or any(
                not natural(call[k]) for k in ("completion_tokens", "prompt_tokens") if k in call
            )
            or call.get("completion_tokens", 0) > 640
        ):
            raise ValueError("Invalid call metadata.")
    if data["status"] == "error":
        if data["backend"] != "incomplete" or data.get("validation", {}).get("final"):
            raise ValueError("An interrupted run cannot claim a completed evaluation.")
        return

    is_crew = data["track"] == "crew"
    stages = (
        {"plan": "Planner", "draft": "Coder-A", "edges": "Coder-B", "baseline": "Tester"}
        if is_crew
        else dict.fromkeys(("plan", "draft", "self_tests", "second_look"), "Solo")
    )
    stages.update({f"repair_{i + 1}": stages["draft"] for i in range(data["fix_rounds"])})
    calls = data["calls"]
    if (
        data["error"]
        or data["backend"] != "llm"
        or data["coder_b_enabled"] is not is_crew
        or len(calls) != len(stages)
        or {c["stage"]: c["agent"] for c in calls} != stages
        or any(c["response"] is not True for c in calls)
        or any(data["sources"].get(stage) != "model" for stage in stages)
        or any(data["sources"].get(k) != "local" for k in ("execution", "validation"))
        or (is_crew and data["sources"].get("review") != "static")
    ):
        raise ValueError("The model call trace does not match its condition.")
    origins = [t["origin"].split(":", 1)[0] for t in data["generated_tests"]]
    required = ["tester-baseline"] * 3 + ["coder-b"] * 3 if is_crew else ["solo"] * 6
    if origins != required or any(t["suite"]["engine"] != "Bounded AST" for t in data["versions"]):
        raise ValueError("Wrong check sources or engine.")
    # Reconstruct the two accepted input batches. Raw provider messages are not retained.
    for offset in (0, 3):
        edges = is_crew and offset == 3
        cases = []
        for t in data["generated_tests"][offset : offset + 3]:
            entry = {"input": t["arg"]}
            if edges:
                entry.update(id=t["origin"].split(":", 1)[1], finding=t["source_finding"])
            elif t["origin"] != required[offset] or t["source_finding"]:
                raise ValueError("Unexpected source attribution.")
            cases.append(entry)
        validate_schema(json.dumps({"cases": cases}), case_schema(SPECS[data["key"]], edges))


def aggregate(folder, *, execute=True):
    """Recompute every metric. Recheck behavioral results of completed arms when requested."""
    saved = _load(folder / "protocol.json")
    if any(not equal(saved.get(k), v) for k, v in protocol().items()):
        raise ValueError("Protocol drift.")
    totals = {
        arm: dict(
            runs=0,
            full_passes=0,
            stopped=0,
            external=0,
            available=0,
            calls=0,
            reported_output_tokens=0,
            elapsed_ms=0,
            repairs=0,
        )
        for arm in ARMS
    }
    pairs = []
    wins = dict(crew=0, solo=0, tied=0)
    for i, (seed, key, arm) in enumerate(schedule(), 1):
        data = _load(folder / filename(seed, key, arm))
        if (
            not equal(data["study_seed"], seed)
            or not equal(data["sequence"], i)
            or data["key"] != key
            or data["track"] != arm
            or data["model"] != saved["model"]
            or data["requested_mode"] != "live"
            or data["fallback_occurred"] is not False
            or data["status"] not in ("passed", "missed", "failed", "error")
            or len(data["calls"]) > 6
            or data["fix_rounds"] > 2
        ):
            raise ValueError(f"Invalid run {i}")
        _check_trace(data)
        stopped = data["status"] == "error"
        if stopped:
            if not data["error"] or data["mode"] != "stopped":
                raise ValueError("Invalid incomplete record.")
        elif data["mode"] != "live":
            raise ValueError("Unexpected non-live record.")
        elif execute:
            verify_record(data)
        info = summarize(SimpleNamespace(**data))
        points = 0 if stopped else info["final"]
        count = len(SPECS[key].validation)
        if type(points) is not int or not 0 <= points <= count:
            raise ValueError("Invalid external score.")
        if i % 2:
            pairs.append({"seed": seed, "key": key})
        pairs[-1][arm] = dict(status=info["status"], points=points)
        if not i % 2:
            delta = pairs[-1]["crew"]["points"] - pairs[-1]["solo"]["points"]
            wins["crew" if delta > 0 else "solo" if delta < 0 else "tied"] += 1
        t = totals[arm]
        t["runs"] += 1
        t["full_passes"] += info["status"] == "passed"
        t["stopped"] += stopped
        t["external"] += points
        t["available"] += count
        t["reported_output_tokens"] += sum(c.get("completion_tokens", 0) for c in data["calls"])
        for k in ("calls", "elapsed_ms", "repairs"):
            t[k] += info[k]
    return dict(
        model=saved["model"], seeds=list(SEEDS), totals=totals, paired_wins=wins, pairs=pairs
    )


def _read_pair(folder, pair):
    seed, key = pair["seed"], pair["key"]
    return [_load(folder / filename(seed, key, arm)) for arm in ARMS]


def _combine(records, pair):
    from .crossover import compare_sources

    if any(r["status"] == "error" for r in records):
        return dict(seed=pair["seed"], key=pair["key"], incomplete=True)
    return dict(seed=pair["seed"], **compare_sources(*records))


def crossover_rows(folder, summary):
    """Secondary analysis after the primary evaluation, always on the original solo draft."""
    rows = [_combine(_read_pair(folder, pair), pair) for pair in summary["pairs"]]
    return {"kind": "post-study crossover", "rows": rows}


def verify_folder(folder, *, execute=True):
    result = aggregate(folder, execute=execute)
    if not equal(result, _load(folder / "summary.json")):
        raise ValueError("Summary drift.")
    return result


def recheck_pair(folder, index, *, bundled=False):
    """Recheck one selected pair locally. The caller never supplies filenames or programs."""
    if type(index) is not int or not 0 <= index < len(SEEDS) * len(TASKS):
        raise ValueError("Unknown pair.")
    summary = verify_folder(folder, execute=False)
    pair = summary["pairs"][index]
    records = _read_pair(folder, pair)
    for record in records:
        if record["status"] != "error":
            verify_record(record)
    crossed = _combine(records, pair)
    if not equal(crossed, _load(folder / "crossover.json")["rows"][index]):
        raise ValueError("Post-study comparison differs.")

    def outcome(record):
        if record["status"] == "error":
            return {"status": "error", "error": record["error"]}
        final = record["validation"]["final"]
        return {
            "status": record["status"],
            "external": final["passed"],
            "checks": record["versions"][-1]["suite"]["passed"],
            "repairs": record["fix_rounds"],
            "misses": [
                dict(
                    expr=t["expr"],
                    actual=t["actual"],
                    expected="raises " + t["raises"] if t["raises"] else t["expected_repr"],
                )
                for t in final["rows"]
                if t["status"] == "fail"
            ],
        }

    result = {
        "seed": pair["seed"],
        "key": pair["key"],
        "cross": crossed,
        "solo": outcome(records[0]),
        "crew": outcome(records[1]),
    }
    if bundled:
        from .poststudy import recheck_both

        result["both_drafts"] = recheck_both(folder.parent, index, records)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("run", "verify", "crossover"))
    p.add_argument("folder", type=Path, help="New output folder for run, existing study for verify")
    args = p.parse_args()
    try:
        if args.action == "run":
            data = measure(args.folder)
        else:
            data = verify_folder(args.folder)
            cross_path = args.folder / "crossover.json"
            if args.action == "crossover" or cross_path.is_file():
                comparison = crossover_rows(args.folder, data)
                if cross_path.is_file() and not equal(comparison, _load(cross_path)):
                    raise ValueError("Crossover drift.")
                if args.action == "crossover":
                    data = comparison
        print(json.dumps(data, indent=2))
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        RunnerError,
        TypeError,
        IndexError,
        AttributeError,
        RecursionError,
    ):
        print(
            "Study could not finish. Check the folder, local setup and record integrity.",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
