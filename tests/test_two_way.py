"""The follow-up must give both drafts the very same nine typed inputs."""

from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from agentcrew import poststudy
from agentcrew.probes import decode_probe
from agentcrew.replication import recheck_pair
from agentcrew.study import read_example
from agentcrew.tasks import SPECS


class TwoWay(TestCase):
    def test_reassign_only_the_second_three_slots(self):
        drafts = read_example("two-way")["results"]

        def detections(author, source):
            first = "solo" if author == "solo" else "tester"
            return {
                (r["task"], r["seed"])
                for r in drafts
                if r["draft_arm"] == author
                and any(r["batches"][s]["failures"] for s in (first, source))
            }

        starts = detections("solo", "solo")
        self.assertEqual(len(starts), 4)
        self.assertEqual(detections("solo", "tester"), starts)
        self.assertEqual(
            detections("solo", "coder_b") - starts, {("fibonacci", seed) for seed in (17, 59, 103)}
        )
        self.assertEqual(detections("crew", "coder_b"), {("clean_checkins", 103)})
        self.assertEqual(detections("crew", "solo"), {("clean_checkins", 103), ("is_prime", 59)})

    def test_two_way_prime_failure_is_distinct_from_negative_external_input(self):
        data = recheck_pair(poststudy.ROOT / "replication", 11, bundled=True)
        a, b = data["both_drafts"]
        self.assertEqual((a["draft_arm"], b["draft_arm"]), ("solo", "crew"))
        self.assertEqual(b["detecting_sources"], ["solo"])
        self.assertFalse(a["detecting_sources"])
        self.assertEqual(
            [row["expression"] for row in b["batches"]["solo"]["failures"]],
            ["is_prime(0)", "is_prime(1)"],
        )
        for key in poststudy.SOURCES:
            self.assertEqual(a["batches"][key]["inputs"], b["batches"][key]["inputs"])
            self.assertEqual(len(b["batches"][key]["inputs"]), 3)
        self.assertEqual(data["crew"]["misses"][0]["expr"], "is_prime(-7)")

    def test_only_b_finds_the_boolean_on_the_frozen_solo_draft(self):
        pair = read_example("replication")["pairs"][1]
        records = poststudy.read_pair(poststudy.ROOT, pair)
        a, b = poststudy.recheck_both(poststudy.ROOT, 1, records)
        self.assertEqual(a["detecting_sources"], ["coder_b"])
        self.assertFalse(b["detecting_sources"])
        self.assertEqual(
            a["batches"]["coder_b"]["failures"],
            [dict(expression="fibonacci(True)", observed="1", expected="raises TypeError")],
        )
        self.assertEqual(a["draft_sha256"], records[0]["versions"][0]["sha256"])
        self.assertTrue(
            poststudy.identity({"arg": True, "index": None})
            != poststudy.identity({"arg": 1, "index": None})
        )

    def test_fibonacci_text_variants_have_the_same_logic(self):
        # The two source digests must never be sold as two independent algorithms.
        code = []
        for pair in read_example("replication")["pairs"]:
            if pair["key"] == "fibonacci":
                solo, _ = poststudy.read_pair(poststudy.ROOT, pair)
                code.append(solo["versions"][0]["code"])
        self.assertEqual(len(code), 3)
        self.assertEqual(code[0], code[1])
        self.assertEqual(code[0].count('integer.")'), 2)
        self.assertEqual(code[0].replace('integer.")', 'integer")'), code[2])

    def test_unique_checks_are_counted_per_draft_across_all_three_sources(self):
        total = 0
        for record in read_example("two-way")["results"]:
            expressions = [expr for group in record["batches"].values() for expr in group["inputs"]]
            self.assertEqual(len(expressions), 9)
            typed = set()
            for expr in expressions:
                arg, index = decode_probe(SPECS[record["task"]], expr)
                typed.add(poststudy.identity(dict(arg=arg, index=index)))
            self.assertEqual(len(typed), len(set(expressions)))
            total += len(typed)
        self.assertEqual(total, 252)

    def test_repeated_solo_batch_is_a_checked_precondition(self):
        records = poststudy.read_pair(poststudy.ROOT, read_example("replication")["pairs"][1])
        altered = deepcopy(records)
        altered[0]["generated_tests"][4]["arg"] = 80
        with self.assertRaisesRegex(ValueError, "did not repeat"):
            poststudy.batches(*altered)
        with patch("agentcrew.poststudy.run_suite") as execute:
            with self.assertRaisesRegex(ValueError, "does not match"):
                poststudy.recheck_both(poststudy.ROOT, 1, altered)
            execute.assert_not_called()

    def test_all_pairs_and_the_overlap_adjustment_are_reproducible(self):
        with patch("agentcrew.backend.LLMBackend.chat", side_effect=AssertionError) as model:
            data = poststudy.audit()
            model.assert_not_called()
        self.assertEqual(data["test_executions"], 378)
        self.assertEqual(len(data["results"]), 42)
        self.assertEqual(data["only_detecting_source"]["coder_b"]["count"], 3)
        self.assertEqual(data["only_detecting_source"]["coder_b"]["unique_draft_texts"], 2)
        self.assertEqual(data["only_detecting_source"]["solo"]["count"], 1)
        self.assertEqual(data["overlap_analysis"]["remaining_per_arm"], 59)
        for arm, draft, final, kept in (("crew", 61, 62, 58), ("solo", 56, 57, 53)):
            group = data["workflow_totals"][arm]
            self.assertEqual(
                (group["draft"], group["final"], group["kept_final"]), (draft, final, kept)
            )
