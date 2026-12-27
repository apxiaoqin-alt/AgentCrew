"""Collect a separate local study into a NEW directory. No remote requests or retries."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from .backend import LLMBackend, case_schema, safe_reason
from .bundled import fingerprint
from .evidence import repair_hints
from .matched_protocol import (
    DIAGNOSIS,
    MODEL,
    evaluate,
    historical,
    make_tests,
    protocol,
    question,
    repair_prompt,
    request_id,
    sources,
)
from .tasks import SPECS


def save(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=True, indent=2, allow_nan=False)
        fh.write("\n")


def local_client(seed):
    client = LLMBackend(seed=seed)
    if (
        not client.local
        or client.model != MODEL
        or not client.structured
        or client.endpoint not in ("127.0.0.1", "::1")
    ):
        raise ValueError(
            "Require the local study model, structured responses and a numeric loopback endpoint."
        )
    return client


def collect(folder):
    local_client(17)
    plan = protocol()
    folder.mkdir(parents=True, exist_ok=False)
    save(folder / "protocol.json", plan)
    print("Fixed protocol", fingerprint(plan), flush=True)
    calls = []

    def ask(row, stage, arm, prompt, schema=None):
        client = local_client(row["seed"])
        record = dict(
            pair=row["pair"],
            stage=stage,
            arm=arm,
            request_sha256=request_id(client, prompt, schema),
        )
        started = time.perf_counter()
        try:
            record.update(
                text=client.chat(*prompt, schema=schema, timeout=plan["timeout_s"]), error=None
            )
        except Exception as exc:
            record.update(text=None, error=safe_reason(exc))
        record.update(ms=round((time.perf_counter() - started) * 1000), usage=client.usage())
        with (folder / "progress.jsonl").open("a", encoding="ascii") as fh:
            fh.write(json.dumps(record) + "\n")
        calls.append(record)
        print(
            len(calls),
            stage,
            row["task"],
            row["seed"],
            arm,
            record["ms"],
            record["error"] or "ok",
            flush=True,
        )
        return record["text"]

    answers = {}
    for i, solo, _ in sources():
        row = plan["pairs"][i]
        spec = SPECS[row["task"]]
        for arm in row["order"]:
            visible = solo["versions"][0]["code"] if arm == "visible" else None
            prompt = question(spec, solo["generated_tests"][:3], visible)
            answers[i, arm] = ask(row, "select", arm, prompt, case_schema(spec, False))

    diagnoses = []
    for i, solo, crew in sources():
        row = plan["pairs"][i]
        spec = SPECS[row["task"]]
        code = solo["versions"][0]["code"]
        for arm in row["order"]:
            try:
                second = make_tests(spec, answers[i, arm])
            except (ValueError, RecursionError):
                continue
            rows = evaluate(spec, code, solo["generated_tests"][:3] + second)
            if any(t["status"] == "fail" for t in rows):
                ask(row, "patch", arm, repair_prompt(spec, code, rows))
        if repair_hints(code):
            rows = evaluate(spec, code, historical(solo, crew))
            if any(t["status"] == "fail" for t in rows):
                diagnoses.append((row, spec, code, rows))
    for index, (row, spec, code, rows) in enumerate(diagnoses):
        for arm in DIAGNOSIS[:: 1 if index % 2 == 0 else -1]:
            ask(row, "diagnose", arm, repair_prompt(spec, code, rows, hint=arm == "hint"))
    save(folder / "calls.json", dict(protocol_sha256=fingerprint(plan), calls=calls))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    collect(parser.parse_args().new_directory)
