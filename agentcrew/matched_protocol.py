"""Fixed inputs and request constructors for the local, matched second-look study."""

from __future__ import annotations

import json

from .backend import LLMBackend, case_schema, input_domain, patch_request
from .bundled import fingerprint, read_bundled
from .evidence import digest, failure_report, repair_hints
from .poststudy import ROOT, read_pair
from .probes import input_value, manifest, parse_list, parse_model_cases, validate_schema
from .runner import run_suite
from .tasks import SPECS

MODEL = "Qwen2.5-Coder-7B-Instruct-Q4_K_M"
VISIBILITY = ("visible", "blind")
DIAGNOSIS = ("plain", "hint")


def sources():
    for i, pair in enumerate(read_bundled(ROOT, "replication/summary.json")["pairs"]):
        solo, crew = read_pair(ROOT, pair)
        yield i, solo, crew


def question(spec, first, code=None):
    # The optional source is the only difference. Same role, format, contract and history.
    return (
        "Find inputs that reveal possible bugs in a Python function. Choose exactly 3 distinct "
        "new inputs, different from the previous inputs. Include edge cases. Return "
        '{"cases":[{"input":VALUE},{"input":VALUE},{"input":VALUE}]} as JSON only. '
        "Replace VALUE with "
        + input_domain(spec, structured=True)
        + ". Keep examples short. Do not give reasons or expected results.",
        f"Contract for {spec.signature}\n{spec.description}\nPrevious inputs\n"
        + json.dumps([t["arg"] for t in first], ensure_ascii=False)
        + ("\nCurrent function\n" + code if code is not None else ""),
    )


def protocol():
    rows = []
    for i, solo, crew in sources():
        key = solo["key"]
        spec = SPECS[key]
        first = solo["generated_tests"][:3]
        if len(first) != 3 or any(t["index"] is not None for t in first):
            raise ValueError("Expected three whole-input tests")
        code = solo["versions"][0]["code"]
        rows.append(
            dict(
                pair=i + 1,
                task=key,
                seed=solo["study_seed"],
                draft_sha256=digest(code),
                solo_record=fingerprint(solo),
                crew_record=fingerprint(crew),
                first=[t["arg"] for t in first],
                order=list(VISIBILITY[:: 1 if i % 2 == 0 else -1]),
                prompt_sha256={
                    arm: fingerprint(question(spec, first, code if arm == "visible" else None))
                    for arm in VISIBILITY
                },
                schema_sha256=fingerprint(case_schema(spec, False)),
            )
        )
    return {
        "protocol": "AgentCrew / matched second look / 1",
        "population": "All 21 frozen Solo first drafts, in original summary order. No sampling.",
        "primary": "Count draft instances passing the first three inputs but failing at least one new slot. Paired discordance by task and seed.",
        "repeats": "Count slots repeating any earlier typed input, including within the second batch. Execute repeats, no resampling.",
        "limits": "One three-slot batch per arm. Invalid batch or call failure: zero additional catches, keep record, count separately.",
        "secondary": "If any of the six checks fail, allow one identical-policy Solo patch using only that arm's failures, no hints. Score the frozen result on the same three external checks. Keep the draft on invalid response or unsupported patch. No patch selection by external score.",
        "diagnosis": "Separate control on every original Solo draft with a static hint and a failure in the fixed historical Solo first 3 + Tester 3 + B 3. Same failures, same one-patch allowance, optional static hint only. Alternate plain first then hint first. Score against the nine checks and three external checks.",
        "sequence": "Finish all input calls before any patches. Patches in pair order and same arm order. Diagnosis last. No external outcomes supplied to the model.",
        "model": MODEL,
        "endpoint": "loopback only",
        "temperature": 0.1,
        "max_tokens": 640,
        "timeout_s": 120,
        "seed": "original task seed on every call",
        "retries": 0,
        "pairs": rows,
    }


def make_tests(spec, answer):
    # Repeated values are observations. Validate the envelope, then each slot separately.
    validate_schema(answer, case_schema(spec, False))
    items = []
    for row in parse_list(answer):
        input_value(spec, row["input"])
        items.extend(parse_model_cases(json.dumps([row]), spec, False))
    return [
        dict(t, name=f"test_second_{i}", origin="second")
        for i, t in enumerate(manifest(spec, items))
    ]


def evaluate(spec, code, tests):
    result = run_suite(code, spec, tests)
    if result["engine"] != "Bounded AST" or result["count"] != len(tests):
        raise ValueError("Incomplete evaluator result")
    return result["rows"]


def repair_prompt(spec, code, rows, *, hint=False):
    detail = failure_report(rows)
    if hint:
        detail += "\nReviewer diagnosis to check against the failure:\n" + "\n".join(
            repair_hints(code)
        )
    return patch_request(spec, code, detail, solo=True)


def historical(solo, crew):
    return [
        dict(t, name=f"test_shared_{i}", origin="shared", source_finding="")
        for i, t in enumerate(solo["generated_tests"][:3] + crew["generated_tests"])
    ]


def request_id(client, prompt, schema):
    payload = client.build_payload(*prompt)
    if schema:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "cases", "strict": True, "schema": schema},
        }
    payload["seed"] = client.seed
    return fingerprint(payload)


def client_for(seed):
    client = LLMBackend(seed=seed)
    # Reconstruct the expected payload independently of local machine settings.
    client.model = MODEL
    return client
