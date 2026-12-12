"""Exercise sample dossiers, including replay without retaining session data."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from sources.proofs import _check
from sources.sample_proofs import fixture, prove
from sources.samples import evaluate


class SampleProofs(unittest.TestCase):
    def test_repeatable_cases(self):
        for n in range(11, 24):
            with self.subTest(number=n):
                report = prove(n)
                self.assertEqual(report["case"], f"P006.{n}")
                self.assertEqual(report["pocket"], f"C006.{n if n <= 12 else n - 1}")
                self.assertEqual(report["kind"], "synthetic")
                self.assertEqual((report["replay"], report["result"]), ("pass", "pass"))
                self.assertTrue(report["mutation_detected"].strip())
                self.assertEqual(report["fixture"], fixture(n))
                frozen = json.dumps(report["fixture"], sort_keys=True, ensure_ascii=False, allow_nan=False)
                self.assertEqual(report["input_sha256"], sha256(frozen.encode()).hexdigest())
                self.assertEqual(report["decision"], evaluate(json.loads(frozen)))
                self.assertEqual(report["decision"], report["expected"])
                self.assertEqual(json.loads(json.dumps(report)), prove(n))
        for bad in (10, 24, "11", 11.0, True, None):
            with self.subTest(number=bad), self.assertRaises(ValueError):
                prove(bad)

    def test_only_the_targeted_fact_changes(self):
        for n in (*range(11, 19), 23):
            with self.subTest(number=n), patch("sources.sample_proofs._check", wraps=_check) as check:
                report = prove(n)
                damaged = deepcopy(report["decision"])
                review = damaged["profiles"][0]["sample_review"]
                if n == 11:
                    self.assertEqual(review["languages"].pop(), "Hindi")
                elif n == 12:
                    self.assertEqual(review["closing"].pop("precision"), "day")
                elif n == 13:
                    self.assertIsNone(review["timezone"])
                    review["timezone"] = "Asia/Kolkata"
                elif n == 14:
                    self.assertIs(review["total"].pop("exact_coverage"), False)
                elif n == 15:
                    self.assertEqual(review.pop("default_status"), "open")
                elif n == 16:
                    self.assertEqual(review["status_partitions"].pop(), "canceled")
                elif n == 17:
                    self.assertEqual(review["emd"], {"value": None, "reason": "unavailable"})
                    review["emd"]["value"] = 0
                elif n == 18:
                    self.assertEqual(review["boundaries"][0].pop("public_flow"), "stop")
                else:
                    self.assertIs(review["capture"].pop("session_token_removed"), True)
                check.assert_called_with(damaged, report["expected"])

    def test_mutations_before_review(self):
        for n in range(19, 23):
            with self.subTest(number=n), patch("sources.sample_proofs.evaluate", wraps=evaluate) as run:
                report = prove(n)
                damaged = fixture(n)
                sample, = damaged["samples"]
                if n in (19, 22):
                    del sample["cadence" if n == 19 else "contact"]["evidence"]["source"]
                    self.assertIn("source", report["mutation_detected"])
                elif n == 20:
                    for request in sample["budget"]["requests"]:
                        request["publisher_at"] = request["processed_at"]
                    budget = evaluate(damaged)["profiles"][0]["sample_review"]["budget"]
                    self.assertEqual((budget["peak_per_minute"], budget["accepted"]), (6, True))
                    self.assertIn("budget.accepted", report["mutation_detected"])
                else:
                    sample["pages"] = [dict(id="empty + failure", success=True, count=0)]
                    self.assertIn("pages expected 2 entries, got 1", report["mutation_detected"])
                run.assert_called_with(damaged)

    def test_marker_exists_only_during_review(self):
        with patch("sources.sample_proofs.evaluate", wraps=evaluate) as run:
            report = prove(23)
        first, replay = run.call_args_list
        marker = first.args[0]["samples"][0]["capture"]["session_token"]
        self.assertTrue(marker and marker not in json.dumps(report))
        self.assertEqual(replay.args[0], report["fixture"])
        with patch("sources.sample_proofs.sanitize", side_effect=deepcopy):
            with self.assertRaisesRegex(AssertionError, "redaction failed"):
                prove(23)

    def test_no_op_mutations_fail(self):
        for n in range(11, 24):
            if n in range(19, 23):
                bypass = patch("sources.sample_proofs.evaluate", return_value=evaluate(fixture(n)))
            else:
                bypass = patch("sources.sample_proofs._check")
            with self.subTest(number=n), bypass, self.assertRaisesRegex(AssertionError, "Undetected"):
                prove(n)

    def test_drift_and_unstable_replay(self):
        original = evaluate(fixture(11))
        wrong = deepcopy(original)
        wrong["profiles"][0]["sample_review"]["languages"].pop()
        with patch("sources.sample_proofs.evaluate", return_value=wrong):
            with self.assertRaisesRegex(AssertionError, "languages"):
                prove(11)
        with patch("sources.sample_proofs.evaluate", side_effect=[original, wrong]):
            with self.assertRaisesRegex(AssertionError, "replay"):
                prove(11)
