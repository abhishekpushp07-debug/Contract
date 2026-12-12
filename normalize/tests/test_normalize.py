"""Offline acceptance, boundary and generalization tests."""
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import localcontext
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from normalize import normalize
from normalize.cli import _CASES
from normalize.fixtures import fixture, sample
from normalize.proofs import prove, verify


def read(*rows):
    return normalize(sample(rows))


def price(text):
    return read(("Estimate", text))["fields"]["estimate"]


class Money(unittest.TestCase):
    def test_precision(self):
        with localcontext() as ctx:
            ctx.prec = 3
            item = price("₹999999999999999999.123456789 crore")
            self.assertEqual(item["amount"], "9999999999999999991234567.89")
            self.assertEqual(item["original_decimal"], "999999999999999999.123456789")
            self.assertNotIn("rounding", item)
            panel = sample([("Estimate", "INR 2.675")])
            panel["rounding"] = dict(places=2, mode="half_up")
            before = deepcopy(panel)
            estimate = normalize(panel)["fields"]["estimate"]
            self.assertEqual(estimate["amount"], "2.675")
            self.assertEqual(estimate["rounding"]["rounded"], "2.68")
            self.assertEqual(before, panel)
        for value in (True, -1, 10, 1.5):
            panel["rounding"]["places"] = value
            with self.assertRaises(ValueError):
                normalize(panel)

    def test_dialects(self):
        for raw, amount, currency in (
            ("EUR 2,480,020.00", "2480020.00", "EUR"), ("USD 1,00,000", "100000", "USD"),
            ("₹0.000000001 crore", "0.01", "INR"), ("three crore ten thousand", "30010000", None),
            ("GBP 1,214 (one thousand two hundred and fourteen only)", "1214", "GBP"),
            ("34.0 lakhs", "3400000", None),
        ):
            with self.subTest(raw=raw):
                value = price(raw)
                self.assertEqual((value["amount"], value["currency"]), (amount, currency))
        estimate = price("Approximately ₹4.45 to 6.52 crores GST   INCLUSIVE")
        self.assertEqual(estimate["tax_wording"], "GST   INCLUSIVE")
        self.assertEqual((estimate["minimum"], estimate["maximum"]), ("44500000", "65200000"))
        self.assertTrue(estimate["approximate"])

    def test_invalid_money(self):
        for value in ("4,8,700", "1,234,56,789", "-20", "+10", "1e4", "10–8 lakh",
                      "1.0000000001", "one two", "three thousand four lakh", "ten crore lakh",
                      "0.00 (zero unless)", "INRnil", "100% of quoted value", "5" * 19,
                      "9" * 513, "one thousand and", "one hundred hundred"):
            with self.subTest(raw=value):
                result = price(value)
                self.assertIsNone(result["amount"])
                self.assertEqual(result["state"], "unknown")
        self.assertEqual(price("as per NIT")["state"], "reference")
        self.assertEqual(price("0 (two hundred)")["state"], "conflict")

    def test_deposit_filter(self):
        for text in ("Nil", "₹0", "0.00", "INR zero"):
            self.assertTrue(read(("EMD", text))["zero_deposit"])
        for text in ("", "As per NIT", "Nil only for eligible firms", "0 (ten)", "Approximately 0",
                     "Not less than 0", "0.001", "INRnil", "2% of estimated value"):
            self.assertFalse(read(("EMD", text))["zero_deposit"])
        self.assertFalse(read(("Tender Fee", "Nil"))["zero_deposit"])
        for label, text in (("EMD Exemption", "Only for eligible bidders"),
                            ("EMD Exemption", "Refer NIT"), ("Bid Security", "2% of quoted value"),
                            ("Special bidders", "No deposit for Class A")):
            self.assertFalse(read(("EMD", "Nil"), (label, text))["zero_deposit"])
        inline = read(("EMD", "Exempt only for eligible MSME"))
        self.assertEqual(inline["fields"]["emd"]["state"], "conditional")
        self.assertFalse(inline["zero_deposit"])
        self.assertIsNone(inline["fields"]["emd"]["amount"])

    def test_phase_exit(self):
        report = read(("Estimate", "₹1.5 crore"), ("EMD", "₹60,000"),
                      ("EMD Exemption", "Only for eligible bidders"))
        self.assertEqual(report["fields"]["estimate"]["amount"], "15000000")
        self.assertEqual(report["fields"]["estimate"]["currency"], "INR")
        self.assertEqual(report["fields"]["emd"]["amount"], "60000")
        self.assertEqual(report["fields"]["emd_exemption"]["state"], "conditional")
        self.assertFalse(report["zero_deposit"])


