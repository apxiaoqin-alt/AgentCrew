"""Custom function review with an explicit public/private split."""

from __future__ import annotations

import json
import threading
from copy import deepcopy
from unittest import TestCase

from agentcrew import rebuild
from agentcrew.subset import Unsupported


def ticket():
    return dict(
        name="queue_for",
        kind="integer",
        brief="Return True from thirty minutes onward.",
        bounds=[0, 100],
        reference="def queue_for(t):\n    # private_source\n    return t >= 30\n",
        examples=[6, 37, 84],
    )


class Local:
    local = True
    model = "fixture-local"
    structured = True
    endpoint = "127.0.0.1"

    def __init__(self):
        self.history = []
        self.barrier = threading.Barrier(2)
        self.draft = "def queue_for(t):\n    return t>30"
        self.final = "def queue_for(t):\n    return t>=30"
        self.cases = dict(
            cases=[dict(id=f"point_{v}", finding=f"Check {v}", input=v) for v in (0, 30, 34)]
        )

    def chat(self, system, user, *, timeout, schema):
        self.history.append((system, user, schema))
        if system.startswith("You selected"):
            return json.dumps(dict(diagnosis="Wrong comparison.", plan="Keep the exact boundary."))
        if system.startswith("Implement") or schema is not None:
            self.barrier.wait(timeout=2)
            return json.dumps(self.cases) if schema is not None else self.draft
        if system.startswith("You chose"):
            return "Keep the exact boundary."
        return self.final if "Keep the exact boundary." in user else self.draft


