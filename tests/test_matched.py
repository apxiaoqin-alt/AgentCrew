"""Matched controls use one prompt, one batch per condition and no replacement attempts."""

from __future__ import annotations

import io
import json
import os
from contextlib import redirect_stdout
from unittest import TestCase
from unittest.mock import MagicMock, patch

from agentcrew import collect_matched as collect
from agentcrew import matched
from agentcrew import matched_protocol as protocol
from agentcrew.backend import LLMBackend, case_schema, probes_request
from agentcrew.bundled import fingerprint
from agentcrew.evidence import digest, repair_hints
from agentcrew.replication import SEEDS, TASKS
from agentcrew.runner import RunnerError
from agentcrew.tasks import SPECS


def batch(*values):
    return json.dumps({"cases": [{"input": v} for v in values]})


class Controls(TestCase):
    def test_fixed_population_and_same_request_except_for_the_source(self):
        plan = protocol.protocol()
        self.assertEqual(
            [(p["seed"], p["task"]) for p in plan["pairs"]],
            [(seed, task) for seed in SEEDS for task in TASKS],
        )
        self.assertEqual(len(plan["pairs"]), 21)
        for i, solo, crew in protocol.sources():
            row = plan["pairs"][i]
            spec = SPECS[row["task"]]
            first = solo["generated_tests"][:3]
            draft = solo["versions"][0]["code"]
            self.assertEqual(row["pair"], i + 1)
            self.assertEqual(row["order"], ["blind", "visible"] if i % 2 else ["visible", "blind"])
            self.assertEqual(row["draft_sha256"], digest(draft))
            self.assertEqual(row["solo_record"], fingerprint(solo))
            self.assertEqual(row["crew_record"], fingerprint(crew))
            self.assertEqual(row["first"], [t["arg"] for t in first])
            system, blind = protocol.question(spec, first)
            visible = protocol.question(spec, first, draft)
            self.assertNotIn(draft, blind)
            self.assertEqual(json.loads(blind.split("Previous inputs\n")[1]), row["first"])
            self.assertEqual(visible, (system, blind + "\nCurrent function\n" + draft))
            self.assertEqual(row["prompt_sha256"]["blind"], fingerprint((system, blind)))
            self.assertEqual(row["prompt_sha256"]["visible"], fingerprint(visible))
            schema = case_schema(spec, False)
            self.assertEqual(row["schema_sha256"], fingerprint(schema))
            client = protocol.client_for(row["seed"])
            payload = client.build_payload(system, blind)
            for key in ("temperature", "model", "max_tokens"):
                self.assertEqual(payload[key], plan[key])

    def test_structured_probe_boundaries_are_also_described_in_the_instructions(self):
        cases = [
            ("fibonacci", [-100, 100, "a" * 32], [1.0, 101, -101, None, "a" * 33], "32 characters"),
            (
                "clean_checkins",
                [[], [" "], ["a" * 16] * 6],
                [[""] * 7, ["a" * 17]],
                "0 to 6 strings",
            ),
            ("word_count", ["", "a", "z" * 80], ["z" * 81], "80 characters"),
        ]
        for key, valid, invalid, statement in cases:
            spec = SPECS[key]
            for text in [
                protocol.question(spec, [dict(arg=x) for x in valid])[0],
                *(
                    probes_request(spec, "Plan", edge=edge, structured=True)[0]
                    for edge in (True, False)
                ),
            ]:
                self.assertIn(statement, text)
                self.assertNotIn("float", text)
                self.assertNotIn("24 short strings", text)
                if key == "clean_checkins":
                    self.assertIn("16 characters", text)
            self.assertEqual([t["arg"] for t in protocol.make_tests(spec, batch(*valid))], valid)
            for value in invalid:
                with self.subTest(task=key, value=value), self.assertRaises(ValueError):
                    protocol.make_tests(spec, batch(valid[0], valid[1], value))

    def test_repeat_slots_include_earlier_slots_and_preserve_boolean_identity(self):
        rows = protocol.make_tests(SPECS["fibonacci"], batch(True, True, 1))
        self.assertEqual(len({r["name"] for r in rows}), 3)
        self.assertEqual([r["raises"] for r in rows], ["TypeError", "TypeError", ""])
        displayed = matched.annotate(
            [dict(arg=1, index=None)], [dict(r, status="pass") for r in rows]
        )
        self.assertEqual([t["repeat"] for t in displayed], [False, True, True])

    def test_no_extra_predictions_partial_batch_or_duplicate_json_properties(self):
        for answer in [
            batch(1, 2),
            batch(1, 2, 3, 4),
            '{"cases":[{"input":1,"input":2},{"input":3},{"input":4}]}',
            '{"cases":[{"input":1,"expected_repr":"1"},{"input":2},{"input":3}]}',
        ]:
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                protocol.make_tests(SPECS["fibonacci"], answer)

    def test_local_collection_requires_exact_configuration_before_any_file_or_request(self):
        settings = dict(
            AGENTCREW_LOCAL="1",
            AGENTCREW_API_BASE="http://127.0.0.1:8080/v1",
            AGENTCREW_SCHEMA="1",
            AGENTCREW_MODEL=protocol.MODEL,
        )
        folder = MagicMock()
        with patch.object(LLMBackend, "chat") as ask, patch.dict(os.environ, settings):
            self.assertEqual(collect.local_client(59).seed, 59)
            for key, value in [
                ("AGENTCREW_LOCAL", "0"),
                ("AGENTCREW_SCHEMA", "0"),
                ("AGENTCREW_MODEL", "different"),
                ("AGENTCREW_API_BASE", "https://example.invalid/v1"),
            ]:
                with patch.dict(os.environ, {key: value}), self.assertRaises(ValueError):
                    collect.collect(folder)
            folder.mkdir.assert_not_called()
            ask.assert_not_called()


