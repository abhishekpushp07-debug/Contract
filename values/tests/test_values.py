"""Exercise new readings, uncertain evidence, and the private caller contract."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from decimal import localcontext
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from normalize.fixtures import sample
from pdftext import Reader
from tables import reopen
from values import normalize, replay, validate
from values.cli import main, REPORT, CASES
from values.fixtures import web, document, table, fixture
from values.proofs import prove


class Terms(TestCase):
    def test_exact_scale_and_tax_wording(self):
        with localcontext() as context:
            context.prec = 3
            value = normalize("₹31,04,08,006.00760 excluding GST", "estimate", "en-IN")
            self.assertEqual((value["amount"], value["scale"]), ("310408006.00760", 5))
            self.assertEqual((value["tax_basis"], value["tax_wording"]), ("net", "excluding GST"))
            self.assertEqual(normalize("0.00152 lakh", "amount", "unknown")["amount"], "152")
            self.assertIsNone(normalize("0.00152 lakh", "amount", "unknown")["currency"])
            foreign = normalize("EUR 384,100.65 inclusive of GST", "award", "en-IN")
            self.assertEqual((foreign["currency"], foreign["tax_basis"]), ("EUR", "gross"))

    def test_digit_trace_and_mixed_scripts(self):
        raw = "₹१,२५,०००.५०"
        item = normalize(raw, "emd", "hi-IN")
        self.assertEqual((item["raw"], item["amount"], item["scale"]), (raw, "125000.50", 2))
        self.assertEqual(item["digit_normalization"]["normalized"], "₹1,25,000.50")
        reading = replay(dict(sources=[web(("EMD", raw), locale="hi-IN")]))
        for field, value in item.items():
            self.assertEqual(reading["fields"]["emd"]["observations"][0][field], value)
        for text, locale in ((raw, "unknown"), (raw, "en-IN"), ("₹१,२५,००0.५०", "hi-IN"),
                             ("₹१२,५०,००", "hi-IN"), ("₹१२३,४५६", "hi-IN")):
            self.assertIsNone(normalize(text, "emd", locale)["amount"])
        self.assertEqual(normalize("२९ फरवरी २०२८", "issue_date", "hi-IN")["date"], "2028-02-29")
        self.assertEqual(normalize("०३/०४/२६", "purchase_start", "hi-IN")["state"], "ambiguous")
        self.assertIsNone(normalize("१२ मई 20२७", "inspection", "hi-IN")["date"])

    def test_no_cash_from_condition_or_malformed_grouping(self):
        for raw in ("₹1,2,300", "₹14,500,300", "₹1,50,00", "₹1,5000", "₹1,000.2.5", "₹2e6",
                    "2% of unknown", "100.1% of quoted value", "3–1 crore", "₹100 (two hundred)"):
            with self.subTest(raw=raw):
                self.assertIsNone(normalize(raw, "emd", "en-IN")["amount"])
        security = normalize("4.75% of estimated value", "security", "unknown")
        self.assertEqual((security["percent"], security["base"]), ("4.75", "estimated value"))
        self.assertIsNone(security["amount"])
        self.assertIsNone(normalize("Only for eligible MSE", "emd_exemption", "en-IN")["amount"])

    def test_zone_and_year_rollover(self):
        event = normalize("2028-01-01T00:16 IST", "receipt", "en-IN")
        self.assertEqual((event["utc_day_shift"], event["utc"]), (-1, "2027-12-31T18:46Z"))
        early = normalize("12:03 AM", "price_opening", {"portal_zone": "IST"})
        self.assertEqual((early["time"], early["utc_time"], early["zone_origin"]),
                         ("00:03", "18:33", "assumed"))
        self.assertIsNone(early["utc"])
        conflict = normalize("02/29/2028 1:14 PM UTC", "purchase_end",
                             dict(portal_zone="IST", date_order="MDY"))
        self.assertEqual(conflict["date"], "2028-02-29")
        self.assertIn("zone_conflict", conflict["warnings"])
        self.assertIsNone(conflict["utc"])
        self.assertIsNone(conflict["utc_time"])
        self.assertIsNone(normalize("30 November 2026", "receipt", "en-IN")["time"])

    def test_unknown_or_incomplete_calendar(self):
        for raw in ("31 June 2026", "29 February 2027", "00:30 AM", "13:00 PM", "24:00",
                    "midnight", "12:75", "03/04/2027", "13:00 PST", "01 May 2026 approx."):
            event = normalize(raw, "submission_end", "unknown")
            self.assertIn(event["state"], ("ambiguous", "unknown"))
            self.assertIsNone(event["utc"])
        self.assertEqual(normalize("1–2 June 2028", "inspection", "unknown")["end"], "2028-06-02")
        self.assertEqual(normalize("1–2 June 2028", "receipt", "unknown")["state"], "unknown")
        duration = normalize("within 7 working days from agreement", "delivery", {})
        self.assertEqual(duration["unit"], "working days")
        self.assertEqual(duration["anchor"], "agreement")
        self.assertIsNone(duration["deadline"])

    def test_request_bounds(self):
        for raw, role, locale in (("1", "anything", {}), ("2", "fee", {"currency": "??"}),
                                  ("1", "rate", {"portal_zone": "X"}), ("1"*513, "fee", {}),
                                  ("₹20\x00", "fee", "en-IN"), (120, "fee", {})):
            with self.assertRaises(ValueError):
                normalize(raw, role, locale)


class Evidence(TestCase):
    def test_purchase_receipt_and_both_openings(self):
        source = web(("Purchase End", "15 July 2028"), ("Submission End", "16 July 2028 14:45"),
                     ("Receipt", "14:44"), ("Technical Opening", "15:10"),
                     ("Tentative Price Opening", "16:45"), ("Estimate", "₹3.75 crore excluding GST"))
        report = replay(dict(sources=[source]))
        values = {role: g["observations"][0] for role, g in report["fields"].items()}
        self.assertEqual(values["purchase_end"]["date"], "2028-07-15")
        self.assertEqual(values["submission_end"]["date"], "2028-07-16")
        self.assertEqual([values[r]["time"] for r in ("submission_end", "receipt", "technical_opening",
                                                       "price_opening")], ["14:45", "14:44", "15:10", "16:45"])
        self.assertTrue(values["price_opening"]["tentative"])
        self.assertFalse(values["technical_opening"]["tentative"])
        self.assertEqual(values["estimate"]["tax_basis"], "net")
        self.assertFalse(report["alert_allowed"] or report["publication_allowed"] or report["network_started"])

    def test_exact_evidence_and_status(self):
        data = dict(sources=[document("Fee: ₹275.0", "Submission End: 09:25"),
                             web(("Tender Fee", "INR 275"), ("Submission End", "09:25"))])
        report = replay(data)
        for role in ("fee", "submission_end"):
            self.assertEqual(report["fields"][role]["status"], "consistent")
        reader = Reader(data["sources"][0]["input"]["source"])
        locator = report["fields"]["fee"]["observations"][0]["evidence"]
        self.assertEqual(reader.reopen(locator)["text"], "Fee: ₹275.0")
        locator["rectangles"][0]["box"][0] += 4
        with self.assertRaisesRegex(ValueError, "rectangles"):
            validate(data, report)

    def test_equivalent_instants_thresholds_and_conditions_keep_both_sources(self):
        printed = document("Receipt: 20 March 2026 15:00 IST", "Estimate: at least ₹500",
                           "EMD: conditional MSME waiver", "Technical Opening: 01 May 2026 00:10 IST")
        listed = web(("Receipt", "20 March 2026 09:30 UTC"), ("Estimate", "not less than INR 500"),
                     ("EMD", "Conditional MSME waiver"), ("Technical Opening", "30 April 2026 18:40 UTC"))
        groups = replay(dict(sources=[printed, listed]))["fields"]
        self.assertEqual({g["status"] for g in groups.values()}, {"consistent"})
        for group in groups.values():
            first, second = group["observations"]
            self.assertNotEqual(first["raw"], second["raw"])
            self.assertIn("rectangles", first["evidence"])
            self.assertIn("cell", second["evidence"])
        times = groups["receipt"]["observations"]
        self.assertEqual([x["zone"] for x in times], ["IST", "UTC"])
        self.assertEqual([x["utc"] for x in times], ["2026-03-20T09:30Z"]*2)
        self.assertEqual([x["threshold"] for x in groups["estimate"]["observations"]],
                         ["at least", "not less than"])
        self.assertEqual([x["condition"] for x in groups["emd"]["observations"]],
                         ["conditional MSME waiver", "Conditional MSME waiver"])

    def test_real_differences_in_terms_still_conflict(self):
        printed = document("Receipt: 20 March 2026 15:00 IST", "Estimate: at least ₹500",
                           "EMD: conditional MSME waiver", "Price Opening: tentative 20 May 2026 10:00 UTC",
                           "Security: 2% of quoted value", "Rate: ₹3 excluding GST",
                           "Fee: Approximately ₹800", "Award: USD 500")
        listed = web(("Receipt", "20 March 2026 09:31 UTC"), ("Estimate", "more than INR 500"),
                     ("EMD", "conditional MSE waiver"), ("Price Opening", "20 May 2026 15:30 IST"),
                     ("Security", "2% of estimated value"), ("Rate", "₹3 inclusive of GST"),
                     ("Fee", "₹800"), ("Award", "INR 500"))
        groups = replay(dict(sources=[printed, listed]))["fields"]
        self.assertEqual({k: v["status"] for k, v in groups.items()},
                         dict.fromkeys(("receipt", "estimate", "emd", "price_opening", "security",
                                        "rate", "fee", "award"), "conflict"))

    def test_comparison_of_incomplete_clocks_and_relative_periods(self):
        first = web(("Receipt", "16:30 IST"), ("Opening", "01:00 IST"),
                    ("Delivery", "within 11 days from order"), ("Purchase", "15 March 2028"))
        second = web(("Receipt", "11:00 UTC"), ("Opening", "19:30 UTC"),
                     ("Delivery", "within 11 working days from order"), ("Purchase", "15 March 2028 00:00"),
                     version="v2")
        groups = replay(dict(sources=[first, second]))["fields"]
        self.assertEqual(groups["receipt"]["status"], "consistent")
        self.assertEqual(groups["opening"]["status"], "changed")
        self.assertEqual(groups["delivery"]["status"], "changed")
        self.assertEqual(groups["purchase"]["status"], "changed")

    def test_footnote_and_table_location(self):
        data = dict(sources=[table("₹4600*", "₹230", below=["* Exempt for registered MSMEs"]),
                             web(("Fee", "₹230"), ("EMD", "₹4600"))])
        groups = replay(data)["fields"]
        self.assertEqual(groups["fee"]["status"], "consistent")
        self.assertEqual(groups["emd"]["status"], "conflict")
        reading = groups["emd"]["observations"][0]
        self.assertEqual(reading["qualifiers"][0]["text"], "* Exempt for registered MSMEs")
        original = reopen(data["sources"][0]["input"], reading["evidence"])
        self.assertEqual(original["text"], "₹4600*")
        self.assertIn("qualified_by_note", reading["warnings"])

    def test_uncertain_third_reading_cannot_hide_a_conflict(self):
        data = fixture(23)
        data["sources"].append(web(("Submission End", "03/04/26"), version="v2"))
        report = replay(data)
        group = report["fields"]["submission_end"]
        self.assertEqual(group["status"], "conflict")
        self.assertEqual(group["observations"][-1]["state"], "ambiguous")
        self.assertIn("ambiguous_date", [w["code"] for w in report["warnings"]])

    def test_scope_and_declaration_checks(self):
        base = web(("Tender Fee", "₹45"))
        proposals = [web(("Fee", "₹58"), version="v2", lot="2"),
                     dict(base, input=sample([("Fee", "₹58")]), version="v2"), base]
        for other in proposals:
            with self.assertRaises(ValueError):
                replay(dict(sources=[base, other]))
        for bad in [web(("Portal Time Zone", "IST"), ("Receipt", "00:00"), locale={"portal_zone": "UTC"}),
                    web(("Fee", "5"), ("Tender Fee", "15")), web(("Other", "12:00")),
                    web(("Receipt", "15:00"), ("Lot", "1")), document("Lot: 2", "EMD: ₹20")]:
            with self.assertRaises(ValueError):
                replay(dict(sources=[bad]))

    def test_invalid_access_and_receipts(self):
        for source in [table("₹40", "₹20"), document("Fee: ₹61")]:
            altered = deepcopy(source)
            altered["input"]["hash"] = "a"*64
            with self.assertRaises(ValueError):
                replay(dict(sources=[altered]))
            source["input"]["source"]["manifest"]["grants"][0]["readers"] = ["ocr"]
            with self.assertRaises(ValueError):
                replay(dict(sources=[source]))

    def test_persisted_cases_and_mapping(self):
        self.assertEqual(CASES["C058.19"], (19, 20))
        self.assertEqual([i for n in range(1, 26) for i in CASES[f"C058.{n:02}"]], list(CASES["all"]))
        with TemporaryDirectory() as temp:
            path = Path(temp) / REPORT
            for n in CASES["all"]:
                with self.subTest(n=n):
                    proof = prove(n)
                    path.write_text(json.dumps(proof, ensure_ascii=False, sort_keys=True), encoding="utf8")
                    record = json.loads(path.read_bytes(), object_pairs_hook=lambda p: dict(reversed(p)))
                    self.assertTrue(validate(record["fixture"], record["decision"]))
                    self.assertIn(n, CASES[record["pocket"]])
                    self.assertIn(record["case"], CASES)

    def test_private_cli_refuses_replacement_and_invalid_inputs(self):
        with TemporaryDirectory() as temp, redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            path = Path(temp) / "input"
            args = ["values", "normalize", "--input", str(path), "--out", temp]
            for bad in [b'{"sources":[],"sources":[]}', b'[]', b'{"sources":[NaN]}', b' '*(4194304+1)]:
                path.write_bytes(bad)
                self.assertEqual(main(args), 1)
            path.write_text(json.dumps(fixture(1)), encoding="utf8")
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(main, [args, args])), [0, 1])
            out = Path(temp) / REPORT
            self.assertEqual(out.stat().st_mode & 0o777, 0o600)
            self.assertTrue(validate(fixture(1), json.loads(out.read_bytes())))
