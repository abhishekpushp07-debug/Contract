"""Verify deterministic navigation dossiers and the scope of each control."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from sources.navigation import evaluate
from sources.navigation_proofs import fixture, prove
from sources.proofs import _check


class NavigationProofs(unittest.TestCase):
    def test_repeatable_cases(self):
        for n in range(4, 11):
            with self.subTest(number=n):
                report = prove(n)
                self.assertEqual(report["case"], f"P006.{n:02}")
                self.assertEqual(report["pocket"], f"C006.{n:02}")
                self.assertEqual(report["kind"], "synthetic")
                self.assertEqual((report["result"], report["replay"]), ("pass", "pass"))
                self.assertTrue(report["mutation_detected"].strip())
                self.assertEqual(report["fixture"], fixture(n))
                raw = json.dumps(report["fixture"], sort_keys=True, ensure_ascii=False, allow_nan=False)
                self.assertEqual(report["input_sha256"], sha256(raw.encode()).hexdigest())
                self.assertEqual(report["decision"], evaluate(json.loads(raw)))
                self.assertEqual(report["decision"], report["expected"])
                self.assertEqual(json.loads(json.dumps(report)), prove(n))
        for bad in (3, 11, "4", 4.0, True, None):
            with self.subTest(number=bad), self.assertRaises(ValueError):
                prove(bad)

    def test_listing_alone_does_not_infer_other_routes(self):
        panel = fixture(4)
        listing = panel["navigation"][0]
        panel["navigation"] = [listing]
        profile, = evaluate(panel)["profiles"]
        self.assertEqual(profile["navigation"], dict(
            public_path=[profile["url"], listing["url"]], routes=[listing],
            archive_limit_years=None, document_hosts=[], downloader_active=False))

    def test_damaged_projections_retain_the_source_panel(self):
        for n in (4, 5, 9, 10):
            with self.subTest(number=n), patch("sources.navigation_proofs._check", wraps=_check) as check:
                report = prove(n)
                self.assertEqual(report["fixture"], fixture(n))
                damaged = deepcopy(report["decision"])
                nav = damaged["profiles"][0]["navigation"]
                if n == 4:
                    self.assertEqual(nav["public_path"].pop(), nav["routes"][0]["url"])
                elif n == 5:
                    self.assertEqual(nav["routes"][1].pop("default"), "works")
                elif n == 9:
                    archive, = [row for row in nav["routes"] if row["role"] == "archive"]
                    nav["routes"].append(archive)
                    self.assertIn("expected 7 entries, got 8", report["mutation_detected"])
                else:
                    self.assertEqual(nav["document_hosts"].pop(), "files.example")
                check.assert_called_with(damaged, report["expected"])

    def test_preprojection_controls(self):
        for n in (6, 7, 8):
            with self.subTest(number=n), patch("sources.navigation_proofs.evaluate", wraps=evaluate) as run:
                report = prove(n)
                damaged = fixture(n)
                rows = damaged["navigation"]
                if n in (6, 7):
                    del rows[2 if n == 6 else 3]["evidence"]["source"]
                    self.assertIn("source", report["mutation_detected"])
                else:
                    rows[0]["evidence"]["source"] += " + " + rows.pop(4)["evidence"]["source"]
                    self.assertIn("expected 7 entries, got 6", report["mutation_detected"])
                run.assert_called_with(damaged)

    def test_controls_must_detect_damage(self):
        for n in (6, 7, 8):
            with self.subTest(number=n), patch("sources.navigation_proofs.evaluate",
                                               return_value=evaluate(fixture(n))):
                with self.assertRaisesRegex(AssertionError, "Undetected"):
                    prove(n)
        with patch("sources.navigation_proofs._check"):
            for n in (4, 5, 9, 10):
                with self.subTest(number=n), self.assertRaisesRegex(AssertionError, "Undetected"):
                    prove(n)

    def test_drift_and_unstable_replay(self):
        original = evaluate(fixture(4))
        wrong = deepcopy(original)
        wrong["profiles"][0]["navigation"]["downloader_active"] = True
        with patch("sources.navigation_proofs.evaluate", return_value=wrong):
            with self.assertRaisesRegex(AssertionError, "downloader_active"):
                prove(4)
        with patch("sources.navigation_proofs.evaluate", side_effect=[original, wrong]):
            with self.assertRaisesRegex(AssertionError, "replay"):
                prove(4)
