"""Challenge the shadow import, its evidence and each independent admission control."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from sources.proofs import _check
from sources.rehearsal import evaluate
from sources.rehearsal_proofs import fixture, phase_check, prove


class RehearsalProofs(unittest.TestCase):
    def assert_receipt(self, report):
        self.assertEqual(report["kind"], "synthetic")
        self.assertEqual((report["result"], report["replay"]), ("pass", "pass"))
        self.assertTrue(report["mutation_detected"].strip())
        raw = json.dumps(report["fixture"], sort_keys=True, ensure_ascii=False, allow_nan=False)
        self.assertEqual(report["input_sha256"], sha256(raw.encode()).hexdigest())
        decision = report["decision"]
        self.assertEqual(decision, evaluate(json.loads(raw)))
        self.assertEqual(decision, report["expected"])
        self.assertFalse(decision["fetch_allowed"] or decision["onboarded"])
        for profile in decision["profiles"]:
            self.assertEqual(profile["mode"], "shadow")
            self.assertFalse(profile["active"] or profile["navigation"]["downloader_active"])
            if profile["rehearsal"]:
                self.assertFalse(profile["rehearsal"]["activation_allowed"])

    def test_repeatable_cases(self):
        for n in (24, 25, 26):
            with self.subTest(number=n):
                report = prove(n)
                self.assert_receipt(report)
                self.assertEqual(report["case"], f"P006.{n:02}")
                self.assertEqual(report["pocket"], f"C006.{n - 1:02}")
                self.assertEqual(report["fixture"], fixture(n))
                self.assertEqual("phase_check" in report, n == 26)
                self.assertEqual(json.loads(json.dumps(report)), prove(n))
                self.assertEqual(report["decision"]["profiles"][0]["rehearsal"]["disposition"], "shadow")
        for bad in (23, 27, "24", 24.0, True, None):
            with self.subTest(number=bad), self.assertRaises(ValueError):
                prove(bad)

    def test_filling_missing_notice_and_crossing_lots(self):
        for n in (24, 25):
            with self.subTest(number=n), patch("sources.rehearsal_proofs._check", wraps=_check) as check:
                report = prove(n)
                mutant = deepcopy(report["decision"])
                run = mutant["profiles"][0]["rehearsal"]
                if n == 24:
                    self.assertEqual((run["notice_count"], run["expected_notice_count"]), (19, 20))
                    self.assertEqual(run["discrepancies"].pop(), dict(reason="missing_notice", reference="NIT-20"))
                    run["job"]["notices"].append("NIT-20")
                    run["notice_count"] = 20
                else:
                    issue, = run["discrepancies"]
                    self.assertEqual(issue, dict(reason="missing_attachment", reference="NIT-1",
                                                 lot="L1", source_path="https://files.example/boq.pdf"))
                    issue.update(lot="L2", source_path="https://files.example/boq2.pdf")
                check.assert_called_with(mutant, report["expected"])

    def test_crossed_identity_and_detached_evidence(self):
        with patch("sources.rehearsal_proofs.evaluate", wraps=evaluate) as run:
            report = prove(26)
            damaged = fixture(26)
            del damaged["rehearsals"][0]["job"]["evidence"]["source"]
            run.assert_any_call(damaged)
            self.assertIn("source", report["mutation_detected"])
        profile, = report["decision"]["profiles"]
        _, south = report["phase_check"]["decision"]["profiles"]
        self.assertEqual(profile["rehearsal"]["discrepancies"], [
            dict(reason="identity_mismatch", field="source_key",
                 expected=profile["source_key"], observed=south["source_key"])])

    def test_phase_check_replays_in_order_for_one_tenant_only(self):
        phase = prove(26)["phase_check"]
        self.assert_receipt(phase)
        north, south = phase["decision"]["profiles"]
        self.assertEqual(north["url"], south["url"])
        self.assertNotEqual(north["selector"], south["selector"])
        self.assertNotEqual(north["source_key"], south["source_key"])
        self.assertIsNone(south["sample_review"])
        self.assertIsNone(south["rehearsal"])
        sample, run = north["sample_review"], north["rehearsal"]
        self.assertNotEqual(sample["operator"], sample["reviewer"])
        self.assertEqual((run["discrepancies"], run["disposition"]), ([], "ready_for_review"))
        job = run["job"]
        self.assertIn(dict(id=job["empty_page"], outcome="zero", count=0), sample["pages"])
        routes = {row["role"]: row for row in north["navigation"]["routes"]}
        detail, amendment = routes["detail"], routes["amendment"]
        self.assertIn(job["empty_page"], sample["evidence"]["source"])
        self.assertIn(job["new_reference"], job["notices"])
        self.assertEqual(detail["reference"], job["new_reference"])
        self.assertEqual(amendment["reference"], detail["reference"])
        self.assertEqual(amendment["from_url"], detail["url"])
        self.assertLess(sample["evidence"]["observed_at"], job["listed_at"])
        self.assertEqual(job["listed_at"], detail["evidence"]["observed_at"])
        self.assertLess(job["listed_at"], amendment["evidence"]["observed_at"])
        self.assertLess(amendment["evidence"]["observed_at"], job["evidence"]["observed_at"])
        self.assertEqual(job["notices"], ["NIT-1", "NIT-2"])
        self.assertEqual(job["attachments"], run["required_files"])
        self.assertEqual(job["amendments"], [dict(reference="NIT-1", amendment_reference="A-1")])
        for kind in ("attachment", "amendment"):
            with self.subTest(kind=kind):
                adverse = phase["failed_" + kind]
                self.assert_receipt(adverse)
                damaged = deepcopy(phase["fixture"])
                missing = damaged["rehearsals"][0]["job"][kind + "s"].pop()
                self.assertEqual(adverse["fixture"], damaged)
                affected, untouched = adverse["decision"]["profiles"]
                self.assertEqual(untouched, south)
                self.assertEqual(affected["rehearsal"]["disposition"], "shadow")
                self.assertEqual(affected["rehearsal"]["discrepancies"], [dict(missing, reason="missing_" + kind)])
                self.assertIn(adverse["mutation_detected"], phase["mutation_detected"])

    def test_ineffective_controls_cannot_pass(self):
        with patch("sources.rehearsal_proofs._check"):
            for n in (24, 25):
                with self.subTest(number=n), self.assertRaisesRegex(AssertionError, "Undetected"):
                    prove(n)
        with patch("sources.rehearsal_proofs.evaluate", return_value=evaluate(fixture(26))):
            with self.assertRaisesRegex(AssertionError, "Undetected"):
                prove(26)

    def test_each_adverse_check_rejects_forced_readiness_and_activation(self):
        for kind in ("attachment", "amendment"):
            for field, forced in (("disposition", "ready_for_review"), ("activation_allowed", True)):
                def ignore_one(value, expected):
                    run = value["profiles"][0]["rehearsal"]
                    if run["discrepancies"] and run["discrepancies"][0]["reason"] == "missing_" + kind:
                        if run[field] == forced:
                            return
                    _check(value, expected)

                with self.subTest(kind=kind, field=field), patch(
                        "sources.rehearsal_proofs._check", side_effect=ignore_one):
                    with self.assertRaisesRegex(AssertionError, f"Undetected.*{field}.*{kind}"):
                        phase_check()

    def test_drift_extra_fields_and_unstable_replay(self):
        original = evaluate(fixture(24))
        with patch("sources.rehearsal_proofs.evaluate", return_value=dict(original, fetch_allowed=True)):
            with self.assertRaisesRegex(AssertionError, "fetch_allowed"):
                prove(24)
        with patch("sources.rehearsal_proofs.evaluate", return_value=dict(original, extra=True)):
            with self.assertRaisesRegex(AssertionError, "Unexpected"):
                prove(24)
        with patch("sources.rehearsal_proofs.evaluate", side_effect=[original, dict(original, onboarded=True)]):
            with self.assertRaisesRegex(AssertionError, "replay"):
                prove(24)