class Collection(TestCase):
    @classmethod
    def setUpClass(cls):
        # A small offline fixture: first two tasks plus the own-input/external overlap on factorial.
        original = list(protocol.sources())
        subset = [(i, *original[index][1:]) for i, index in enumerate((0, 1, 5))]
        checkins = subset[0][1]
        draft = checkins["versions"][0]["code"]
        fixes = draft.replace("trimmed not in seen", "trimmed.casefold() not in seen")
        answers = [
            TimeoutError("private provider text"),
            batch(*(r["arg"] for r in checkins["generated_tests"][:3])),
            batch(True, True, 1),
            batch(0, 1, 10),
            batch(1, 2),
            "unparseable",
            "invalid patch",
            "def fibonacci(n):\n    return len('a' * 10000)",
            draft,
            fixes,
        ]
        # Keep the progress ledger in memory. No network, file creation or model configuration.
        folder = MagicMock()
        with (
            patch.object(protocol, "sources", return_value=subset),
            patch.object(collect, "sources", return_value=subset),
            patch.object(matched, "sources", return_value=subset),
            patch.object(collect, "local_client", side_effect=protocol.client_for),
            patch.object(collect, "save") as save,
            patch.object(LLMBackend, "chat", autospec=True, side_effect=answers) as chat,
            redirect_stdout(io.StringIO()),
        ):
            collect.collect(folder)
            folder.mkdir.assert_called_once_with(parents=True, exist_ok=False)
            cls.plan, cls.data = [call.args[1] for call in save.call_args_list]
            cls.requests = chat.call_args_list
            cls.draft = draft
            with patch.object(LLMBackend, "chat", side_effect=AssertionError) as forbidden:
                cls.result = matched.analyze(cls.plan, cls.data)
                forbidden.assert_not_called()

    def test_no_retry_and_all_selection_calls_precede_repair_calls(self):
        data, plan = self.data, self.plan
        self.assertEqual(plan["retries"], 0)
        self.assertEqual(len(self.requests), len(data["calls"]))
        self.assertNotIn("private provider text", json.dumps(data))
        self.assertEqual(
            [(c["stage"], c["pair"], c["arm"]) for c in data["calls"]],
            [
                ("select", 1, "visible"),
                ("select", 1, "blind"),
                ("select", 2, "blind"),
                ("select", 2, "visible"),
                ("select", 3, "visible"),
                ("select", 3, "blind"),
                ("patch", 1, "blind"),
                ("patch", 2, "blind"),
                ("diagnose", 1, "plain"),
                ("diagnose", 1, "hint"),
            ],
        )
        for request, saved in zip(self.requests, data["calls"], strict=True):
            model, system, user = request.args
            self.assertEqual(model.seed, plan["pairs"][saved["pair"] - 1]["seed"])
            self.assertEqual(request.kwargs["timeout"], plan["timeout_s"])
            self.assertEqual(
                saved["request_sha256"],
                protocol.request_id(model, (system, user), request.kwargs["schema"]),
            )

    def test_diagnosis_only_adds_the_hint_to_the_same_failures(self):
        plain, hinted = self.requests[-2:]
        self.assertEqual(plain.args[1], hinted.args[1])
        self.assertEqual(
            hinted.args[2],
            plain.args[2]
            + "\nReviewer diagnosis to check against the failure:\n"
            + "\n".join(repair_hints(self.draft)),
        )
        self.assertNotIn("coder-b:", plain.args[2])
        self.assertNotIn("test_external", plain.args[2])
        self.assertNotIn("test_shared_0 ", plain.args[2])
        self.assertIn("test_shared_1 ", plain.args[2])
        self.assertIn("test_shared_8 ", plain.args[2])
        for call in self.requests[6:8]:
            self.assertNotIn("Reviewer diagnosis to check", call.args[2])
            self.assertNotIn("test_external", call.args[2])
        result = self.result
        self.assertEqual(len(result["diagnosis"]), 1)
        control = result["diagnosis"][0]
        self.assertLess(control["plain"]["passed"], 9)
        self.assertEqual((control["hint"]["passed"], control["hint"]["external"]), (9, 3))

    def test_keep_repeats_rejected_patches_invalid_arms_and_the_external_overlap(self):
        result = self.result
        one, two, three = result["pairs"]
        self.assertTrue(one["visible"]["invalid"])
        self.assertEqual(result["cost"][0]["errors"], 1)
        self.assertFalse(one["blind"]["added"])  # The first three already failed.
        self.assertTrue(two["blind"]["added"])
        self.assertFalse(two["visible"]["added"])
        self.assertEqual(result["totals"]["blind_only"], 1)
        for pair in (one, two):
            self.assertEqual(pair["blind"]["repair"], "rejected")
            self.assertEqual(pair["blind"]["final_sha256"], pair["draft_sha256"])
            self.assertEqual(pair["blind"]["external"], pair["draft_external"])
        self.assertEqual(result["totals"]["visible"]["repeats"], 3)
        self.assertEqual(result["totals"]["blind"]["repeats"], 5)
        self.assertEqual(three["overlap"], ["factorial(-1)"])
        self.assertTrue(all(three[a]["invalid"] for a in protocol.VISIBILITY))

    def test_hint_order_alternates_only_between_eligible_drafts(self):
        rows = [{"pair": n} for n in (1, 8, 15)]
        schedule = list(matched._expected_calls({"pairs": []}, [], rows))
        self.assertEqual(
            [(n, arm) for stage, n, arm in schedule if stage == "diagnose"],
            [(1, "plain"), (1, "hint"), (8, "hint"), (8, "plain"), (15, "plain"), (15, "hint")],
        )

    def test_infrastructure_faults_cannot_be_reported_as_an_invalid_patch(self):
        _, solo, _ = next(protocol.sources())
        draft = solo["versions"][0]["code"]
        rows = solo["versions"][0]["suite"]["rows"]
        with (
            patch.object(matched, "_reply", return_value=draft),
            patch.object(matched, "evaluate", side_effect=RunnerError("timed out")),
            self.assertRaisesRegex(RunnerError, "timed out"),
        ):
            matched._patch({}, {}, "patch", "blind", SPECS[solo["key"]], draft, [], rows, 2, [])

    def test_call_ledger_rejects_retries_ambiguous_errors_and_invalid_usage(self):
        plan = protocol.protocol()
        call = dict(
            stage="select",
            pair=1,
            arm="blind",
            request_sha256="a" * 64,
            ms=0,
            error=None,
            text="{}",
            usage={},
        )
        with patch.object(matched, "protocol", return_value=plan):
            for calls in (
                [call, call],
                [dict(call, pair=True)],
                [dict(call, error="also failed")],
                [dict(call, usage={"prompt_tokens": False})],
                [dict(call, usage={"completion_tokens": plan["max_tokens"] + 1})],
            ):
                with self.subTest(calls=calls), self.assertRaises(ValueError):
                    matched._calls(plan, dict(protocol_sha256=fingerprint(plan), calls=calls))
