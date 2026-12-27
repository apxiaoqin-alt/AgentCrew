"""Two different questions: coverage ablation and equal-budget role comparison."""

from __future__ import annotations

import time
from pathlib import Path

from .backend import LLMBackend
from .bundled import read_bundled
from .core import AgentCrew
from .tasks import SPECS

STUDY_TASKS = ("clean_checkins", "fibonacci", "word_count")


def summarize(run):
    def score(label):
        return run.validation.get(label, {}).get("passed")

    return {
        "status": run.status,
        "mode": run.mode,
        "repairs": run.fix_rounds,
        "checks": len(run.generated_tests),
        "calls": len(run.calls),
        "unique": len({t["expr"] for t in run.generated_tests}),
        "tokens": sum(c.get("completion_tokens", 0) for c in run.calls)
        if run.calls and all("completion_tokens" in c for c in run.calls)
        else None,
        "draft": score("draft"),
        "final": score("final"),
        "elapsed_ms": run.elapsed_ms,
        "error": run.error,
        "sha256": run.versions[-1]["sha256"] if run.versions else None,
    }


def compare(*, live=False, keys=None, client=None, on_result=None):
    client = client or LLMBackend()
    if live and not client.enabled:
        raise ValueError("A real model is required for the solo comparison.")
    keys = keys or (STUDY_TASKS if live else tuple(SPECS))
    study = {
        "kind": "solo" if live else "ablation",
        "rows": [],
        "model": client.model if live else "",
        "max_calls_each": 6 if live else 0,
        "max_tokens_per_response": 640 if live else 0,
        "budget_s_each": 240,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    for i, key in enumerate(keys):
        spec = SPECS[key]
        row = {"key": key, "title": spec.title, "validation_count": len(spec.validation)}
        # Alternate order. Both participants have access to their own tests and two retries.
        for crew in (False, True) if i % 2 == 0 else (True, False):
            label = "crew" if crew else "solo" if live else "without_b"
            run = AgentCrew(
                llm=client,
                mode="live" if live else "demo",
                strict=live,
                solo=live and not crew,
                enable_coder_b=crew,
            ).run(key)
            row[label] = summarize(run)
            if on_result:
                on_result(key, label, run)
        study["rows"].append(row)
    return study


def read_example(kind):
    name = {
        "control": "transfer-control.json",
        "replication": "replication/summary.json",
        "two-way": "replication/two-way.json",
        "matched": "matched/summary.json",
        "crossover": "crossover.json",
        "transfer": "transfer.json",
        "live": "live.json",
        "first-pass": "first-pass.json",
        "study": "study.json",
        "ablation": "ablation.json",
    }[kind]
    root = Path(__file__).resolve().parent.parent / "examples"
    return read_bundled(root, name)
