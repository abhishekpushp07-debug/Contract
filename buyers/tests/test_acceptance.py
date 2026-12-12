"""Replay the synthetic authority cases and inspect their negative controls."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest

from buyers import evaluate
from buyers.acceptance import corrupt, prove, verify
from buyers.fixtures import fixture


class RegistryCases(unittest.TestCase):
    def test_each_receipt_replays_and_catches_its_own_mutation(self):
        for number in range(3, 27):
            with self.subTest(number=number):
                proof = prove(number)
                panel = fixture(number)
                frozen = json.dumps(panel, ensure_ascii=False, sort_keys=True, allow_nan=False)
                self.assertEqual(proof["input_sha256"], sha256(frozen.encode()).hexdigest())
                self.assertEqual(proof["case"], f"P003.{number:02}")
                pocket = number if number < 22 else number - 1
                self.assertEqual(proof["pocket"], f"C003.{pocket:02}")
                self.assertEqual(proof["result"], "pass")
                self.assertEqual(proof["replay"], "pass")
                decision = proof["decision"]
                if number == 24:
                    with self.assertRaisesRegex(ValueError, "^Hierarchy cycle$"):
                        evaluate(panel)
                    self.assertEqual(decision, {"rejected": "Hierarchy cycle"})
                else:
                    self.assertEqual(decision, evaluate(panel))
                self.assertEqual(panel, json.loads(frozen))
                self.assertEqual(proof["fixture"], panel)
                mutant = corrupt(number, decision)
                with self.assertRaises(AssertionError) as caught:
                    verify(number, mutant)
                self.assertIn(str(caught.exception), proof["mutation_detected"])
                self.assertEqual(proof, prove(number))

    def test_reversed_operator_rules_do_not_change_the_request_or_leak(self):
        for number in (21, 24):
            with self.subTest(number=number):
                panel = fixture(number)
                decision = prove(number)["decision"]
                mutant = corrupt(number, decision)
                self.assertEqual([r["observation"] for r in mutant["results"]], panel["observations"])
                if number == 21:
                    self.assertEqual(mutant["merge_review"][0]["status"], "approved")
                    self.assertEqual(mutant["legal_buyers"], panel["legal_buyers"])
                    self.assertEqual(evaluate(panel)["merge_review"][0]["status"], "rejected")
                else:
                    self.assertEqual(mutant["results"][0]["buyer_id"], "hydro")
                    with self.assertRaisesRegex(ValueError, "^Hierarchy cycle$"):
                        evaluate(panel)

    def test_cycle_blocks_an_otherwise_valid_notice(self):
        panel = fixture(24)
        del panel["legal_buyers"][1]["parent_id"]
        positive = evaluate(panel)
        self.assertEqual(positive["results"][0]["buyer_id"], "hydro")
        with self.assertRaisesRegex(AssertionError, "Partial publication"):
            verify(24, dict(positive, rejected="Hierarchy cycle"))

    def test_withdrawn_title_invalidates_only_the_affected_notice(self):
        panel = fixture(12)
        panel["official_names"].pop()
        hindi, english = evaluate(panel)["results"]
        self.assertEqual(hindi["buyer_id"], "water")
        self.assertEqual(english["reason"], "conflicting_name")
        self.assertIsNone(english["buyer_id"])

    def test_changed_evidence_fails_even_if_links_are_intact(self):
        for number, table in ((5, "legal_buyers"), (9, "portal_accounts"), (14, "successors")):
            with self.subTest(number=number):
                report = deepcopy(prove(number)["decision"])
                report[table][0]["evidence"] = ""
                with self.assertRaisesRegex(AssertionError, "evidence"):
                    verify(number, report)
