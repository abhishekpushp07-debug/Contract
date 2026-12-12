"""Inspect each control and verify receipts through the public command."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from audit import baseline
from audit.cli import REPORT
from audit.fixtures import fixture
from audit.proofs import corrupt, merge_readings, prove, verify
from scripts.check_replays import verify as verify_receipts
from scripts.compare_runs import compare, compare_pockets


class Controls(unittest.TestCase):
    def test_collapsed_input_removes_the_flag_and_creates_a_false_match(self):
        report = prove(16)
        panel = report["fixture"]
        with patch("audit.proofs.baseline", wraps=baseline) as compare:
            damaged = merge_readings(panel)
        merged = deepcopy(panel)
        merged["transcriptions"][0]["reference"]["rows"][0]["readings"][1]["id"] = "NIT-0017"
        compare.assert_called_once_with(merged)
        self.assertEqual(panel, fixture(16))
        self.assertEqual(damaged, baseline(merged))
        window, = damaged["windows"]
        self.assertEqual(window["transcriptions"][0]["status"], "agreed")
        self.assertIn("NIT-0017", window["matched"])
        with self.assertRaises(AssertionError):
            verify(16, damaged)
        with patch("audit.proofs.merge_readings", return_value=report["decision"]), self.assertRaisesRegex(
                AssertionError, "Undetected"):
            prove(16)

    def test_only_the_targeted_projection_changes(self):
        for n in (*range(1, 16), 17, 18, 19):
            with self.subTest(number=n):
                report = prove(n)
                original = report["decision"]
                expected = deepcopy(original)
                rows = expected["windows"]
                if n == 1:
                    rows[0]["invitations"] *= 2
                elif n == 2:
                    rows.pop()
                elif n == 3:
                    rows[0]["label"] = "Peak week · road works"
                elif n == 4:
                    rows.pop(0)
                elif n == 5:
                    rows[1] = dict(rows[0], label="Weekend", start="2026-08-08", end="2026-08-09")
                elif n == 6:
                    rows[1]["reference_publications"][0]["published_at"] = ""
                elif n == 7:
                    rows[0]["lifecycle"]["reference"].pop("open")
                elif n == 8:
                    rows[0]["lifecycle"]["reference"]["cancellations"][0]["raw"] = ""
                elif n == 9:
                    rows[0]["lifecycle"]["reference"]["updates"] *= 2
                elif n == 10:
                    rows[0]["lifecycle"]["reference"].pop("outcomes")
                elif n == 11:
                    rows[0]["files"]["reference"].pop(1)
                elif n == 12:
                    rows[0].pop("reference_citation")
                elif n == 17:
                    rows[0]["transcriptions"][0]["readings"][0]["id"] = ""
                elif n == 18:
                    rows[0]["misses"][0].pop("classification")
                elif n == 19:
                    rows[0]["files"]["availability"][0].pop("classification")
                else:
                    field = {13: "issuer_stated_total", 14: "observed_at", 15: "bulletin"}[n]
                    rows[0]["reference_snapshot"].pop(field)
                damaged = corrupt(n, original)
                self.assertEqual(damaged, expected)
                with self.assertRaises(AssertionError):
                    verify(n, damaged)
                self.assertEqual(report["fixture"], fixture(n))
                self.assertEqual(original, baseline(report["fixture"]))
                self.assertEqual(original, report["expected"])

    def test_changed_fixture_cannot_redefine_expected_windows(self):
        changes = (
            (1, (0, "reference", "invitations", 0, "lots", 1), "other"),
            (1, (0, "reference", "citation"), "Unrelated bulletin"),
            (2, (1, "stratum"), "state portal"),
            (2, (1, "source"), "another district"),
            (2, (0, "collector", "citation"), "Unrelated export"),
            (2, (0, "reference", "invitations"), [dict(id=k) for k in ("A", "B", "D", "E")]),
            (3, (0, "label"), "Quiet  month"),
            (3, (0, "end"), "2026-07-07"),
            (3, (0, "collector", "invitations"), ["W1", "W2", "W3", "W4", "W5", "W6"]),
            (4, (0, "end"), "2026-07-01"),
            (4, (0, "reference", "zero_confirmed"), False),
            (5, (0, "reference", "invitations"), []),
            (6, (0, "reference", "invitations", 0, "published_at"), "2026-09-01T00:00:00+05:30"),
            (6, (0, "collector", "invitations", 1, "published_at"), "2026-08-31T23:59:59+05:30"),
            (7, (0, "reference", "invitations", 0, "status"), "unknown"),
            (8, (0, "reference", "events", 0, "raw"), "Order 8 · Tender cancelled"),
            (9, (0, "collector", "events"), None),
            (10, (0, "reference", "invitations", 0, "closed_at"), "2026-09-30T17:30:00Z"),
            (11, (0, "reference", "files", 1, "id"), "Annexure C"),
            (11, (0, "collector", "files"), []),
            (12, (0, "reference", "citation"), "Unrelated drawing register"),
            (12, (0, "reference", "files", 0, "status"), "public"),
            (13, (0, "reference", "issuer_stated_total", "count"), 2),
            (14, (0, "reference", "observed_at"), "2026-11-17T11:07:01+05:30"),
            (15, (0, "reference", "bulletin", "page"), 3),
            (15, (0, "reference", "bulletin", "id"), "Another bulletin"),
            (15, (0, "reference", "citation"), "Another register"),
            (16, (0, "reference", "rows", 0, "readings", 1, "id"), "NIT-0017"),
            (16, (0, "reference", "rows", 0, "page"), 1),
            (17, (0, "reference", "rows", 0, "readings", 0, "id"), "NIT 0034"),
            (17, (0, "reference", "rows", 0, "readings", 1, "transcriber"), "other"),
            (17, (0, "reference", "rows", 0, "decision", "id"), "NIT  0034"),
            (17, (0, "reference", "rows", 0, "decision", "adjudicator"), "other"),
            (17, (0, "reference", "rows", 0, "decision", "reason"), "Other evidence"),
            (18, (0, "collector", "row_traces", 1, "id_parse"), None),
            (18, (0, "reference", "invitations", 1, "row_id"), "other"),
            (19, (0, "reference", "files", 0, "http_status"), 200),
            (19, (0, "reference", "files", 0, "id"), "other"),
        )
        for number, path, replacement in changes:
            panel = fixture(number)
            node, = panel.values()
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = replacement
            with self.subTest(number=number, path=path), patch("audit.proofs.fixture", return_value=panel):
                with self.assertRaises(AssertionError):
                    prove(number)

    def test_no_receipt_on_incorrect_result_replay_or_ineffective_control(self):
        good = baseline(fixture(4))
        wrong = deepcopy(good)
        wrong["windows"][0]["reference_count"] = False
        with patch("audit.proofs.baseline", return_value=wrong), self.assertRaises(AssertionError):
            prove(4)
        with patch("audit.proofs.baseline", side_effect=[good, wrong]), self.assertRaisesRegex(AssertionError, "replay"):
            prove(4)
        with patch("audit.proofs.corrupt", return_value=good), self.assertRaisesRegex(AssertionError, "Undetected"):
            prove(4)


class AuditCLI(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def invoke(self, *args, expected=0):
        entry = Path(__file__).resolve().parents[2] / "tenderctl"
        result = subprocess.run([sys.executable, "-B", str(entry), "audit", "baseline", *args],
                                cwd=self.root, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_original_receipts_all_cases_and_every_pocket_alias(self):
        for n in range(1, 20):
            self.invoke("--case", f"P007.{n:02}")
        for n in range(1, 19):
            self.invoke("--case", f"C007.{n:02}", "--out", "paired")
        original = self.root / "evidence/audit-baseline"
        paired = self.root / "paired"
        self.assertEqual(len(list(paired.glob("P*/" + REPORT))), 19)
        summary = compare_pockets(original, paired, "C007", 3, range(1, 19))
        self.assertEqual(summary["matched_cases"], 19)
        self.assertEqual(summary["comparison_scope"], "partial")
        verify_receipts(original, "C007", 3, 19,
                        "75999627661bc6c01258968881569afedea5fa835888446b3bb1ffc4145f80da")
        for n in range(20, 27):
            self.invoke("--case", f"P007.{n:02}")
            self.invoke("--case", f"C007.{n - 1:02}", "--out", paired)
        self.invoke("--case", "all", "--out", "full")
        self.assertEqual(compare(original, paired, "C007", 3)["matched_cases"], 26)
        self.assertEqual(compare(original, self.root / "full", "C007", 3)["matched_cases"], 26)
        for case in ("P007.00", "P007.27", "C007.26", "P006.01"):
            self.invoke("--case", case, expected=2)

    def test_export_round_trip_with_unmeasured_day_and_both_outcomes(self):
        request = self.root / "measurements.json"
        panel = dict(measurements=[fixture(n)["measurements"][0] for n in (24, 25)], export=True)
        request.write_text(json.dumps(panel))
        self.invoke("--input", request, "--out", self.root)
        path = self.root / REPORT
        original = path.read_bytes()
        first, second = json.loads(original)["windows"]
        self.assertIsNone(first["reconciliation"]["notices"])
        self.assertEqual(second, prove(25)["expected"]["windows"][0])
        panel["measurements"][0]["gap_reason"] = "https://private-marker.invalid"
        request.write_text(json.dumps(panel))
        result = self.invoke("--input", request, "--out", self.root, expected=1)
        self.assertNotIn("private-marker", result.stdout + result.stderr)
        self.assertEqual(path.read_bytes(), original)

    def test_read_historical_release_and_keep_it_when_later_review_fails(self):
        request = self.root / "releases.json"
        panel = fixture(26)
        request.write_text(json.dumps(panel))
        self.invoke("--input", request, "--out", self.root)
        path = self.root / REPORT
        original = path.read_bytes()
        self.assertEqual(json.loads(original), prove(26)["expected"])
        panel["releases"][-1]["review"].update(approved=False, reason="private-marker")
        request.write_text(json.dumps(panel))
        result = self.invoke("--input", request, "--out", self.root, expected=1)
        self.assertNotIn("private-marker", result.stdout + result.stderr)
        self.assertEqual(path.read_bytes(), original)

    def test_diagnostics_round_trip_and_reject_private_row_ids(self):
        request = self.root / "diagnostics.json"
        panel = dict(diagnostics=[fixture(n)["diagnostics"][0] for n in (18, 19)])
        request.write_text(json.dumps(panel))
        self.invoke("--input", request, "--out", self.root)
        path = self.root / REPORT
        original = path.read_bytes()
        self.assertEqual(json.loads(original)["windows"], [prove(n)["expected"]["windows"][0] for n in (18, 19)])
        panel["diagnostics"][0]["collector"]["row_traces"][0]["row_id"] = "https://private-marker.invalid"
        request.write_text(json.dumps(panel))
        result = self.invoke("--input", request, "--out", self.root, expected=1)
        self.assertNotIn("private-marker", result.stdout + result.stderr)
        self.assertEqual(path.read_bytes(), original)

    def test_transcriptions_round_trip_and_reject_private_or_duplicate_fields(self):
        request = self.root / "transcriptions.json"
        panel = dict(transcriptions=[fixture(n)["transcriptions"][0] for n in (16, 17)])
        request.write_text(json.dumps(panel))
        self.invoke("--input", request, "--out", self.root)
        path = self.root / REPORT
        original = path.read_bytes()
        self.assertEqual(json.loads(original)["windows"], [prove(n)["expected"]["windows"][0] for n in (16, 17)])
        decision = panel["transcriptions"][1]["reference"]["rows"][0]["decision"]
        decision["reason"] = "Bearer private-marker"
        for bad in (json.dumps(panel), json.dumps(fixture(17)).replace('"id":', '"id":"private-marker","id":', 1)):
            request.write_text(bad)
            result = self.invoke("--input", request, "--out", self.root, expected=1)
            self.assertNotIn("private-marker", result.stdout + result.stderr)
            self.assertEqual(path.read_bytes(), original)

    def test_snapshot_input_and_private_validation_failure(self):
        request = self.root / "snapshots.json"
        panel = dict(snapshots=[fixture(n)["snapshots"][0] for n in (13, 14, 15)])
        request.write_text(json.dumps(panel))
        self.invoke("--input", request, "--out", self.root)
        path = self.root / REPORT
        original = path.read_bytes()
        expected = [prove(n)["expected"]["windows"][0] for n in (13, 14, 15)]
        self.assertEqual(json.loads(original), dict(unit="invitation", coverage="unknown", windows=expected))
        panel["snapshots"][2]["reference"]["bulletin"]["id"] = "https://private-marker.invalid"
        request.write_text(json.dumps(panel))
        result = self.invoke("--input", request, "--out", self.root, expected=1)
        self.assertNotIn("private-marker", result.stdout + result.stderr)
        self.assertEqual(path.read_bytes(), original)

    def test_document_input_and_private_validation_failure(self):
        request = self.root / "documents.json"
        panel = dict(documents=[fixture(n)["documents"][0] for n in (11, 12)])
        request.write_text(json.dumps(panel))
        self.invoke("--input", request, "--out", self.root)
        path = self.root / REPORT
        original = path.read_bytes()
        self.assertEqual(json.loads(original)["windows"], [prove(n)["expected"]["windows"][0] for n in (11, 12)])
        self.invoke("--input", request, "--out", self.root)
        self.assertEqual(path.read_bytes(), original)
        panel["documents"][1]["reference"]["files"][0]["id"] = "https://private-marker.invalid/plan?key=value"
        request.write_text(json.dumps(panel))
        result = self.invoke("--input", request, "--out", self.root, expected=1)
        self.assertNotIn("private-marker", result.stdout + result.stderr)
        self.assertEqual(path.read_bytes(), original)

    def test_lifecycle_input_and_private_validation_failure(self):
        request = self.root / "lifecycle.json"
        panel = fixture(10)
        request.write_text(json.dumps(panel))
        self.invoke("--input", request, "--out", self.root)
        path = self.root / REPORT
        original = path.read_bytes()
        self.assertEqual(json.loads(original), prove(10)["expected"])
        panel["lifecycles"][0]["reference"]["events"][0]["invitation"] = "private-marker"
        request.write_text(json.dumps(panel))
        result = self.invoke("--input", request, "--out", self.root, expected=1)
        self.assertNotIn("private-marker", result.stdout + result.stderr)
        self.assertEqual(path.read_bytes(), original)

    def test_timestamped_input_matches_replay_and_rejects_an_uncovered_publication(self):
        panel = fixture(6)
        request = self.root / "private.json"
        request.write_text(json.dumps(panel))
        self.invoke("--input", request, "--out", self.root)
        path = self.root / REPORT
        original = path.read_bytes()
        self.assertEqual(json.loads(original), prove(6)["expected"])
        panel["batches"][0]["windows"].pop()
        request.write_text(json.dumps(panel))
        self.invoke("--input", request, "--out", self.root, expected=1)
        self.assertEqual(path.read_bytes(), original)

    def test_private_panel_error_does_not_leak_or_replace_output(self):
        request = self.root / "private-marker.json"
        self.invoke("--input", request, expected=1)
        panel = fixture(4)
        request.write_text(json.dumps(panel))
        self.invoke("--input", request, "--out", self.root)
        path = self.root / REPORT
        original = path.read_bytes()
        self.assertEqual(json.loads(original), baseline(panel))
        self.invoke("--input", path, "--out", self.root, expected=1)
        for invalid in ('{"windows":[],"private-marker":3}', '{"windows":[],"windows":[]}', "null", None):
            if invalid is None:
                request.unlink()
            else:
                request.write_text(invalid)
            result = self.invoke("--input", request, "--out", self.root, expected=1)
            self.assertNotIn("private-marker", result.stdout + result.stderr)
            self.assertEqual(path.read_bytes(), original)
