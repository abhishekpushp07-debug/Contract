"""Exercise receipts separately from the rights engine's validation tests."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from rights import evaluate
from rights.fixtures import fixture, phase_fixture
from rights.proofs import corrupt, prove, verify


def digest(panel):
    encoded = json.dumps(panel, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    return sha256(encoded).hexdigest()


class PermissionProofs(unittest.TestCase):
    def test_all_receipts_are_repeatable_and_cover_one_pair(self):
        pockets = []
        for number in range(1, 27):
            with self.subTest(number=number):
                panel = fixture(number)
                receipt = prove(number)
                pockets.append(receipt["pocket"])
                self.assertEqual(receipt["case"], f"P005.{number:02}")
                self.assertEqual(receipt["kind"], "synthetic")
                self.assertEqual(receipt["fixture"], panel)
                self.assertEqual(receipt["input_sha256"], digest(panel))
                self.assertEqual(receipt["decision"], evaluate(panel))
                self.assertEqual((receipt["result"], receipt["replay"]), ("pass", "pass"))
                self.assertTrue(receipt["expected"]["decisions"])
                self.assertTrue(receipt["mutation_detected"].strip())
                self.assertEqual("phase_check" in receipt, number == 26)
                self.assertEqual(json.loads(json.dumps(receipt)), prove(number))
                mutant = corrupt(number, receipt["decision"])
                with self.assertRaises(AssertionError):
                    verify(number, mutant)
                self.assertEqual(receipt["decision"], evaluate(panel))
        self.assertEqual(pockets, [f"C005.{n:02}" for n in range(1, 26)
                                   for _ in range(2 if n == 19 else 1)])

    def test_only_whole_case_numbers_are_valid(self):
        for invalid in (True, 1.0, "1", 0, 27, None):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                prove(invalid)

    def test_missing_source_or_predecessor_rejects_original_requests(self):
        cases = ((1, 0, "url"), (14, 0, "evidence"), (20, 1, "previous"), (23, 1, "evidence"))
        for number, index, key in cases:
            with self.subTest(number=number):
                panel = fixture(number)
                decision = evaluate(panel)
                with patch("rights.proofs.evaluate", wraps=evaluate) as run:
                    rejected = corrupt(number, decision)
                self.assertIn(key, rejected["rejected"])
                del panel["snapshots"][index][key]
                run.assert_called_once_with(panel)
                if number == 20:
                    self.assertEqual([r["id"] for r in panel["requests"]], ["before", "after"])
                    self.assertIsNotNone(decision["decisions"][0]["manifest"]["local_url"])
                    self.assertIsNone(decision["decisions"][1]["manifest"]["local_url"])
        with patch("rights.proofs.evaluate", return_value=decision):
            with self.assertRaisesRegex(AssertionError, "missing previous"):
                corrupt(20, decision)

    def test_preserved_text_and_distinct_roles(self):
        raw = evaluate(fixture(2))
        collapsed = corrupt(2, raw)
        self.assertNotEqual(raw["snapshots"][0]["evidence"], collapsed["snapshots"][0]["evidence"])
        self.assertEqual(raw["snapshots"][1], collapsed["snapshots"][1])
        owner = corrupt(3, evaluate(fixture(3)))
        item, = owner["resources"]
        self.assertEqual(item["owner"], item["host"])
        self.assertIsNone(owner["decisions"][0]["display"])
        merged = corrupt(4, evaluate(fixture(4)))
        issuer, consultant = merged["resources"]
        self.assertEqual(issuer["owner"], consultant["owner"])
        self.assertEqual([d["status"] for d in merged["decisions"]], ["allow", "allow"])

    def test_scoped_grants_and_rate_limit_fail_open_only_under_intervention(self):
        for number, index in ((6, 1), (8, 0), (9, 1), (10, 0), (17, 1), (19, 0)):
            with self.subTest(number=number):
                panel = fixture(number)
                original = evaluate(panel)
                with patch("rights.proofs.evaluate", wraps=evaluate) as run:
                    mutant = corrupt(number, original)
                changed, = run.call_args.args
                self.assertEqual(changed["requests"], panel["requests"])
                self.assertEqual(changed["resources"], panel["resources"])
                self.assertNotEqual(original["decisions"][index]["status"], "allow")
                self.assertEqual(mutant["decisions"][index]["status"], "allow")
                if number in (8, 9, 10):
                    self.assertFalse(original["decisions"][index]["schedule"])
                    self.assertTrue(mutant["decisions"][index]["schedule"])
                if number == 6:
                    self.assertNotIn("contract", mutant["matrix"][0])

    def test_omissions_are_confined_to_the_declared_report_field(self):
        for number, path in (
            (5, "decisions.1.schedule"), (7, "decisions.0.status"),
            (11, "decisions.0.retain_until"), (12, "decisions.1.display"),
            (13, "decisions.0.display.text"), (15, "decisions.0.manifest.local_url"),
            (16, "decisions.0.status"), (18, "decisions.1.status"), (21, "reviews.0"),
            (22, "decisions.1.manifest.official_url"), (24, "decisions.2.manifest.local_url"),
            (25, "decisions.1.purge"), (26, "matrix.2.path"),
        ):
            with self.subTest(number=number):
                original = evaluate(fixture(number))
                changed = deepcopy(original)
                node = changed
                *parents, key = [int(k) if k.isdigit() else k for k in path.split(".")]
                for parent in parents:
                    node = node[parent]
                del node[key]
                with patch("rights.proofs.evaluate") as run:
                    self.assertEqual(corrupt(number, original), changed)
                run.assert_not_called()
                self.assertEqual(original, evaluate(fixture(number)))

    def test_link_grant_cannot_expose_the_previously_authorized_file(self):
        phase = prove(26)["phase_check"]
        self.assertEqual(phase["result"], "pass")
        self.assertEqual(phase["fixture"], phase_fixture())
        for run in (phase, phase["historical"]):
            self.assertEqual(run["decision"], evaluate(run["fixture"]))
            self.assertEqual(run["input_sha256"], digest(run["fixture"]))
            self.assertEqual(run["replay"], "pass")
        past, = phase["historical"]["decision"]["decisions"]
        self.assertEqual(past["manifest"]["local_url"], "/copies/held17")
        rows = phase["decision"]["decisions"]
        self.assertEqual([(row["action"], row["status"]) for row in rows],
                         [("metadata", "allow"), ("link", "allow"), ("retrieve", "deny"),
                          ("extract", "deny"), ("mirror", "deny")])
        self.assertEqual(rows[-1]["purge"], dict(copy="held17", snapshot="aug",
                                                rule="mirror", status="required"))
        for row in rows:
            self.assertEqual(row["manifest"]["official_url"], "https://procure.test/notices/gate.pdf")
            self.assertIsNone(row["manifest"]["local_url"])
            self.assertEqual(row["manifest"]["retrieval"], "restricted")
            self.assertFalse(row["schedule"])
        self.assertIn("decisions.1.manifest.local_url", phase["mutation_detected"])
        self.assertIn(past["manifest"]["local_url"], phase["mutation_detected"])

    def test_extra_evidence_changes_and_hidden_text_fail_verification(self):
        decision = evaluate(fixture(26))
        decision["matrix"][2]["end"] = "2027-01-02T00:00:00Z"
        with self.assertRaisesRegex(AssertionError, "end"):
            verify(26, decision)
        decision = evaluate(fixture(12))
        decision["resources"][0]["text"] = "Undisclosed source text"
        with self.assertRaisesRegex(AssertionError, "resource"):
            verify(12, decision)
        receipt = prove(25)
        receipt["expected"]["decisions"][1]["purge"].clear()
        self.assertEqual(prove(25)["expected"]["decisions"][1]["purge"]["status"], "required")

    def test_no_receipt_for_passing_mutant_or_nondeterministic_output(self):
        original = evaluate(fixture(7))
        with patch("rights.proofs.corrupt", return_value=original):
            with self.assertRaisesRegex(AssertionError, "Undetected"):
                prove(7)
        with patch("rights.proofs.evaluate", side_effect=[original, dict(original, reviews=[])]):
            with self.assertRaisesRegex(AssertionError, "replay"):
                prove(7)
