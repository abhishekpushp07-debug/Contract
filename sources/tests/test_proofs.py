"""Replay controlled channel observations and inspect each family of negative controls."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from sources import evaluate
from sources.fixtures import fixture
from sources.proofs import corrupt, prove, verify


class ChannelProofs(unittest.TestCase):
    def test_all_receipts_have_replayable_inputs_and_detect_a_change(self):
        pockets = []
        for number in range(1, 27):
            with self.subTest(number=number):
                panel = fixture(number)
                frozen = json.dumps(panel, ensure_ascii=False, sort_keys=True, allow_nan=False)
                proof = prove(number)
                pockets.append(proof["pocket"])
                self.assertEqual(proof["case"], f"P004.{number:02}")
                self.assertEqual(proof["kind"], "synthetic")
                self.assertEqual(proof["input_sha256"], sha256(frozen.encode()).hexdigest())
                self.assertEqual(proof["fixture"], json.loads(frozen))
                self.assertEqual((proof["result"], proof["replay"]), ("pass", "pass"))
                self.assertTrue(proof["expected"])
                self.assertTrue(proof["mutation_detected"].strip())
                original = evaluate(panel)
                mutant = corrupt(number, proof["decision"])
                with self.assertRaises(AssertionError):
                    verify(number, mutant)
                self.assertEqual(original, proof["decision"])
                self.assertEqual(json.loads(json.dumps(proof)), prove(number))
        self.assertEqual(pockets, [f"C004.{n:02}" for n in range(1, 26)
                                   for _ in range(2 if n == 17 else 1)])

    def test_unrecognized_numbers_are_never_rounded_to_a_valid_case(self):
        for number in (True, 1.0, "01", 0, 27, None):
            with self.subTest(number=number), self.assertRaises(ValueError):
                prove(number)

    def test_merges_are_evaluated_before_rendering(self):
        for number in (1, 2, 12, 18):
            with self.subTest(number=number):
                original = evaluate(fixture(number))
                mutant = corrupt(number, original)
                first, second = original["edges"]
                self.assertEqual(len(mutant["edges"]), 1)
                self.assertEqual(mutant["history"][0]["added"], [first["id"]])
                self.assertIn(second["evidence"]["source"], mutant["edges"][0]["evidence"]["source"])

    def test_citation_removed_from_just_the_relevant_channel(self):
        for number, key in ((3, "tracks"), (14, "plans"), (15, "state-bids"),
                            (20, "updates"), (25, "confirmation")):
            with self.subTest(number=number):
                original = evaluate(fixture(number))
                with patch("sources.proofs.evaluate", wraps=evaluate) as run:
                    rejected = corrupt(number, original)
                self.assertIn("source", rejected["rejected"])
                broken, = run.call_args.args
                edges = [edge for edition in broken["editions"] for edge in edition["edges"]]
                self.assertEqual([e["id"] for e in edges if "source" not in e["evidence"]], [key])

    def test_publication_loses_a_fact_without_changing_the_original_observation(self):
        for number in (4, 5, 7, 8, 9, 10, 11, 13, 16, 19, 22, 23):
            with self.subTest(number=number):
                original = evaluate(fixture(number))
                mutant = corrupt(number, original)
                self.assertEqual(original, evaluate(fixture(number)))
                self.assertEqual(original["history"], mutant["history"])
                with self.assertRaises(AssertionError):
                    verify(number, mutant)
        original = evaluate(fixture(6))
        raw = original["edges"][1]["issuer"]
        self.assertNotEqual(raw, raw.strip())
        self.assertEqual(corrupt(6, original)["edges"][1]["issuer"], " ".join(raw.split()))

    def test_one_shared_adapter_and_one_due_candidate_keep_both_observations(self):
        for number, key in ((17, "adapters"), (24, "candidates")):
            with self.subTest(number=number):
                original = evaluate(fixture(number))
                row, = original[key]
                self.assertEqual(len(set(row["channels"])), 2)
                mutant = corrupt(number, original)
                self.assertEqual(mutant[key], [row, row])
                with self.assertRaisesRegex(AssertionError, key):
                    verify(number, mutant)

    def test_old_graph_is_a_separate_read_and_has_no_future_edges(self):
        for number in (21, 22, 24, 25, 26):
            with self.subTest(number=number):
                proof = prove(number)
                earlier = proof["historical"]
                self.assertEqual(earlier["replay"], "pass")
                panel = fixture(number)
                self.assertEqual(earlier["decision"], evaluate(panel, revision="v1"))
                panel["editions"].pop()
                self.assertEqual(earlier["decision"], evaluate(panel))
                self.assertNotEqual(earlier["decision"]["edges"], proof["decision"]["edges"])
        proof = prove(25)
        self.assertEqual(proof["historical"]["decision"]["orphans"], ["crafts"])
        self.assertFalse(proof["historical"]["decision"]["onboarded"])
        self.assertEqual(proof["decision"]["orphans"], [])
        self.assertFalse(proof["decision"]["onboarded"])

    def test_missing_predecessor_invalidates_the_historical_read(self):
        for number in (21, 26):
            with self.subTest(number=number):
                original = evaluate(fixture(number))
                with patch("sources.proofs.evaluate", wraps=evaluate) as run:
                    rejected = corrupt(number, original)
                self.assertIn("rejected", rejected)
                self.assertEqual(run.call_args.kwargs, {"revision": "v1"})
                broken, = run.call_args.args
                if number == 21:
                    self.assertNotIn("related_to", broken["editions"][1]["edges"][0])
                else:
                    self.assertNotIn("previous", broken["editions"][1])

    def test_independent_facts_catch_tampering_and_cannot_leak_between_receipts(self):
        proof = prove(15)
        changed = deepcopy(proof["decision"])
        changed["edges"][1]["evidence"]["page"] = 5
        with self.assertRaisesRegex(AssertionError, "page"):
            verify(15, changed)
        proof["expected"]["edges"].clear()
        self.assertEqual(len(prove(15)["expected"]["edges"]), 2)
        proof = prove(25)
        proof["historical"]["expected"]["edges"].clear()
        self.assertTrue(prove(25)["historical"]["expected"]["edges"])

    def test_passing_mutant_or_divergent_replay_cannot_produce_a_receipt(self):
        original = evaluate(fixture(7))
        with patch("sources.proofs.corrupt", return_value=original):
            with self.assertRaisesRegex(AssertionError, "Undetected"):
                prove(7)
        with patch("sources.proofs.evaluate", side_effect=[original, dict(original, revision="other")]):
            with self.assertRaisesRegex(AssertionError, "replay"):
                prove(7)
