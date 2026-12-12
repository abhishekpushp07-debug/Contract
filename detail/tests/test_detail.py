import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from detail import inspect
from detail.fixtures import fixture, sample, table
from detail.proofs import corrupt, prove, verify


def read(*rows):
    return inspect(sample(table(rows)))


def with_notice(value, day="2026-05-10", *, tenant="delta", official_id="CNL-007"):
    panel = sample(table([("Submission End", day)]))
    body = f"Notice Inviting Tender\nTender ID: {official_id}\nSubmission End: {value}"
    panel["nit"] = sample(body, notice=True, tenant=tenant, official_id=official_id)
    return panel


class DetailTests(unittest.TestCase):
    def test_deposit_exit(self):
        cases = ("  ", "Nil", "Refer to NIT")
        deposits = [read(("EMD", value))["fields"]["emd"] for value in cases]
        self.assertEqual([x["state"] for x in deposits], ["blank", "zero", "reference"])
        self.assertEqual([x["amount"] for x in deposits], [None, 0, None])
        self.assertEqual(sum(type(x["amount"]) is int and x["amount"] == 0 for x in deposits), 1)
        self.assertEqual([x["raw"] for x in deposits], list(cases))
        self.assertEqual(deposits[-1]["referral"], cases[-1])
        absent = read()
        self.assertNotIn("emd", absent["fields"])
        self.assertIn(dict(code="missing_field", field="emd"), absent["warnings"])

    def test_amounts_without_float_or_currency_guess(self):
        for raw, amount, currency in (
            ("₹ 2.50 lakh", 250000, "INR"), ("0.03 crores", 300000, None),
            ("USD 1,238,091.00", "1238091.00", "USD"), (" 0.00 ", 0, None),
            ("INR 3,12,34,56,789.60", "3123456789.60", "INR"), ("INR Nil", 0, "INR"),
            ("EUR 999999999999999.91", "999999999999999.91", "EUR"),
        ):
            with self.subTest(raw=raw):
                result = read(("EMD", raw), ("Offered Currency", "USD"))
                field = result["fields"]["emd"]
                self.assertEqual(field["amount"], amount)
                self.assertEqual(field["currency"], currency)

    def test_bad_or_conditional_deposit_does_not_become_zero(self):
        for raw in ("-", "Nil for MSMEs", "As per certificate", "0%", "1,23,45", "1,239,43,791",
                    "0.001", "0000000000000000", "N/A", "USD -40", "₹0 to ₹20", "1e9", "nil lakh"):
            with self.subTest(raw=raw):
                record = read(("EMD", raw))
                emd = record["fields"]["emd"]
                self.assertEqual(emd["raw"], raw)
                self.assertIsNone(emd["amount"])
                self.assertIn(dict(code="unknown_amount", field="emd"), record["warnings"])

    def test_labels_and_coordinates(self):
        body = table([(" Local office ", "नहर"), ("Local office", "east"), (" Tender Fee ", "₹4"),
                      ("Tender Status", "Submitted for review"), ("Contract Period", "third quarter")],
                     title="  Gate <5> & lot 04-A  ")
        with patch("socket.socket", side_effect=AssertionError), patch("socket.getaddrinfo", side_effect=AssertionError):
            report = inspect(sample(body))
        self.assertEqual(report["fields"]["title"]["value"], "  Gate <5> & lot 04-A  ")
        self.assertEqual([x["raw"] for x in report["unmapped"]], ["नहर", "east"])
        self.assertIsNone(report["fields"]["status"]["code"])
        self.assertIsNone(report["fields"]["contract_period"]["unit"])
        fee = report["fields"]["tender_fee"]
        self.assertEqual(fee["label"], " Tender Fee ")
        self.assertEqual(fee["evidence"]["cell"], dict(table="detail", row=5, column=2))
        self.assertEqual(fee["evidence"]["sha256"], hashlib.sha256(body.encode()).hexdigest())
        self.assertFalse(report["fetch_allowed"] or report["publication_allowed"])
        self.assertNotIn("body_b64", json.dumps(report))

    def test_ambiguous_fields(self):
        for rows in ([("EMD", "Nil"), ("EMD Amount", "900")],
                     [("Organization Chain", "A > B"), ("Issuing Office", "C")]):
            with self.assertRaises(ValueError):
                read(*rows)
        report = read(("Organization Chain", "A > B > C"))
        self.assertIsNone(report["fields"]["issuer_chain"]["office"])
        self.assertIn(dict(code="ambiguous_issuer", field="issuer_chain"), report["warnings"])

    def test_cross_source_and_content_guards(self):
        for field, wrong in (("source_key", "other"), ("url", "https://canals.example/elsewhere"),
                             ("sha256", "0"*64), ("processed_at", "2001-01-01T00:00:00Z")):
            panel = fixture(1)
            panel["capture"][field] = wrong
            with self.assertRaises(ValueError):
                inspect(panel)
        panel = fixture(1)
        panel["request"]["tenant"] = "another"
        with self.assertRaises(ValueError):
            inspect(panel)
        for field, wrong, status in (
            ("operation", "listing", "unsupported_operation"),
            ("official_id", "wrong", "unparseable"),
            ("official_id", "", "missing_official_id"),
            ("tenant", "", "missing_tenant"),
        ):
            panel = fixture(1)
            panel["request"][field] = wrong
            report = inspect(panel)
            self.assertEqual(report["status"], status)
            self.assertFalse(report["fields"])
        panel = fixture(1)
        panel["max_bytes"] = 4
        self.assertEqual(inspect(panel)["status"], "input_limit")

    def test_reject_incomplete_hidden_or_inaccessible_pages(self):
        body = table([("EMD", "Nil")])
        for page in (body[:-2], body + body, body.replace("<table>", "<table hidden>"),
                     body.replace("Nil", "Ni<span>l</span>"), body.replace("Nil", "&#0000;Nil"),
                     body.replace("Nil", "Nil&#xD800;"), body.replace("Nil", "N&#9i;l"),
                     "<h1>Login required</h1>" + body, body.replace("Nil", "C&#65;PTCHA"),
                     table([("EMD", " " * 8193)]), table([("Zone", "north")]*127)):
            with self.subTest(page=page[:40]):
                decision = inspect(sample(page))
                self.assertIn(decision["status"], ("unexpected_content", "unparseable"))
                self.assertFalse(decision["fields"])
                self.assertIsNone(decision["cutoff"])

    def test_partial_time_and_reversed_dates(self):
        for raw in ("3 March", "2026-01-11", "2026-01-11 12:32", "12:32 IST",
                    "2026-01-01 11:30 -00:00", "31 February 2026", "9/06/2026"):
            report = read(("Submission End", raw))
            self.assertIsNone(report["cutoff"])
            self.assertTrue(report["fields"]["submission_end"]["time"]["reason"])
        for start, end in (("5 April 2026", "4 April 2026"), ("2026-06-01 15:30", "2026-06-01 12:00"),
                           ("2026-06-01 13:00 UTC", "2026-06-01 15:00 IST")):
            report = read(("Submission Start", start), ("Submission End", end))
            self.assertIsNone(report["cutoff"])
            self.assertEqual(report["held_for_review"], ["submission_end", "submission_start"])
        report = read(("Bid Opening", "2026-05-10 11:00 UTC"), ("Submission End", "2026-05-10 12:00 UTC"))
        self.assertEqual(report["held_for_review"], ["bid_opening", "submission_end"])
        self.assertIsNone(report["cutoff"])

    def test_notice_binding_and_conflicts(self):
        exact = "2026-05-10 09:11:51 UTC"
        for scope in (dict(tenant="east"), dict(official_id="CNL-070")):
            with self.assertRaises(ValueError):
                inspect(with_notice(exact, **scope))
        result = inspect(with_notice(exact))
        self.assertEqual(result["cutoff"]["time"]["precision"], "second")
        self.assertEqual(result["cutoff"]["evidence"]["page"], 1)
        self.assertEqual(result["fields"]["submission_end"]["time"]["precision"], "day")
        for value in ("2026-05-11 09:11 UTC", "2026-05-10 09:11", "09:11 UTC"):
            report = inspect(with_notice(value))
            self.assertIsNone(report["cutoff"])
            self.assertEqual(report["held_for_review"], ["notice", "submission_end"])
        report = inspect(with_notice(exact, day="2026-05-10 09:20 UTC"))
        self.assertIsNone(report["cutoff"])
        panel = with_notice(exact)
        cap = panel["nit"]["capture"]
        text = base64.b64decode(cap["body_b64"])
        cap["body_b64"] = base64.b64encode(text + b"\f" + text).decode()
        with self.assertRaises(ValueError):
            inspect(panel)

    def test_agreement_at_shared_precision_retains_the_precise_source(self):
        for minute, second, expected in (
            ("2026-07-07 15:27 UTC", "2026-07-07 15:27:42 UTC", "2026-07-07T15:27:42Z"),
            ("2026-07-07 23:59 UTC", "2026-07-08 05:29:59 IST", "2026-07-07T23:59:59Z"),
            ("2026-07-08 00:00 +05:30", "2026-07-07 18:30:00 UTC", "2026-07-07T18:30:00Z"),
        ):
            for web, notice in ((minute, second), (second, minute)):
                with self.subTest(web=web, notice=notice):
                    report = inspect(with_notice(notice, day=web))
                    web_end, nit_end = report["fields"]["submission_end"], report["notice"]
                    self.assertEqual((web_end["raw"], nit_end["raw"]), (web, notice))
                    self.assertFalse(report["held_for_review"])
                    chosen = web_end if web == second else nit_end
                    self.assertEqual(report["cutoff"]["time"]["utc"], expected)
                    self.assertEqual(report["cutoff"]["time"]["precision"], "second")
                    self.assertEqual(report["cutoff"]["evidence"], chosen["evidence"])
                    self.assertEqual(report["cutoff"]["time"]["raw"], second)

    def test_distinct_zoned_minutes_or_explicit_seconds_conflict(self):
        for first, second in (
            ("2026-07-07 15:27 UTC", "2026-07-07 15:28:00 UTC"),
            ("2026-07-07 15:27 UTC", "2026-07-07 15:27:42 IST"),
            ("2026-07-07 23:59 UTC", "2026-07-08 05:30:00 IST"),
            ("2026-07-07 15:27 UTC", "2026-07-08 15:27:42 UTC"),
            ("2026-07-07 15:27:41 UTC", "2026-07-07 15:27:42 UTC"),
        ):
            for web, notice in ((first, second), (second, first)):
                with self.subTest(web=web, notice=notice):
                    report = inspect(with_notice(notice, day=web))
                    self.assertIsNone(report["cutoff"])
                    self.assertEqual(report["held_for_review"], ["notice", "submission_end"])
                    self.assertIn("notice_conflict", [x["code"] for x in report["warnings"]])

    def test_controls_have_specific_failure_reasons(self):
        for n in range(1, 27):
            with self.subTest(n=n):
                check = prove(n)
                self.assertEqual(check["pocket"], f"C029.{n-(n>8):02}")
                self.assertEqual(inspect(check["fixture"]), check["decision"])
                failed, action, reason = corrupt(n, check["fixture"], check["decision"])
                with self.assertRaises(AssertionError) as error:
                    verify(n, failed)
                self.assertEqual(str(error.exception), reason)
                self.assertIn(action, check["mutation_detected"])


