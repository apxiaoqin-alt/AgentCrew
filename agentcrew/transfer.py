"""Follow up one real miss by adding the other arm's independent probes.

This is a paired case study after the original measurements. No new draft,
replacement baseline, additional hand-written inputs or fixture patches.
"""

from __future__ import annotations

from pathlib import Path

from .bundled import read_bundled
from .core import AgentCrew, _Session
from .evidence import EventBus, review_code
from .probes import manifest
from .replay import verify_record
from .tasks import SPECS, TestCase

ROOT = Path(__file__).resolve().parent.parent / "examples"
KEY = "clean_checkins"


def _read(arm):
    return read_bundled(ROOT, f"runs/{KEY}-{arm}.json")


def inputs():
    solo, crew = _read("solo"), _read("crew")
    for arm, r in (("solo", solo), ("crew", crew)):
        if (
            r["key"] != KEY
            or r["mode"] != "live"
            or r["track"] != arm
            or r["fallback_occurred"]
            or r["model"] != solo["model"]
        ):
            raise ValueError("The two source records must be the paired Live runs.")
        verify_record(r)
    if not solo["tests_passed"] or solo["fix_rounds"] or solo["status"] != "missed":
        raise ValueError("Expected the original self-checked draft with an external miss.")
    base = solo["generated_tests"]
    edges = [t for t in crew["generated_tests"] if t["origin"].startswith("coder-b:")]
    if not edges or not all(t["origin"] == "solo" for t in base):
        raise ValueError("The source checks have lost their attribution.")
    cases = [
        TestCase(t["expr"], t["expected_repr"], t["raises"], t["origin"], t["source_finding"])
        for t in base + edges
    ]
    return solo["final_code"], crew["coder_b_findings"], cases


class _Transfer(_Session):
    def build(self):
        code, findings, cases = inputs()
        self.r.track = "transfer"
        self.stages.update(
            plan="local",
            draft="saved-solo",
            edges="saved-crew",
            baseline="saved-solo",
            review="static",
        )
        self.emit(
            "Planner",
            "plan",
            "Pair two saved runs on one contract",
            self.spec.description,
            "done",
            "local",
        )
        self.emit("Coder-A", "code", "Reuse the exact solo draft", code, "done", "saved-solo")
        self.r.coder_b_findings = findings
        self.emit(
            "Coder-B",
            "code",
            "Import every independent probe from the paired run",
            "\n".join(f["expr"] for f in findings),
            "done",
            "saved-crew",
        )
        self.check_program(code, "saved-solo")
        self.emit(
            "Reviewer",
            "review",
            "Original results reproduced before transfer",
            "\n".join(review_code(code)),
            "done",
            "static",
        )
        self.emit(
            "Tester",
            "test",
            "Keep every original self-check and add only B's probes",
            state="running",
            source="saved-solo",
        )
        return code, cases


def transfer(client=None, *, include_diagnosis=True):
    """Live follow-up, opt-in. Provider sees only the bundled draft and failing probes."""
    config = AgentCrew(llm=client, mode="live", strict=True, include_diagnosis=include_diagnosis)
    return _Transfer(config, KEY, EventBus(), None).run()


def verify_transfer(saved=None, *, pair=None):
    """No model calls. Reconstruct the combined suite from both source files."""
    if saved is None:
        saved = read_bundled(ROOT, "transfer.json")
    code, findings, cases = pair if pair is not None else inputs()
    if (
        saved["track"] != "transfer"
        or saved["mode"] != "transfer"
        or saved["key"] != KEY
        or saved["fallback_occurred"]
        or saved["versions"][0]["code"] != code
        or saved["generated_tests"] != manifest(SPECS[KEY], cases)
        or saved["coder_b_findings"] != findings
    ):
        raise ValueError("The follow-up did not preserve the original draft and checks.")
    result = verify_record(saved)
    rows = saved["versions"][0]["suite"]["rows"]
    if any(t["status"] != "pass" for t in rows if t["origin"] == "solo"):
        raise ValueError("An original self-check changed.")
    result.update(
        matched_inputs=True,
        new_failures=[
            t["origin"]
            for t in rows
            if t["status"] == "fail" and t["origin"].startswith("coder-b:")
        ],
    )
    return result


def verify_case():
    """Check both sides of the review-hint comparison using the same saved inputs."""
    main = read_bundled(ROOT, "transfer.json")
    control = read_bundled(ROOT, "transfer-control.json")
    pair = inputs()
    reviewed = verify_transfer(main, pair=pair)
    reviewed["without_diagnosis"] = verify_transfer(control, pair=pair)
    reviewed["conditions_checked"] = True
    return reviewed
