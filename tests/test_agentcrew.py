import json
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentcrew.core import AgentCrew, LLMBackend, mock_spec_for, review_code, run_tests


class TestMockSpecs(unittest.TestCase):
    def test_keyword_routing(self):
        self.assertEqual(mock_spec_for("write fibonacci").function_name, "fibonacci")
        self.assertEqual(mock_spec_for("FizzBuzz please").function_name, "fizzbuzz")
        self.assertEqual(mock_spec_for("palindrome?").function_name, "is_palindrome")
        self.assertEqual(mock_spec_for("something else").function_name, "word_count")

    def test_draft_really_fails_and_final_really_passes(self):
        for task in ["fibonacci", "fizzbuzz", "palindrome", "prime", "factorial", "word count"]:
            spec = mock_spec_for(task)
            draft_ok, _ = run_tests(spec.draft_code, spec)
            final_ok, out = run_tests(spec.final_code, spec)
            self.assertFalse(draft_ok, f"{task}: draft should fail tests")
            self.assertTrue(final_ok, f"{task}: final should pass\n{out}")


class TestReviewer(unittest.TestCase):
    def test_flags_missing_docstring_and_annotations(self):
        findings = review_code("def f(x):\n    return x\n")
        self.assertTrue(any("docstring" in f for f in findings))
        self.assertTrue(any("annotation" in f for f in findings))

    def test_flags_eval(self):
        findings = review_code('def f(x: str) -> int:\n    """Doc."""\n    return eval(x)\n')
        self.assertTrue(any("eval" in f for f in findings))

    def test_clean_code_passes(self):
        spec = mock_spec_for("fibonacci")
        self.assertIn("no issues", review_code(spec.final_code)[0])


class TestCrewPipeline(unittest.TestCase):
    def test_end_to_end_fix_loop(self):
        result = AgentCrew(mode="demo").run("Write a fibonacci function")
        self.assertTrue(result.tests_passed)
        self.assertEqual(result.fix_rounds, 1)
        agents = {e.agent for e in result.events}
        self.assertEqual(agents, {"Planner", "Coder-A", "Coder-B", "Reviewer", "Tester", "Merger"})
        kinds = [e.kind for e in result.events]
        self.assertLess(kinds.index("plan"), kinds.index("test"))
        self.assertLess(kinds.index("test"), kinds.index("fix"))
        self.assertIn("def fibonacci", result.final_code)
        self.assertIn("OK", result.test_output)
        json.dumps(result.to_dict())  # must be JSON-serialisable for the UI

    def test_report_contains_evidence(self):
        result = AgentCrew(mode="demo").run("Build a fizzbuzz generator")
        self.assertIn("Crew Report", result.report_markdown)
        self.assertIn("FizzBuzz", result.report_markdown)