class Dates(unittest.TestCase):
    def test_slash_dates_and_missing_parts(self):
        fmt = ("Date Format", "DD/MM/YYYY")
        for rows, reason in (
            ([("Submission End", "04/05/2027")], "ambiguous_date"),
            ([("Submission End", "04/05"), fmt], "missing_year"),
            ([("Submission End", "29/02/2027"), fmt], "invalid_date"),
            ([("Submission End", "2027-03-28 10:25")], "missing_timezone"),
            ([("Submission End", "17:30 IST")], "missing_date"),
            ([("Submission End", "2027-03-28 10:25 UTC"), ("Portal Time Zone", "IST")], "zone_conflict"),
        ):
            event = read(*rows)["fields"]["submission_end"]["time"]
            self.assertEqual(event["reason"], reason)
            self.assertIsNone(event["utc"])
        fields = read(fmt, ("Issue Date", "29/2/2028 00:10:30"), ("Portal Time Zone", "IST"))["fields"]
        event = fields["issue_date"]["time"]
        self.assertEqual(event["utc"], "2028-02-28T18:40:30Z")
        self.assertEqual(event["zone_evidence"], fields["portal_time_zone"]["evidence"])
        self.assertEqual(event["format_evidence"], fields["date_format"]["evidence"])

    def test_chronology_and_duration(self):
        report = read(("Submission End", "08/06/2028"), ("Date Format", "DD/MM/YYYY"),
                      ("Bid Opening", "01/06/2028"), ("Work Duration", "Within 60 calendar days"),
                      ("Contract Period", "until August"))
        self.assertEqual(report["held_for_review"], ["bid_opening", "submission_end"])
        self.assertEqual(report["fields"]["work_duration"]["basis"], "calendar")
        self.assertIsNone(report["fields"]["contract_period"]["unit"])


class Scope(unittest.TestCase):
    def test_untrusted_scope_and_content(self):
        panel = sample([("EMD", "Nil")])
        other = sample([("EMD", "Nil")], tenant="west")
        with self.assertRaises(ValueError):
            normalize(dict(panel, capture=other["capture"]))
        with self.assertRaises(ValueError):
            normalize(dict(panel, capture=dict(panel["capture"], sha256="0"*64)))
        with self.assertRaises(ValueError):
            read(("Processing Fee", "0"), ("Portal Processing Fee", "0"))
        for invalid, status in (
            (dict(panel, max_bytes=32), "input_limit"),
            (dict(panel, request=dict(panel["request"], official_id="GP-91")), "unparseable"),
            (sample([("Security", "Sign in")]), "unexpected_content"),
        ):
            report = normalize(invalid)
            self.assertEqual(report["status"], status)
            self.assertEqual(report["fields"], {})
            self.assertFalse(report["zero_deposit"])

    def test_evidence(self):
        panel = sample([("Vintage code", "  89  "), ("EMD", "  ₹85  ")], tenant="west")
        with patch("socket.socket", side_effect=AssertionError), patch("socket.getaddrinfo", side_effect=AssertionError):
            report = normalize(panel)
        self.assertEqual(report["unmapped"][0]["raw"], "  89  ")
        item = report["fields"]["emd"]
        self.assertEqual(item["raw"], "  ₹85  ")
        self.assertEqual(item["evidence"]["cell"], dict(table="detail", row=4, column=2))
        digest = sha256(b64decode(panel["capture"]["body_b64"])).hexdigest()
        self.assertEqual(item["evidence"]["sha256"], digest)
        self.assertEqual(item["evidence"]["source_key"], panel["capture"]["source_key"])
        self.assertEqual(report["source"]["tenant"], "west")

    def test_replays_and_controls(self):
        for n in range(1, 27):
            with self.subTest(n=n):
                check = prove(n)
                self.assertIn(n, _CASES[check["pocket"]])
                self.assertEqual(check["decision"], normalize(fixture(n)))
                self.assertTrue(check["mutation_detected"])
        altered = normalize(fixture(18))
        altered["fields"]["issue_date"]["time"]["date"] = "2027-05-04"
        with self.assertRaisesRegex(AssertionError, "Incorrect fields.issue_date.time.date"):
            verify(18, altered)
        self.assertEqual(_CASES["C038.02"], (2, 3))
        self.assertEqual(_CASES["C038.25"], (26,))

    def test_cli_bounds_and_exclusive_publish(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            path = folder / "source.json"
            out = folder / "run"
            command = [sys.executable, "-B", str(Path(__file__).resolve().parents[2] / "tenderctl"),
                       "normalize", "field", "--input", str(path), "--out", str(out)]

            def run(_):
                return subprocess.run(command, capture_output=True).returncode

            payload = json.dumps(fixture(26))
            for bad in (payload[:-1] + ',"identity":{}}', '{"capture":NaN}', " " * (2 * 1024**2 + 1)):
                path.write_text(bad, encoding="utf-8")
                self.assertEqual(run(None), 1)
                self.assertFalse(out.exists())
            path.write_text(payload, encoding="utf-8")
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(run, range(2))), [0, 1])
            target = out / "normalized-field.json"
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), normalize(fixture(26)))


if __name__ == "__main__":
    unittest.main()
