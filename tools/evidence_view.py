"""Build or validate the standalone, read-only case viewer from bundled records."""

import argparse
import base64
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "tools" / "viewer"


def _read(name):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _policy_hash(text):
    return "sha256-" + base64.b64encode(bytes.fromhex(_hash(text))).decode("ascii")


def _case():
    hinted = _read("transfer.json")
    control = _read("transfer-control.json")
    initial = hinted["versions"][0]
    if initial["code"] != control["versions"][0]["code"] or (
        hinted["generated_tests"] != control["generated_tests"]
        or _hash(initial["code"]) != initial["sha256"]
    ):
        raise ValueError("The saved repair paths do not share a draft and test list.")
    hint = next(
        e["detail"]
        for e in hinted["events"]
        if e["agent"] == "Reviewer" and "diagnosis" in e["message"]
    )
    return {
        "model": hinted["model"],
        "hash": initial["sha256"],
        "draft": initial["code"],
        "rows": initial["suite"]["rows"],
        "hint": hint,
        "paths": {
            key: {
                "code": run["final_code"],
                "diff": run["versions"][-1]["diff"],
                "repairs": run["fix_rounds"],
                "passed": run["versions"][-1]["suite"]["passed"],
                "external": run["validation"]["final"]["rows"],
            }
            for key, run in (("hint", hinted), ("control", control))
        },
    }


def _study():
    study = _read("replication/two-way.json")
    pairs = {}
    repeated = 0
    for row in study["results"]:
        seed, task, arm = row["seed"], row["task"], row["draft_arm"]
        path = f"replication/{seed}-{task}-{arm}.json"
        saved = _read(path)
        draft = saved["versions"][0]["code"]
        if (
            _hash(draft) != row["draft_sha256"]
            or row["external"]["draft"] != saved["validation"]["draft"]["passed"]
            or row["external"]["final"] != saved["validation"]["final"]["passed"]
            or saved["key"] != task
            or saved["study_seed"] != seed
            or saved["track"] != arm
        ):
            raise ValueError(f"Draft and study disagree for {path}")
        if arm == "solo":
            tests = [test["expr"] for test in saved["generated_tests"]]
            repeated += int(len(tests) == 6 and tests[:3] == tests[3:])
        pair = pairs.setdefault((seed, task), {"task": task, "seed": seed})
        if arm in pair:
            raise ValueError(f"Repeated draft {path}")
        pair[arm] = dict(
            code=draft,
            sha256=row["draft_sha256"],
            batches=row["batches"],
            external=row["external"],
        )
    if (
        len(pairs) != study["pairs"]
        or repeated != len(pairs)
        or not all({"solo", "crew"} <= p.keys() for p in pairs.values())
    ):
        raise ValueError("The recorded pair or input structure has changed.")
    return {
        "pairs": list(pairs.values()),
        "runs": study["draft_instances"],
        "checks": study["test_executions"],
        "totals": study["workflow_totals"],
        "repeated": repeated,
    }


def _matched():
    from agentcrew.bundled import fingerprint
    from agentcrew.matched import records

    plan, data, result = records()
    if (
        fingerprint(plan) != result["protocol_sha256"]
        or fingerprint(data) != result["record_sha256"]
    ):
        raise ValueError("The matched recordings changed.")
    return result


def build():
    template = (TEMPLATES / "page.html").read_text(encoding="utf-8")
    style = (TEMPLATES / "style.css").read_text(encoding="utf-8")
    script = (TEMPLATES / "viewer.js").read_text(encoding="utf-8")
    mark = (ROOT / "agentcrew/web/mark.svg").read_text(encoding="utf-8")
    data = json.dumps(
        {"case": _case(), "study": _study(), "matched": _matched()},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    # A recorded string cannot close its inert data tag. All record values use textContent.
    return (
        template.replace("@@MARK@@", mark)
        .replace("@@CSSHASH@@", _policy_hash(style))
        .replace("@@JSHASH@@", _policy_hash(script))
        .replace("@@STYLE@@", style)
        .replace("@@SCRIPT@@", script)
        .replace("@@RECORDS@@", data.replace("<", "\\u003c"))
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Regenerate index.html")
    args = parser.parse_args()
    target = ROOT / "index.html"
    document = build()
    if args.write:
        target.write_text(document, encoding="utf-8", newline="\n")
    if target.read_text(encoding="utf-8") != document:
        raise SystemExit(
            "The case viewer is out of date. Run python -m tools.evidence_view --write"
        )
    print("Standalone index.html matches the bundled records and templates.")


if __name__ == "__main__":
    main()
