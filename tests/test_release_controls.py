"""Reproductions supplied by the independent reviewers, kept as regression tests."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Barrier, Event
from unittest import TestCase
from unittest.mock import patch

from agentcrew import rebuild, transfer
from agentcrew.bundled import PINNED, fingerprint, read_bundled
from agentcrew.challenge import challenge
from agentcrew.core import AgentCrew
from agentcrew.evidence import digest
from agentcrew.patchlab import compare_pair
from agentcrew.runner import RunnerError
from agentcrew.tasks import SPECS
from tests.test_agentcrew import _FakeLLM
from tests.test_rebuild import Local, ticket


class Compatibility(TestCase):
    def test_unvalued_subscript_cannot_appear_as_a_clean_patch(self):
        ref = "def tally(words):\n    counts = {}\n    return counts\n"
        code = ref.replace("return counts", "counts[words[0]]: int\n    return counts")
        with self.assertRaisesRegex(RunnerError, "Line 3.*variable name"):
            compare_pair(dict(reference=ref, candidate=code, examples=[["tea"]]))
        with self.assertRaises(RunnerError):
            compare_pair(dict(reference=code, candidate=ref, examples=[["tea"]]))

    def test_my_draft_cannot_claim_a_pass_after_ignoring_an_index(self):
        source = (
            "def word_count(text):\n    words = text.lower().split()\n    counts = {}\n"
            "    counts[words[0]]: int\n    for word in words:\n"
            "        counts[word] = counts.get(word, 0) + 1\n    return counts\n"
        )
        r = AgentCrew(mode="demo").run("word_count", draft=source)
        self.assertEqual(r.status, "error")
        self.assertFalse(r.tests_passed)
        self.assertIn("Line 4", r.error)
        self.assertFalse(r.versions)

    def test_simple_declaration_and_valued_subscript_still_work(self):
        ref = "def tally(x): return {x: 1}"
        code = "def tally(x):\n    d: dict\n    d = {}\n    d[x]: int = 1\n    return d"
        result = compare_pair(dict(reference=ref, candidate=code, examples=["tea", "mint"]))
        self.assertFalse(result["differences"])

    def test_one_extra_input_survives_export_and_reproduces_in_python(self):
        bad = (
            "def fibonacci(n):\n    if isinstance(n, bool): raise TypeError\n"
            "    if n < 0: raise ValueError\n    a,b=0,1\n"
            "    for _ in range(n): a,b=b,a+b\n    return a\n"
        )
        good = SPECS["fibonacci"].final_code
        result = challenge(dict(key="fibonacci", input=-1.5, revisions=[good, bad]))
        self.assertEqual([r["status"] for r in result["rows"]], ["pass", "fail"])
        self.assertEqual(result["final_sha256"], digest(bad))
        self.assertIn(digest(bad), result["test_source"])
        self.assertNotIn(bad, result["test_source"])
        self.assertIn("subject(-1.5)", result["test_source"])
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "test_extra.py"
            script.write_text(result["test_source"], encoding="ascii")
            for revision, status in ((bad, 1), (good, 0)):
                (Path(tmp) / "fibonacci.py").write_text(revision, encoding="utf-8")
                out = subprocess.run(
                    [sys.executable, "-B", "-S", script.name],
                    cwd=tmp,
                    timeout=10,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(out.returncode, status, out.stderr)
                self.assertIn(b"Ran 1 test ", out.stderr)

    def test_float_and_boolean_are_not_integer_checks(self):
        for arg in [True, 1.0, None]:
            data = challenge(
                dict(key="fibonacci", input=arg, revisions=[SPECS["fibonacci"].final_code])
            )
            self.assertIn(f"subject({arg!r})", data["test_source"])
            self.assertIn("assertRaises(TypeError)", data["test_source"])


class RecordLabels(TestCase):
    def test_reformatting_preserves_all_bundled_identities(self):
        for name, wanted in PINNED.items():
            original = read_bundled(transfer.ROOT, name)
            self.assertEqual(fingerprint(dict(reversed(list(original.items())))), wanted)

    def test_real_first_pass_is_distinct_from_the_recorded_repair(self):
        from agentcrew.backend import code_request, plan_request, probes_request
        from agentcrew.replay import verify_record

        first = read_bundled(transfer.ROOT, "first-pass.json")
        film = read_bundled(transfer.ROOT, "live.json")
        for row, n in [(first, 0), (film, 1)]:
            self.assertTrue(verify_record(row)["reproduced"])
            self.assertFalse(row["fallback_occurred"])
            self.assertEqual(row["mode"], "live")
            self.assertEqual(row["fix_rounds"], n)
            self.assertEqual(len(row["calls"]), 4 + n)
            self.assertEqual(row["status"], "passed")
        self.assertEqual(first["model"], film["model"])
        spec = SPECS["clean_checkins"]
        plan = next(
            e["detail"] for e in first["events"] if e["agent"] == "Planner" and e["state"] == "done"
        )
        templates = {
            "plan": plan_request(spec),
            "draft": code_request(spec, plan),
            "edges": probes_request(spec, plan, edge=True),
            "baseline": probes_request(spec, plan, edge=False),
        }
        self.assertEqual(
            {c["stage"]: c["prompt_sha256"] for c in first["calls"]},
            {stage: digest("\n".join(prompt)) for stage, prompt in templates.items()},
        )
        self.assertNotEqual(first["versions"][0]["sha256"], film["versions"][0]["sha256"])

    def test_duplicate_key_rejected_even_when_final_value_agrees(self):
        with tempfile.TemporaryDirectory() as temp:
            name = "transfer.json"
            text = (transfer.ROOT / name).read_text("utf-8").strip()
            (Path(temp) / name).write_text('{"track":"transfer",' + text[1:], encoding="utf-8")
            with self.assertRaises(ValueError):
                read_bundled(Path(temp), name)

    def test_swapped_duplicated_or_historical_control_stops_before_replay(self):
        root = transfer.ROOT
        main, control = "transfer.json", "transfer-control.json"

        class Selection:
            def __truediv__(self, key):
                return root / {main: a, control: b}.get(key, key)

        for a, b in [(control, main), (main, main), ("transfer-before.json", control)]:
            with (
                self.subTest(a=a, b=b),
                patch.object(transfer, "ROOT", Selection()),
                patch.object(transfer, "verify_transfer") as replay,
                self.assertRaisesRegex(ValueError, "original bundled record"),
            ):
                transfer.verify_case()
            replay.assert_not_called()


class BrokenLocal(Local):
    def __init__(self):
        super().__init__()
        self.gate = Barrier(2, timeout=2)
        self.release = Event()
        self.enabled = True

    def chat(self, system, user, *, timeout, schema=None):
        if "Planner" in system:
            return "Plan."
        self.gate.wait()
        if "Coder-B" in system or system.startswith("You are an independent"):
            raise ValueError("private_model_detail")
        self.release.wait(timeout=2)
        return self.draft


class ParallelCalls(TestCase):
    def test_deadline_and_peer_failure_are_visible_without_provider_text(self):
        client = BrokenLocal()
        try:
            r = AgentCrew(llm=client, strict=True, call_timeout=0.45).run("factorial")
        finally:
            client.release.set()
        self.assertEqual(r.status, "error")
        self.assertFalse(r.fallback_occurred)
        self.assertIn("Coder-A: draft stopped: model deadline", r.error)
        self.assertIn("Coder-B: edges stopped: invalid", r.error)
        self.assertEqual(
            {e.agent for e in r.events if e.kind == "error"}, {"Coder-A", "Coder-B", "Merger"}
        )
        self.assertNotIn("private_model_detail", json.dumps(r.to_dict()))

    def test_briefs_capture_both_causes_in_the_same_budget(self):
        client = BrokenLocal()
        try:
            with self.assertRaisesRegex(
                ValueError, "Coder-A: model deadline.*Coder-B: invalid.*No fallback"
            ) as caught:
                rebuild.generate(ticket(), client, timeout=0.45)
        finally:
            client.release.set()
        self.assertNotIn("private_model_detail", str(caught.exception))

    def test_prompt_fingerprint_and_explicit_diagnosis_flag(self):
        class Repair(_FakeLLM):
            def chat(self, system, user, timeout=60):
                if "fixing" in system:
                    self.request = system + "\n" + user
                elif "Coder-A" in system:
                    return SPECS["fibonacci"].draft_code
                return super().chat(system, user, timeout)

            def usage(self):
                return {
                    "agent": "wrong",
                    "prompt_tokens": 39,
                    "completion_tokens": False,
                    "other": "private",
                }

        for include in (True, False):
            client = Repair()
            with patch("agentcrew.core.repair_hints", return_value=["Review validation."]):
                r = AgentCrew(llm=client, strict=True, include_diagnosis=include).run("fibonacci")
            self.assertEqual(r.status, "passed")
            last = r.calls[-1]
            self.assertEqual(last["prompt_sha256"], digest(client.request))
            self.assertEqual(last["agent"], "Coder-A")
            self.assertIs(last["diagnosis_in_prompt"], include)
            self.assertIs("Reviewer diagnosis" in client.request, include)
            self.assertNotIn("other", last)
            self.assertNotIn("completion_tokens", last)
            self.assertEqual(last["prompt_tokens"], 39)

    def test_handoff_is_honest_about_omitted_checks_without_leaking_results(self):
        client = Local()
        client.draft = "def queue_for(t):\n    return 30 <= t <= 50"
        record = rebuild.generate(ticket(), client)
        self.assertEqual(record["status"], "missed")
        packet = json.loads(rebuild.handoff(record))
        self.assertTrue(all(row["matched"] for row in packet["checks"]))
        self.assertIn("withheld", packet["scope"])
        self.assertNotIn("84", json.dumps([packet["scope"], packet["checks"]]))
        self.assertNotIn("private_source", json.dumps(packet))
        record["private"] = []
        record["status"] = "passed"
        self.assertEqual(json.loads(rebuild.handoff(record)), packet)
