"""Offline release invariants. No credentials or external services."""

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from queue import Queue
from unittest import TestCase
from unittest.mock import patch

from agentcrew import AgentCrew, LLMBackend
from agentcrew.backend import case_schema
from agentcrew.challenge import challenge
from agentcrew.evidence import repair_hints
from agentcrew.probes import equal, manifest, parse_model_cases
from agentcrew.replay import verify_record
from agentcrew.runner import RunnerError, run_suite, verify
from agentcrew.subset import Machine, Unsupported, check_tree
from agentcrew.tasks import SPECS, resolve
from agentcrew.worker import implementation

FIB = SPECS["fibonacci"]
EVENT = SPECS["clean_checkins"]


class ControlledModel:
    enabled = True
    model = "offline-fixture"
    endpoint = "test.invalid"

    def __init__(self):
        self.requests = []
        self.barrier = threading.Barrier(2, timeout=3)
        self.plan = "independent-plan-marker"
        self.code = FIB.draft_code
        self.patch = FIB.final_code
        self.edges = json.dumps(
            {
                "cases": [
                    {"id": "reject-sign", "finding": "negative should be rejected", "input": -4},
                    {"id": "identity", "finding": "zero remains zero", "input": 0},
                ]
            }
        )
        self.baseline = '[{"input": 10}]'

    def chat(self, system, user, timeout):
        self.requests.append((system, user))
        if system.startswith("You are the Planner"):
            return self.plan
        if system.startswith("You are Coder-A in"):
            self.barrier.wait()
            return self.code
        if system.startswith("You are Coder-B"):
            self.barrier.wait()
            return self.edges
        if system.startswith("You are the Tester"):
            return self.baseline
        if system.startswith("You are Coder-A fixing"):
            return self.patch
        raise AssertionError("Unexpected model role")