class TestLLMBackend(unittest.TestCase):
    def test_disabled_without_key(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(LLMBackend().enabled)

    def test_payload_shape(self):
        with patch.dict(
            os.environ, {"AGENTCREW_API_KEY": "sk-test", "AGENTCREW_MODEL": "demo-model"}
        ):
            backend = LLMBackend()
            self.assertTrue(backend.enabled)
            payload = backend.build_payload("sys", "hi")
            self.assertEqual(payload["model"], "demo-model")
            self.assertEqual(payload["messages"][0]["role"], "system")
            self.assertEqual(payload["messages"][1]["content"], "hi")


class TestCoderBFeedbackChain(unittest.TestCase):
    """P0-1: Coder-B findings must change Tester behaviour observably."""

    def test_ablation_without_coder_b_changes_suite_and_outcome(self):
        with_b = AgentCrew(mode="demo").run("Write a fibonacci function")
        without_b = AgentCrew(mode="demo", enable_coder_b=False).run("Write a fibonacci function")
        # Suite shrinks and loses exactly the Coder-B-driven tests.
        self.assertLess(len(without_b.generated_tests), len(with_b.generated_tests))
        self.assertTrue(any(t["origin"].startswith("coder-b:") for t in with_b.generated_tests))
        self.assertFalse(any(t["origin"].startswith("coder-b:") for t in without_b.generated_tests))
        # Outcome differs: with B the edge bug is caught and fixed;
        # without B the draft sails through with no fix round.
        self.assertEqual(with_b.fix_rounds, 1)
        self.assertEqual(without_b.fix_rounds, 0)
        self.assertNotIn("ValueError", without_b.final_code)
        self.assertIn("ValueError", with_b.final_code)

    def test_generated_tests_trace_back_to_findings(self):
        result = AgentCrew(mode="demo").run("Write a fibonacci function")
        b_tests = [t for t in result.generated_tests if t["origin"].startswith("coder-b:")]
        self.assertEqual(len(b_tests), len(result.coder_b_findings))
        for t in b_tests:
            self.assertTrue(t["source_finding"])
            self.assertIn(t["source_finding"], result.report_markdown)
            self.assertIn(t["name"], result.test_output)
        # Failure report quoted the finding verbatim to Coder-A.
        details = "\n".join(e.detail for e in result.events)
        self.assertIn("negative input must raise ValueError", details)

    def test_baseline_alone_does_not_cover_edge_cases(self):
        spec = mock_spec_for("fibonacci")
        baseline_ok, _ = run_tests(spec.draft_code, spec, include_coder_b=False)
        full_ok, _ = run_tests(spec.draft_code, spec)
        self.assertTrue(baseline_ok)  # draft passes baseline...
        self.assertFalse(full_ok)  # ...but Coder-B tests catch it


class _FakeLLM(LLMBackend):
    """In-memory Live backend; never touches the network."""

    def __init__(self, fail=False):
        self.api_key = "sk-fake"
        self.base = "https://example.invalid/v1"
        self.model = "fake-model"
        self.fail = fail
        self.calls = []

    def chat(self, system, user, timeout=60):
        self.calls.append(system)
        if self.fail:
            raise RuntimeError("connection refused (fake)")
        if "Planner" in system:
            return "1. implement\n2. edge cases\n3. test"
        if system.startswith("You are Coder-B"):
            return json.dumps(
                [
                    {
                        "id": "fib-negative",
                        "finding": "negative input must raise ValueError",
                        "expr": "fibonacci(-2)",
                        "expected_repr": "",
                        "raises": "ValueError",
                    }
                ]
            )
        if system.startswith("You are the Tester"):
            return json.dumps([{"expr": "fibonacci(10)", "expected_repr": "55", "raises": ""}])
        # Coder-A: correct code first time — Live must not inject a bug.
        return mock_spec_for("fibonacci").final_code


class TestDemoLiveModes(unittest.TestCase):
    """P0-2: explicit Demo/Live labelling and visible fallback."""

    def test_demo_mode_labelled_and_never_calls_model(self):
        fake = _FakeLLM()
        result = AgentCrew(llm=fake, mode="demo").run("fibonacci")
        self.assertEqual(result.mode, "demo")
        self.assertEqual(fake.calls, [])
        self.assertIn("DEMO MODE (simulated)", result.report_markdown)
        self.assertTrue(any("DEMO MODE" in e.message for e in result.events))
        self.assertFalse(result.fallback_occurred)

    def test_live_mode_correct_code_passes_with_zero_fix_rounds(self):
        fake = _FakeLLM()
        result = AgentCrew(llm=fake, mode="live").run("Write a fibonacci function")
        self.assertEqual(result.mode, "live")
        self.assertTrue(result.tests_passed)
        self.assertEqual(result.fix_rounds, 0)  # no bug was injected
        self.assertFalse(result.fallback_occurred)
        self.assertIn("LIVE MODE", result.report_markdown)
        self.assertEqual(
            [tc["expr"] for tc in result.generated_tests], ["fibonacci(10)", "fibonacci(-2)"]
        )
        # Coder-B finding came from the model and became a test.
        self.assertTrue(any(t["origin"] == "coder-b:fib-negative" for t in result.generated_tests))

    def test_live_failure_falls_back_visibly(self):
        fake = _FakeLLM(fail=True)
        result = AgentCrew(llm=fake, mode="live").run("Write a fibonacci function")
        self.assertTrue(result.fallback_occurred)
        self.assertTrue(result.fallback_reasons)
        self.assertTrue(any(e.kind == "fallback" for e in result.events))
        self.assertIn("FALLBACK OCCURRED", result.report_markdown)
        self.assertTrue(result.tests_passed)  # demo fallback still works

    def test_live_without_key_falls_back_visibly(self):
        with patch.dict(os.environ, {}, clear=True):
            result = AgentCrew(mode="live").run("fibonacci")
        self.assertEqual(result.requested_mode, "live")
        self.assertEqual(result.mode, "demo")
        self.assertTrue(result.fallback_occurred)
        self.assertIn("FALLBACK", result.report_markdown)

    def test_default_mode_is_demo_without_key(self):
        with patch.dict(os.environ, {}, clear=True):
            result = AgentCrew().run("fibonacci")
        self.assertEqual(result.mode, "demo")
        self.assertEqual(result.backend, "mock")


if __name__ == "__main__":
    unittest.main()
