"""Recompute the matched study offline. Saved model replies are data, never Python programs."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from .backend import case_schema
from .bundled import fingerprint, read_bundled
from .core import _parse_code
from .evidence import digest, repair_hints
from .matched_protocol import (
    DIAGNOSIS,
    ROOT,
    VISIBILITY,
    client_for,
    evaluate,
    historical,
    make_tests,
    protocol,
    question,
    repair_prompt,
    request_id,
    sources,
)
from .probes import equal, manifest, parse_object
from .runner import RunnerError, UnsupportedProgram
from .subset import Unsupported, check_tree
from .tasks import SPECS

BUNDLE = "matched/"


def _key(c):
    return c["stage"], c["pair"], c["arm"]


def _calls(plan, data):
    if not equal(plan, protocol()) or data["protocol_sha256"] != fingerprint(plan):
        raise ValueError("Different protocol or drafts.")
    lookup = {}
    for c in data["calls"]:
        key = _key(c)
        if key in lookup or type(c["pair"]) is not int or type(c["ms"]) is not int or c["ms"] < 0:
            raise ValueError("Duplicate or malformed call.")
        if (
            not isinstance(c["usage"], dict)
            or set(c["usage"]) - {"prompt_tokens", "completion_tokens"}
            or any(type(n) is not int or n < 0 for n in c["usage"].values())
            or c["usage"].get("completion_tokens", 0) > plan["max_tokens"]
        ):
            raise ValueError("Invalid token counts.")
        if c["error"] is None:
            if not isinstance(c["text"], str) or not 0 < len(c["text"]) <= 16000:
                raise ValueError("Missing answer.")
        elif not isinstance(c["error"], str) or not c["error"] or c["text"] is not None:
            raise ValueError("Ambiguous failed call.")
        lookup[key] = c
    return lookup


def _reply(calls, plan, stage, arm, prompt, schema=None):
    entry = calls[(stage, plan["pair"], arm)]
    if entry["request_sha256"] != request_id(client_for(plan["seed"]), prompt, schema):
        raise ValueError("Recorded call does not match its required prompt.")
    return entry["text"]


def _score(rows):
    return sum(t["status"] == "pass" for t in rows)


def _short(t):
    item = dict(expr=t["expr"], passed=t["status"] == "pass")
    if not item["passed"]:
        item.update(
            actual=t["actual"],
            expected="raises " + t["raises"] if t["raises"] else t["expected_repr"],
        )
    return item


def annotate(previous, following):
    # Both expressions use one canonical repr, but identity is typed JSON, not Python ==.
    seen = {fingerprint([t["arg"], t["index"]]) for t in previous}
    result = []
    for t in following:
        identity = fingerprint([t["arg"], t["index"]])
        result.append(dict(**_short(t), repeat=identity in seen))
        seen.add(identity)
    return result


def _patch(
    calls, plan, stage, arm, spec, code, tests, rows, before, external, original_external=()
):
    result = dict(repair="none", passed=_score(rows), external=before, final_sha256=digest(code))
    result["external_misses"] = [_short(r) for r in original_external if r["status"] == "fail"]
    if result["passed"] == len(rows):
        return result
    prompt = repair_prompt(spec, code, rows, hint=arm == "hint")
    text = _reply(calls, plan, stage, arm, prompt)
    try:
        candidate = _parse_code(text)
        check_tree(candidate, spec.function_name)
    except (ValueError, SyntaxError, Unsupported, RecursionError):
        result["repair"] = "rejected"
        return result
    # Run once, with the patch fixed before observing any external outcomes.
    try:
        checked = evaluate(spec, candidate, tests + external)
    except UnsupportedProgram:
        result["repair"] = "rejected"
        return result
    return dict(
        repair="accepted",
        passed=_score(checked[: len(tests)]),
        external=_score(checked[len(tests) :]),
        final_sha256=digest(candidate),
        external_misses=[_short(r) for r in checked[len(tests) :] if r["status"] == "fail"],
    )


def _one(calls, plan, solo, crew):
    key = plan["task"]
    spec = SPECS[key]
    code = solo["versions"][0]["code"]
    first = solo["generated_tests"][:3]
    external = manifest(spec, [replace(t, origin="validation") for t in spec.validation])
    if len(external) != 3:
        raise ValueError("Expected three external checks.")
    original = evaluate(spec, code, first + external)
    before = _score(original[3:])
    if before != solo["validation"]["draft"]["passed"]:
        raise ValueError("The draft no longer reproduces its external score.")
    result = dict(
        pair=plan["pair"],
        task=key,
        seed=plan["seed"],
        draft_sha256=digest(code),
        draft_external=before,
        first=list(map(_short, original[:3])),
    )
    overlap = {fingerprint([t["arg"], t["index"]]) for t in first}
    for arm in plan["order"]:
        prompt = question(spec, first, code if arm == "visible" else None)
        text = _reply(calls, plan, "select", arm, prompt, case_schema(spec, False))
        try:
            second = make_tests(spec, text)
        except (ValueError, RecursionError):
            result[arm] = dict(
                invalid=True,
                tests=[],
                added=False,
                external=before,
                passed=None,
                repair="none",
                final_sha256=digest(code),
                external_misses=[_short(r) for r in original[3:] if r["status"] == "fail"],
            )
            continue
        tests = first + second
        rows = evaluate(spec, code, tests)
        selected = annotate(first, rows[3:])
        outcome = _patch(
            calls, plan, "patch", arm, spec, code, tests, rows, before, external, original[3:]
        )
        result[arm] = dict(
            tests=selected,
            invalid=False,
            added=_score(rows[:3]) == 3 and _score(rows[3:]) < 3,
            **outcome,
        )
        overlap.update(fingerprint([t["arg"], t["index"]]) for t in tests)
    result["overlap"] = [
        t["expr"] for t in external if fingerprint([t["arg"], t["index"]]) in overlap
    ]

    separate = None
    if repair_hints(code):
        shared = historical(solo, crew)
        rows = evaluate(spec, code, shared)
        if _score(rows) < len(rows):
            separate = dict(
                pair=plan["pair"],
                task=key,
                seed=plan["seed"],
                draft_sha256=digest(code),
                draft_passed=_score(rows),
                draft_external=before,
                failures=[_short(t) for t in rows if t["status"] == "fail"],
                advice=repair_hints(code),
            )
            for arm in DIAGNOSIS:
                separate[arm] = _patch(
                    calls,
                    plan,
                    "diagnose",
                    arm,
                    spec,
                    code,
                    shared,
                    rows,
                    before,
                    external,
                    original[3:],
                )
    return result, separate


def _expected_calls(plan, pairs, diagnosis):
    for stage in ("select", "patch"):
        for row, pair in zip(plan["pairs"], pairs, strict=True):
            for arm in row["order"]:
                if stage == "select" or pair[arm]["repair"] != "none":
                    yield stage, row["pair"], arm
    for i, d in enumerate(diagnosis):
        for arm in DIAGNOSIS[:: 1 if i % 2 == 0 else -1]:
            yield "diagnose", d["pair"], arm


def _totals(pairs):
    totals = dict(
        visible_only=0,
        blind_only=0,
        both=0,
        neither=0,
        draft_external=sum(p["draft_external"] for p in pairs),
        distinct_drafts=len({p["draft_sha256"] for p in pairs}),
        first_failed=sum(any(not t["passed"] for t in p["first"]) for p in pairs),
        overlap=sum(len(p["overlap"]) for p in pairs),
    )
    for p in pairs:
        a, b = (p[arm]["added"] for arm in VISIBILITY)
        totals[
            "both" if a and b else "visible_only" if a else "blind_only" if b else "neither"
        ] += 1
    for arm in VISIBILITY:
        results = [p[arm] for p in pairs]
        tests = [t for r in results for t in r["tests"]]
        totals[arm] = dict(
            added=sum(r["added"] for r in results),
            slots=len(tests),
            repeats=sum(t["repeat"] for t in tests),
            repairs=sum(r["repair"] != "none" for r in results),
            rejected=sum(r["repair"] == "rejected" for r in results),
            external=sum(r["external"] for r in results),
            invalid=sum(r["invalid"] for r in results),
        )
    return totals


def _cost(calls):
    costs = []
    for stage, arms in (("select", VISIBILITY), ("patch", VISIBILITY), ("diagnose", DIAGNOSIS)):
        for arm in arms:
            batch = [v for v in calls if v["stage"] == stage and v["arm"] == arm]

            def total(key, batch=batch):
                return (
                    sum(v["usage"][key] for v in batch)
                    if all(key in v["usage"] for v in batch)
                    else None
                )

            costs.append(
                dict(
                    stage=stage,
                    arm=arm,
                    calls=len(batch),
                    ms=sum(v["ms"] for v in batch),
                    errors=sum(v["error"] is not None for v in batch),
                    input_tokens=total("prompt_tokens"),
                    output_tokens=total("completion_tokens"),
                )
            )
    return costs


def analyze(plan, data):
    calls = _calls(plan, data)
    pairs, diagnosis = [], []
    for i, solo, crew in sources():
        pair, d = _one(calls, plan["pairs"][i], solo, crew)
        pairs.append(pair)
        if d:
            diagnosis.append(d)
    if list(calls) != list(_expected_calls(plan, pairs, diagnosis)):
        raise ValueError("The recorded call order or budget differs from the protocol.")
    return dict(
        protocol_sha256=fingerprint(plan),
        record_sha256=fingerprint(data),
        pairs=pairs,
        diagnosis=diagnosis,
        totals=_totals(pairs),
        calls=len(calls),
        cost=_cost(data["calls"]),
    )


def records():
    return tuple(
        read_bundled(ROOT, BUNDLE + name + ".json") for name in ("protocol", "calls", "summary")
    )


def verify(index=None):
    plan, data, summary = records()
    if index is None:
        if not equal(analyze(plan, data), summary):
            raise ValueError("Matched results differ from the recording.")
        return summary
    if type(index) is not int or not 0 <= index < len(plan["pairs"]):
        raise ValueError("Invalid matched pair.")
    calls = _calls(plan, data)
    _, solo, crew = next(item for item in sources() if item[0] == index)
    pair, d = _one(calls, plan["pairs"][index], solo, crew)
    saved = next((x for x in summary["diagnosis"] if x["pair"] == index + 1), None)
    if not equal(pair, summary["pairs"][index]) or not equal(d, saved):
        raise ValueError("Matched pair differs from the recording.")
    patches = [
        dict(stage=c["stage"], arm=c["arm"], text=c["text"])
        for c in data["calls"]
        if c["pair"] == index + 1 and c["stage"] != "select"
    ]
    spec = SPECS[solo["key"]]
    first = solo["generated_tests"][:3]
    draft = solo["versions"][0]["code"]
    system, shared = question(spec, first)
    visible_system, visible = question(spec, first, draft)
    if visible_system != system or not visible.startswith(shared):
        raise ValueError("The two conditions no longer share the prompt prefix.")
    prompts = dict(
        system=system,
        user=shared,
        visible_suffix=visible[len(shared) :],
        schema=case_schema(spec, False),
        seed=plan["pairs"][index]["seed"],
    )
    return dict(pair=pair, diagnosis=d, draft=draft, patches=patches, prompts=prompts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data", type=Path, help="Analyze separate protocol.json and calls.json files"
    )
    parser.add_argument("--json", action="store_true", help="Print full results")
    args = parser.parse_args()
    if args.data:

        def read(name):
            path = args.data / (name + ".json")
            if path.stat().st_size > 2000000:
                raise ValueError("Study data too large.")
            return parse_object(path.read_text("utf-8-sig"))

        result = analyze(read("protocol"), read("calls"))
    else:
        result = verify()
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
        return
    print(
        "Recomputed locally from recorded replies."
        if not args.data
        else "Analyzed separate recordings."
    )
    t = result["totals"]
    print(
        f"{len(result['pairs'])} Solo drafts, {t['distinct_drafts']} distinct files. {result['calls']} recorded calls."
    )
    for arm in VISIBILITY:
        a = t[arm]
        print(
            f"{arm}: {a['added']} newly exposed, {a['repeats']}/{a['slots']} repeats, "
            f"{a['invalid']} invalid batches, {a['repairs']} patches, {a['rejected']} rejected, "
            f"{t['draft_external']} -> {a['external']} external points out of {3 * len(result['pairs'])}."
        )
    print(f"Separate diagnosis control: {len(result['diagnosis'])} matched repairs.")
    for d in result["diagnosis"]:
        print(
            d["task"],
            d["seed"],
            *(f"{arm}: {d[arm]['passed']}/9, {d[arm]['external']}/3 external" for arm in DIAGNOSIS),
        )


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, RunnerError, RecursionError, OSError) as exc:
        sys.exit("Matched replay stopped: " + str(exc)[:180])