class Handoffs(TestCase):
    def run_fake(self, client, **kw):
        return AgentCrew(llm=client, mode="live", **kw).run("fibonacci")

    def test_parallel_handoff_and_failures_only(self):
        m = ControlledModel()
        r = self.run_fake(m, strict=True)
        self.assertEqual((r.mode, r.status, r.fix_rounds), ("live", "passed", 1))
        self.assertEqual(len(m.requests), 5)
        for _, prompt in m.requests[1:4]:
            self.assertIn(m.plan, prompt)
        last = m.requests[-1][1]
        self.assertIn("coder-b:reject-sign", last)
        self.assertIn("negative should be rejected", last)
        self.assertNotIn("zero remains zero", last)
        self.assertNotIn("fibonacci(-7)", last)
        self.assertEqual(r.comparison["extra_failures"], 1)
        self.assertEqual([v["suite"]["passed"] for v in r.versions], [2, 3])
        self.assertTrue(r.contributions[0]["resolved"])
        self.assertFalse(r.contributions[1]["resolved"])
        self.assertTrue(verify_record(r.to_dict())["reproduced"])

    def test_retry_cap_preserves_failed_last_candidate(self):
        m = ControlledModel()
        m.patch = FIB.draft_code
        r = self.run_fake(m, strict=True)
        self.assertEqual((r.status, r.fix_rounds, len(r.calls)), ("failed", 2, 6))
        self.assertFalse(r.tests_passed)
        self.assertIn("unchanged", m.requests[-1][1])
        self.assertTrue(any("limit" in e.message for e in r.events))
        self.assertTrue(all(v["code"] == FIB.draft_code for v in r.versions))

    def test_strict_invalid_json_does_not_borrow_demo(self):
        m = ControlledModel()
        m.edges = "incomplete"
        r = self.run_fake(m, strict=True)
        self.assertEqual((r.status, r.mode), ("error", "stopped"))
        self.assertFalse(r.fallback_occurred)
        self.assertNotIn("fixture", r.sources.values())

    def test_partial_fallback_is_mixed(self):
        m = ControlledModel()
        m.edges = "incomplete"
        r = self.run_fake(m)
        self.assertEqual((r.mode, r.sources["edges"]), ("mixed", "fixture"))
        self.assertEqual(r.sources["draft"], "model")
        self.assertIn("FALLBACK", r.report_markdown)

    def test_invalid_program_is_never_rerouted_to_native_python(self):
        m = ControlledModel()
        m.code = "def wrong(n):\n    return n"
        r = self.run_fake(m)
        self.assertEqual(r.status, "error")
        self.assertFalse(r.tests_passed)
        self.assertFalse(r.versions)

    def test_overlapping_runs_have_isolated_ordered_event_sinks(self):
        crew = AgentCrew(mode="demo")

        def one(task):
            sink = Queue()
            r = crew.run(task, sink=sink)
            events = [sink.get_nowait() for _ in r.events]
            self.assertTrue(sink.empty())
            self.assertEqual(events, r.to_dict()["events"])
            self.assertEqual(list(range(1, len(events) + 1)), [e["seq"] for e in events])
            self.assertIn(task, r.final_code)
            return r.status

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(one, ["fibonacci", "is_prime"])), ["passed", "passed"])

    def test_provider_errors_redacted_and_circuit_opens(self):
        m = ControlledModel()
        with patch.object(m, "chat", side_effect=RuntimeError("private-canary")) as chat:
            r = self.run_fake(m)
        self.assertEqual(chat.call_count, 1)
        self.assertEqual((r.mode, r.status), ("demo", "passed"))
        self.assertNotIn("private-canary", json.dumps(r.to_dict()))
        self.assertTrue(r.fallback_occurred)

    def test_strict_live_stops_on_deadline(self):
        m = ControlledModel()

        def late(*args, **kw):
            time.sleep(0.4)
            return "too late"

        with patch.object(m, "chat", side_effect=late):
            r = self.run_fake(m, strict=True, call_timeout=0.02)
        self.assertEqual(r.mode, "stopped")
        self.assertIn("deadline", r.error)
        self.assertFalse(r.calls[0]["response"])

    def test_strict_without_a_configured_model(self):
        with patch.dict(os.environ, {}, clear=True):
            r = AgentCrew(strict=True).run("fibonacci")
        self.assertEqual((r.status, r.mode), ("error", "stopped"))
        self.assertFalse(r.calls)

    def test_inspect_is_local_and_does_not_replace_the_draft(self):
        model = ControlledModel()
        r = AgentCrew(llm=model, mode="live").run("fibonacci", draft=FIB.draft_code)
        self.assertEqual((r.status, r.mode, r.fix_rounds), ("failed", "inspect", 0))
        self.assertEqual(r.final_code, FIB.draft_code)
        self.assertFalse(model.requests)
        self.assertEqual(r.versions[0]["suite"]["engine"], "Bounded AST")

    def test_external_miss_does_not_drive_patch(self):
        r = AgentCrew(mode="demo", enable_coder_b=False).run("fibonacci")
        self.assertTrue(r.tests_passed)
        self.assertEqual((r.status, r.fix_rounds), ("missed", 0))
        self.assertTrue(verify_record(r.to_dict())["reproduced"])

    def test_hints_work_with_unrelated_names(self):
        hints = repair_hints(
            "def reject(v):\n    xs=set()\n    if v not in xs:\n        xs.add(v.strip())"
        )
        self.assertEqual(len(hints), 1)
        self.assertIn("v.strip()", hints[0])
        self.assertEqual(repair_hints(EVENT.final_code), [])