class CommandTests(unittest.TestCase):
    def command(self, *args):
        root = Path(__file__).resolve().parents[2]
        return subprocess.run([sys.executable, "-B", root/"tenderctl", "detail", "inspect", *args],
                              cwd=root, capture_output=True, timeout=15)

    def test_cli_rejects_invalid_and_writes_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            path = out / "example.json"
            result = out / "tender-detail.json"
            for raw in ('{"request": {}, "request": {}}', "NaN", " " * (2 * 1024 * 1024 + 1)):
                path.write_text(raw)
                self.assertEqual(self.command("--input", path, "--out", out).returncode, 1)
                self.assertFalse(result.exists())
            path.write_text(json.dumps(fixture(13)))
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: self.command("--input", path, "--out", out), range(2)))
            self.assertEqual(sorted(r.returncode for r in results), [0, 1])
            self.assertEqual(json.loads(result.read_bytes()), inspect(fixture(13)))
            self.assertEqual(os.stat(result).st_mode & 0o077, 0)

    def test_paired_selector(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = ("--case", "C029.08", "--out", tmp)
            self.assertEqual(self.command(*args).returncode, 0)
            self.assertEqual(sorted(os.listdir(tmp)), ["P029.08", "P029.09"])
            self.assertEqual(self.command(*args).returncode, 1)
            self.assertEqual(self.command("--case", "C029.26", "--out", tmp).returncode, 2)
