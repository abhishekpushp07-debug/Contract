"""Check the offline onboarding receipts and their targeted negative controls."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from sources.onboarding import evaluate
from sources.onboard_proofs import fixture, prove


class OnboardingProofs(unittest.TestCase):
    def check_run(self, run):
        frozen = json.dumps(run["fixture"], ensure_ascii=False, sort_keys=True, allow_nan=False)
        self.assertEqual(run["input_sha256"], sha256(frozen.encode()).hexdigest())
        self.assertEqual(run["decision"], evaluate(json.loads(frozen)))
        self.assertEqual(run["decision"], run["expected"])
        self.assertEqual(run["replay"], "pass")

    def test_mapping_digest_and_repeatability(self):
        for number in (1, 2, 3):
            with self.subTest(number=number):
                report = prove(number)
                self.assertEqual(report["case"], f"P006.{number:02}")
                self.assertEqual(report["pocket"], f"C006.{number:02}")
                self.assertEqual(report["kind"], "synthetic")
                self.assertEqual(report["result"], "pass")
                self.assertTrue(report["mutation_detected"].strip())
                self.check_run(report)
                self.assertEqual(json.loads(json.dumps(report)), prove(number))
        for invalid in (0, 4, None, "1", 1.0, True):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                prove(invalid)

    def test_rename_and_detached_citation(self):
        with patch("sources.onboard_proofs.evaluate", wraps=evaluate) as run:
            report = prove(1)
        self.check_run(report["historical"])
        old, = report["historical"]["decision"]["profiles"]
        new, = report["decision"]["profiles"]
        self.assertNotEqual(old["display_name"], new["display_name"])
        self.assertEqual(dict(old, display_name=new["display_name"]), new)
        detached = deepcopy(report["fixture"])
        del detached["links"][0]["evidence"]["source"]
        self.assertEqual(run.call_args.args, (detached,))
        self.assertIn("source", report["mutation_detected"])

    def test_merge_precedes_evaluation(self):
        with patch("sources.onboard_proofs.evaluate", wraps=evaluate) as run:
            report = prove(2)
        north, south = report["decision"]["profiles"]
        self.assertEqual(north["url"], south["url"])
        for field in ("tenant", "selector", "source_key", "evidence"):
            self.assertNotEqual(north[field], south[field])
        merged, = run.call_args.args
        single, = evaluate(merged)["profiles"]
        for original in (north, south):
            self.assertIn(original["evidence"]["source"], single["evidence"]["source"])
        self.assertIn("expected 2 entries", report["mutation_detected"])

    def test_missing_destination_fails_with_intact_clone_and_agency_link(self):
        report = prove(3)
        clone, linked = report["fixture"]["candidates"]
        self.assertEqual(report["decision"]["rejected"], [dict(clone, reason="official_link_required")])
        self.assertNotEqual(clone["url"], linked["url"])
        self.assertEqual(report["decision"]["profiles"][0]["url"], linked["url"])
        self.assertEqual(report["fixture"], fixture(3))
        self.assertIn("profiles.0.url", report["mutation_detected"])

    def test_accepting_broken_inputs_cannot_produce_receipts(self):
        def ignore_damage(panel):
            if "source" not in panel["links"][0]["evidence"]:
                return evaluate(fixture(1))
            if "+" in panel["candidates"][0]["display_name"]:
                return evaluate(fixture(2))
            return evaluate(panel)

        with patch("sources.onboard_proofs.evaluate", side_effect=ignore_damage):
            for number in (1, 2):
                with self.subTest(number=number), self.assertRaisesRegex(AssertionError, "Undetected"):
                    prove(number)

    def test_bad_decisions_and_divergent_replays_fail(self):
        original = evaluate(fixture(3))
        with patch("sources.onboard_proofs.evaluate", return_value=dict(original, fetch_allowed=True)):
            with self.assertRaisesRegex(AssertionError, "fetch_allowed"):
                prove(3)
        with patch("sources.onboard_proofs.evaluate", side_effect=[original, dict(original, profiles=[])]):
            with self.assertRaisesRegex(AssertionError, "replay"):
                prove(3)