class Guardrails(TestCase):
    def test_ambiguous_unknown_and_chinese_routes(self):
        for task in ("fibonacci factorial", "merge sort", "unknown"):
            with self.assertRaises(ValueError):
                resolve(task)
        self.assertEqual(resolve("签到").function_name, "clean_checkins")

    def test_unsafe_or_inconsistent_probe_data_stops(self):
        for raw in (
            [],
            [{"expr": "unknown(0)"}],
            [{"input": 101}],
            [{"input": 1, "expected_repr": "True"}],
            [{"input": False, "raises": "ValueError"}],
            [{"input": 1}, {"input": 1}],
            [{"input": -1, "expr": "fibonacci(-1)"}],
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_model_cases(json.dumps(raw), FIB, False)
        with self.assertRaises(ValueError):
            parse_model_cases('[{"input":0,"input":3}]', FIB, False)
        with self.assertRaises(ValueError):
            parse_model_cases('[{"expr":"fizzbuzz(0)[0]"}]', SPECS["fizzbuzz"], False)
        with self.assertRaises(ValueError):
            parse_model_cases('[{"input":"\\ud800"}]', FIB, False)

    def test_normalized_ids_and_duplicate_calls_rejected(self):
        edge = [
            {"id": "bad-one", "input": 0, "finding": "risk"},
            {"id": "Bad_One", "input": 1, "finding": "collision"},
        ]
        with self.assertRaises(ValueError):
            parse_model_cases(json.dumps(edge), FIB, True)

    def test_local_schema_only_requests_inputs(self):
        fields = case_schema(FIB, True)["properties"]["cases"]["items"]
        self.assertEqual(set(fields["required"]), {"id", "finding", "input"})
        self.assertFalse(fields["additionalProperties"])
        with patch.dict(
            os.environ, {"AGENTCREW_LOCAL": "1", "AGENTCREW_API_BASE": "https://example.invalid/v1"}
        ):
            with self.assertRaises(ValueError):
                _ = LLMBackend().endpoint

    def test_types_are_not_coerced(self):
        self.assertFalse(equal({"word": True}, {"word": 1}))
        self.assertFalse(equal([1], [1.0]))

    def test_semantics_preserve_in_place_list_operations(self):
        m = Machine(check_tree("def f(x):\n    y=x\n    x += [2]\n    return y", "f"))
        self.assertEqual(m.run([1]), [1, 2])

    def test_invalid_structure_and_unbounded_work(self):
        for code in (
            "def f(x):\n    return 1\n    break",
            "def f(x):\n    import math\n    return 1",
            "def f(x: unknown) -> int:\n    return 1",
            "def f(x):\n    return f(x)",
            "def f(x):\n    return x.unsupported()",
            "def f(x):\n    while True:\n        pass",
            "def f(x):\n    return 'a' * 600",
            "def f(x):\n    return list(range(800))",
            "def f(x):\n    return 2 ** 50",
        ):
            with self.subTest(code=code), self.assertRaises(Unsupported):
                Machine(check_tree(code, "f")).run(1)

    def test_executor_and_cpython_agree_on_shipped_functions(self):
        def outcome(fn, value):
            try:
                return ("value", fn(deepcopy(value)))
            except (TypeError, ValueError) as exc:
                return ("exception", type(exc).__name__)

        for spec in SPECS.values():
            cases = [*spec.tests, *(e.to_test_case() for e in spec.edge_findings), *spec.validation]
            for code in (spec.draft_code, spec.final_code):
                native, _ = implementation(spec, code, True)
                bounded, _ = implementation(spec, code, False)
                for row in manifest(spec, cases):
                    with self.subTest(case=row["expr"], key=spec.function_name):
                        self.assertTrue(
                            equal(outcome(native, row["arg"]), outcome(bounded, row["arg"]))
                        )

    def test_worker_contract_rejects_missing_and_false_results(self):
        tests = [{"name": "test_x"}]
        row = {"name": "test_x", "status": "pass", "actual": "1"}
        correct = {"count": 1, "rows": [row], "failures": [], "engine": "Bounded AST"}
        self.assertTrue(verify(correct, tests)["ok"])
        for invalid in (
            {"count": True},
            {"rows": []},
            {"rows": [row, row]},
            {"failures": ["test_x"]},
            {"engine": "other"},
            {"rows": [dict(row, origin="bogus")]},
        ):
            with self.subTest(change=invalid), self.assertRaises(RunnerError):
                verify({**correct, **invalid}, tests)

    def test_worker_environment_and_missing_results(self):
        with (
            patch.dict(os.environ, {"AGENTCREW_API_KEY": "canary"}),
            patch("subprocess.run") as proc,
        ):
            proc.return_value.returncode = 1
            with self.assertRaises(RunnerError):
                run_suite(FIB.draft_code, FIB, manifest(FIB, FIB.tests))
        self.assertNotIn("AGENTCREW_API_KEY", proc.call_args.kwargs["env"])
        self.assertIn("-I", proc.call_args.args[0])

    def test_max_length_id_inputs_with_escapes(self):
        for items in [["\t" * 48] * 24, [str(i) + "\U000e0001" * 46 for i in range(24)]]:
            result = challenge(
                {"key": EVENT.function_name, "input": items, "revisions": [EVENT.final_code]}
            )
            self.assertEqual(result["rows"][0]["status"], "pass")
        with self.assertRaises(ValueError):
            challenge(
                {"key": EVENT.function_name, "input": ["X" * 49], "revisions": [EVENT.final_code]}
            )

    def test_custom_challenge_checks_user_input_on_both_revisions(self):
        data = challenge(
            {
                "key": EVENT.function_name,
                "input": ["Ada", "aDa", " "],
                "revisions": [EVENT.draft_code, EVENT.final_code],
            }
        )
        self.assertEqual([x["status"] for x in data["rows"]], ["fail", "pass"])
        with self.assertRaises(ValueError):
            challenge({"key": EVENT.function_name, "input": [1], "revisions": [EVENT.final_code]})