class Rebuild(TestCase):
    def test_two_blind_prompts_late_review_and_frozen_examples(self):
        client = Local()
        original = ticket()
        result = rebuild.generate(original, client)
        self.assertEqual(original, ticket())
        self.assertEqual(len(client.history), 5)
        self.assertEqual(
            [c["role"] for c in result["calls"]],
            ["Coder-A", "Coder-B", "Coder-A", "Coder-B review", "Coder-A"],
        )
        self.assertEqual(client.history[0][1], client.history[1][1])
        self.assertNotIn("def queue_for", client.history[0][1])
        for system, user, _ in client.history:
            self.assertNotIn("private_source", system + user)
            self.assertNotIn("37", user)
            self.assertNotIn("84", user)
        self.assertNotIn("Keep the exact boundary", client.history[2][1])
        self.assertIn("Keep the exact boundary", client.history[4][1])
        self.assertIn("Check 30", client.history[3][1])
        self.assertNotIn("Check 34", client.history[3][1])
        self.assertEqual([v["passed"] for v in result["versions"]], [2, 2, 3])
        self.assertEqual(result["status"], "passed")
        self.assertIn("def test_check_09", rebuild.tests(result))
        self.assertEqual(rebuild.verify(result), result)

    def test_private_failure_does_not_trigger_a_repair(self):
        client = Local()
        client.draft = "def queue_for(t):\n    return 30 <= t <= 50"
        result = rebuild.generate(ticket(), client)
        self.assertEqual(result["status"], "missed")
        self.assertEqual(len(client.history), 2)
        self.assertEqual(result["versions"][0]["passed"], 3)
        self.assertFalse(result["private"][-1]["match"])
        self.assertEqual(result["overlap"], 0)

    def test_control_and_overlap(self):
        client = Local()
        data = ticket()
        data["examples"] = [30, 37, 84]
        result = rebuild.generate(data, client, guided=False)
        self.assertEqual(len(client.history), 4)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["overlap"], 1)
        self.assertEqual(rebuild.verify(result), result)

    def test_timing_branch_code_and_outcome_are_reconstructed(self):
        client = Local()
        client.draft = client.final
        result = rebuild.generate(ticket(), client)
        for field, val in [
            ("role", "Planner"),
            ("start_ms", -1),
            ("reply", "def queue_for(t):\n    return False"),
            ("prompt_sha256", "changed"),
        ]:
            data = deepcopy(result)
            data["calls"][0][field] = val
            with self.subTest(field=field), self.assertRaises(ValueError):
                rebuild.verify(data)
        result["private"][0]["match"] = False
        with self.assertRaises(ValueError):
            rebuild.verify(result)

    def test_reject_malformed_batches_wrong_kinds_and_out_of_domain_probes(self):
        client = Local()
        for value in (101, -1, "str", True, 1.0, 30):
            client.cases["cases"][0]["input"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                rebuild.generate(ticket(), client)
        for change in (
            {"examples": [-1]},
            {"bounds": [0, 1]},
            {"bounds": [0, 10001]},
            {"bounds": [False, 99]},
            {"name": "not-python"},
            {"examples": [34, 34]},
            {"examples": [30.0]},
            {"kind": "text", "bounds": [1, 3]},
            {"reference": "def wrong(n):\n    return 1"},
        ):
            with self.subTest(change=change), self.assertRaises((ValueError, Unsupported)):
                rebuild.check_request(dict(ticket(), **change))

    def test_editor_checks_arguments_again_under_the_public_contract(self):
        edit = dict(request=ticket(), candidate=Local().draft, inputs=[0, 30, 34])
        result = rebuild.try_edit(edit)
        self.assertEqual(result["differences"], 1)
        self.assertEqual(len(result["rows"]), 6)
        self.assertEqual(rebuild.try_edit(dict(edit, candidate=Local().final))["differences"], 0)
        for change in (
            {"inputs": [-1, 2, 3]},
            {"inputs": [0, 0, 0]},
            {"inputs": [True, 0, 1]},
            {"inputs": list(range(9))},
            {"inputs": [30, 31]},
            {"candidate": "def bad(t): return 1"},
        ):
            with self.subTest(change=change), self.assertRaises((ValueError, Unsupported)):
                rebuild.try_edit(dict(edit, **change))

    def test_hosts_and_configuration_rejected_before_generation(self):
        for name, value in [
            ("local", False),
            ("structured", False),
            ("endpoint", "remote.invalid"),
        ]:
            client = Local()
            setattr(client, name, value)
            with self.assertRaises(ValueError):
                rebuild.generate(ticket(), client)
            self.assertFalse(client.history)

    def test_failed_generation_is_explicit_and_redacted(self):
        client = Local()

        def failed(*args, **kw):
            raise RuntimeError("sensitive transport detail")

        client.chat = failed
        with self.assertRaisesRegex(ValueError, "No fallback") as exc:
            rebuild.generate(ticket(), client)
        self.assertNotIn("sensitive", str(exc.exception))

    def test_neighbors_are_bound_to_b_and_cannot_cross_the_domain(self):
        def rows(values):
            return [dict(arg=x, seed=i, origin=f"coder-b:{i}") for i, x in enumerate(values)]

        near = rebuild._neighbors(ticket(), rows([0, 1, 100]))
        self.assertEqual([(r["seed"], r["arg"]) for r in near], [(1, 2), (2, 99)])
        near = rebuild._neighbors({}, rows(["", "az", "ab"]))
        self.assertEqual([r["arg"] for r in near], ["a"])
        near = rebuild._neighbors({}, rows([[0, 1, 2], [0, 1], []]))
        self.assertEqual([r["arg"] for r in near], [[0]])

    def test_adjacent_disagreement_counts_when_all_originals_match(self):
        local = Local()
        local.draft = local.final = "def queue_for(t):\n    return t >= 30 and t != 31"
        result = rebuild.generate(ticket(), local)
        self.assertEqual([v["passed"] for v in result["versions"]], [3, 3, 3])
        self.assertTrue(all(r["match"] for r in result["private"]))
        self.assertEqual(result["status"], "failed")
        self.assertIn("31", local.history[2][1])
        self.assertIn("coder-b:point_30", local.history[2][1])
        self.assertEqual(rebuild.verify(result), result)

    def test_a_reduced_counterexample_remains_a_release_gate(self):
        client = Local()
        # The final patch gets the original tests and adjacent tests right.
        # It still fails a length-one counterexample derived without a private example.
        client.draft = "def width(s):\n    return 0"
        client.final = "def width(s):\n    return len(s) if len(s) >= 2 else 0"
        for item, value in zip(client.cases["cases"], ["abcde", "pqrst", "letters"], strict=True):
            item["input"] = value
        req = dict(
            name="width",
            kind="text",
            brief="Return the text length.",
            reference="def width(s):\n    return len(s)",
            examples=["private"],
        )
        result = rebuild.generate(req, client)
        self.assertEqual(result["versions"][-1]["passed"], 3)
        self.assertTrue(all(r["match"] for r in result["versions"][-1]["neighbors"]))
        self.assertEqual([len(r["arg"]) for r in result["diagnostics"]["before"]], [1, 2])
        self.assertEqual([r["match"] for r in result["diagnostics"]["final"]], [False, True])
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["overlap"], 0)
        self.assertNotIn("private", client.history[-1][1])
        self.assertEqual(rebuild.verify(result), result)
        result["diagnostics"]["final"][0]["match"] = True
        with self.assertRaises(ValueError):
            rebuild.verify(result)

    def test_review_contract_and_transport_deadline(self):
        client = Local()
        orig = client.chat

        def malformed(system, user, **kw):
            if system.startswith("You selected"):
                return '{"diagnosis":"one","plan":"ok","plan":"duplicate"}'
            return orig(system, user, **kw)

        client.chat = malformed
        with self.assertRaisesRegex(ValueError, "Repeated JSON property"):
            rebuild.generate(ticket(), client)
        with self.assertRaises(ValueError):
            rebuild.generate(ticket(), Local(), timeout=0)

    def test_historical_samples_include_both_early_stops(self):
        verified, stopped = 0, 0
        for f in (rebuild.DIRECTORY / "history").glob("*/*.json"):
            data = rebuild._load(f)
            if "failed" in data:
                self.assertEqual(f.parent.name, "pilot")
                self.assertTrue(data["initial_replies"])
                stopped += 1
                continue
            with self.subTest(record=f):
                self.assertEqual(rebuild.verify(data), data)
            verified += 1
        self.assertEqual((verified, stopped), (10, 2))

    def test_handoff_contains_only_the_public_request_and_agent_checks(self):
        data = rebuild.generate(ticket(), Local())
        packet = rebuild.handoff(data)
        public = json.loads(packet)
        self.assertNotIn("private_source", packet)
        self.assertEqual([c["input"] for c in public["checks"]], [0, 30, 34, 1, 31, 35])
        self.assertFalse(any(c["input"] in ticket()["examples"] for c in public["checks"]))
        self.assertEqual(public["candidate"], data["versions"][-1]["code"])

    def test_later_edits_are_separate_from_failed_model_results(self):
        for label, total in [("recent", 11), ("minutes", 12), ("dispatch", 14)]:
            record = rebuild.sample(label)
            before = deepcopy(record)
            result = rebuild.check_revision(record, rebuild.followup(label))
            self.assertEqual(result["original_agent_status"], "failed")
            self.assertEqual(result["matched"], total)
            self.assertEqual(result["total"], total)
            self.assertEqual(record, before)
        self.assertIsNone(rebuild.followup("path"))

    def test_each_bundled_sample_reproduces(self):
        for name in rebuild.SAMPLES:
            with self.subTest(sample=name):
                data = rebuild.sample(name)
                self.assertEqual(rebuild.verify(data), data)
                self.assertEqual(len(data["versions"][0]["rows"]), 3)
                self.assertIn("class Regressions", rebuild.tests(data))
