"""Exercise role evidence, manifest scope, caller bounds and exact replay."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZipInfo

from documents import classify, validate
from documents.cli import CASES, REPORT, main
from documents.fixtures import fixture, panel, pdf, workbook
from documents.proofs import prove
from identity.model import MAX_INPUT, encode
from manifest import discover
from manifest.fixtures import BASE, detail, fixture as manifest_case, invitation, review


def one(body, name="attachment.bin", label="Attachment"):
    return classify(panel((label, name, body)))["documents"][0]


def amend(data, part, old, new):
    result = BytesIO()
    with ZipFile(BytesIO(data)) as source, ZipFile(result, "w") as target:
        for name in source.namelist():
            value = source.read(name)
            if name == part:
                if old not in value:
                    raise AssertionError("Edit did not match")
                value = value.replace(old, new)
            target.writestr(ZipInfo(name), value)
    return result.getvalue()


TABLE = [["Item description", "Qty", "Unit", "Unit price"], ["Lay paving", 12, "m2", 900]]


class DocumentTests(unittest.TestCase):
    def test_combined_and_eligibility(self):
        source = panel(("Attachment", "volume.pdf",
                        pdf(["Notice Inviting Tender"], ["Particular Conditions"])),
                       ("BOQ", "rates.xlsx",
                        workbook(("Qualification", [["Certificate"], ["Registration"]]))))
        initial = encode(source)
        report = classify(source)
        volume, certificates = report["documents"]
        self.assertEqual(volume["roles"], ["nit", "specific_conditions"])
        self.assertEqual([e["page"] for e in volume["evidence"]], [1, 2])
        self.assertEqual(certificates["roles"], ["eligibility_annexure"])
        self.assertFalse(certificates["pricing_boq_supported"])
        self.assertEqual(certificates["conflicts"][0]["label"], "BOQ")
        self.assertEqual(report["review_queue"], [certificates["document_id"]])
        self.assertFalse(any(report[k] for k in ("publication_allowed", "fetch_allowed", "download_allowed")))
        self.assertNotIn("body_b64", encode(report))
        self.assertEqual(initial, encode(source))
        volume["evidence"][0]["page"] = 2
        with self.assertRaisesRegex(ValueError, "does not match"):
            validate(source, report)

    def test_same_page_and_repeated_evidence(self):
        doc = one(pdf(["Nit", "Section: SPECIAL CONDITIONS", "Section: Notice Inviting Tender"]))
        self.assertEqual(doc["roles"], ["nit", "specific_conditions"])
        self.assertEqual([e["line"] for e in doc["evidence"]], [1, 2, 3])
        self.assertEqual(doc["evidence"][1]["raw"], "Section: SPECIAL CONDITIONS")

    def test_candidates_require_independent_support(self):
        doc = one(b"Contents\nDrawing .... 7\nSection: SBD .... 12\nBOQ .... 36\fStandard Bidding Document")
        self.assertEqual(doc["roles"], ["sbd"])
        self.assertEqual(doc["candidates"], ["drawing", "boq"])
        self.assertFalse(doc["pricing_boq_supported"])
        self.assertTrue(doc["needs_review"])
        for body in (b"Do not submit a BOQ", b"Refer to NIT", b"Drawing not included",
                     b"Notice Inviting Tender withdrawn", b"Contents\nSBD .... cancelled"):
            with self.subTest(body=body):
                doc = one(body, "BOQ.xlsx", "BOQ")
                self.assertEqual(doc["status"], "unknown")
                self.assertTrue(doc["needs_review"])

    def test_native_title(self):
        name = "संक्षिप्त निविदा सूचना"
        doc = one(pdf([]), name + ".pdf")
        self.assertEqual(doc["roles"], [])
        self.assertEqual(doc["candidates"], ["short_notice"])
        self.assertEqual(doc["evidence"][0]["reference_id"], doc["references"][0]["reference_id"])
        self.assertEqual(one(name.encode())["roles"], ["short_notice"])

    def test_independent_worksheets(self):
        data = workbook(("Eligibility", [["Turnover certificate"]]), ("East rates", TABLE))
        doc = one(data, "nominal.pdf")
        self.assertEqual(doc["format"], "xlsx")
        self.assertEqual(doc["roles"], ["eligibility_annexure", "boq"])
        self.assertEqual(doc["evidence"][1]["sheet"], 2)
        self.assertEqual(doc["evidence"][1]["name"], "East rates")
        self.assertEqual(doc["evidence"][1]["sha256"], sha256(data).hexdigest())

    def test_price_columns_and_eligible_content(self):
        for name, rows in (("Quantities", TABLE[:1]), ("BOQ", [["Item", "Quantity"], ["Cable", 10]]),
                           ("BOQ", [TABLE[0], ["Cable", "TBD", "m", 7]]),
                           ("BOQ", [TABLE[0], ["Cable", 3, "m", "=A1"]]),
                           ("Experience statement", TABLE), ("BOQ", [TABLE[0], ["Cable", 3]]),
                           ("Qualification", TABLE), ("BOQ", [["Certificate"], ["Turnover"]])):
            with self.subTest(name=name, rows=rows):
                self.assertFalse(one(workbook((name, rows)), "boq.xlsx", "BOQ")["pricing_boq_supported"])

    def test_work_history_does_not_supply_bid_prices(self):
        columns = ["Description of work", "Quantity", "Unit rate"]
        historical = [columns, ["Completed harbour contract under 2021 award", 410, 36],
                       ["Planting works executed in 2023", 115, 12]]
        for name, rows in (("Previously Completed Works", historical),
                           ("PRICE HISTORY", TABLE), ("Past-Performance Rates", TABLE),
                           ("Prior_Contracts", TABLE), ("Historical quantities", TABLE),
                           ("Similar work items", TABLE), ("Unidentified", TABLE),
                           ("BOQ", historical), ("Rates", [columns, ["Lay paving", 42, 3],
                                                           ["Prior road contract", 200, 17]])):
            with self.subTest(name=name):
                doc = one(workbook((name, rows)), "past-performance.xlsx", "Eligibility Annexure")
                self.assertFalse(doc["pricing_boq_supported"])
                self.assertNotIn("boq", doc["roles"])
                self.assertTrue(doc["needs_review"])

    def test_history_sheet_does_not_suppress_independent_current_boq(self):
        historical = ("Completed contracts", TABLE)
        current = ("Lot 3 price schedule", TABLE)
        certificates = ("Eligibility", [["Certificate"], ["Turnover"]])
        for sheets, position in (((historical, current, certificates), 2),
                                 ((current, certificates, historical), 1)):
            doc = one(workbook(*sheets), "experience.xlsx", "Eligibility Annexure")
            self.assertEqual(set(doc["roles"]), {"boq", "eligibility_annexure"})
            self.assertTrue(doc["pricing_boq_supported"])
            evidence, = [e for e in doc["evidence"] if e["role"] == "boq"]
            self.assertEqual((evidence["name"], evidence["sheet"]), (current[0], position))

    def test_buyer_materials_do_not_turn_installation_into_past_work(self):
        headings = ["Description of work", "Quantity", "Unit rate"]
        history = ("Previous contract rates", [headings, ["Completed lighting project in 2021", 12, 30]])
        checks = ("Eligibility", [["Certificate"], ["Electrical registration"]])
        for item in ("Install and commission pumps delivered by the buyer",
                     "Test and connect switchgear supplied by the department",
                     "Installation of owner-supplied equipment",
                     "Inspect and mount valves delivered to site",
                     "Cables to be delivered at site"):
            with self.subTest(item=item):
                offer = ("Current bid prices", [headings, [item, 8, 1650], ["Lay new cables", 67, 11]])
                doc = one(workbook(history, checks, offer), "past-work.xlsx", "Eligibility Annexure")
                self.assertEqual(doc["roles"], ["eligibility_annexure", "boq"])
                self.assertTrue(doc["pricing_boq_supported"])
                self.assertEqual([(e["sheet"], e["role"]) for e in doc["evidence"]],
                                 [(2, "eligibility_annexure"), (3, "boq")])
                self.assertEqual(doc["evidence"][1]["sample"][0], item)

    def test_completed_goods_are_not_current_installation_tasks(self):
        columns = ["Description of work", "Quantity", "Unit rate"]
        for history in ("Pumps delivered to the buyer in 2021", "Pumps delivered by the buyer",
                        "Supplied switchgear to the authority", "Previously delivered motors",
                        "Install motors delivered by buyer under prior contract",
                        "Install motors delivered by buyer under 2021 award"):
            with self.subTest(history=history):
                doc = one(workbook(("Current bid prices", [columns, [history, 2, 870]])))
                self.assertFalse(doc["pricing_boq_supported"])
                self.assertTrue(doc["needs_review"])

    def test_unsupported_documents_yield_no_partial_roles(self):
        book = workbook(("Rates", TABLE), ("Terms", [["Notes"]]))
        sheet = "xl/worksheets/sheet2.xml"
        pdf_data = pdf(["NIT"], ["SBD"])
        for body in (b"PK\x03\x04broken", b"%PDF-broken\n(NIT) Tj", pdf_data[:-10],
                     pdf_data.replace(b"/Type /Page ", b"/Type /Fake "), pdf_data.replace(b" Tj", b" XX"),
                     amend(book, sheet, b"<t>Notes</t>", b"<f>3+2</f>"),
                     amend(book, sheet, b"<worksheet ", b"<!DOCTYPE worksheet><worksheet "),
                     amend(book, "xl/workbook.xml", b'Terms', b'RATES'),
                     amend(book, "xl/_rels/workbook.xml.rels", b"worksheets/", b"http://x/")):
            doc = one(body)
            self.assertEqual(doc["roles"], [])
            self.assertIn("unreadable_layout", doc["warnings"])

    def test_manifest_boundary(self):
        for n in (17, 19, 20, 22, 23, 26):
            report = classify(dict(manifest=manifest_case(n), processed_at="2026-04-11T12:00:00Z"))
            for doc in report["documents"]:
                self.assertIsNone(doc["format"])
                self.assertFalse(doc["roles"])
                self.assertFalse(doc["evidence"])
                self.assertIn(doc["document_id"], report["review_queue"])

    def test_repeated_bytes_scoped_by_lot_and_review(self):
        descriptor = " | file=item.pdf | url=" + BASE + "item.pdf"
        base = dict(invitation=invitation(), details=[detail(
            ("Attachment", "Group 1" + descriptor), ("Attachment", "Group 2" + descriptor))])
        docs = discover(base)["documents"]
        base["reviews"] = [review(d, retrieved=True, contents=pdf(["NIT"])) for d in docs]
        source = dict(manifest=base, processed_at="2026-05-01T05:00:00Z")
        left, right = classify(source)["documents"]
        self.assertNotEqual(left["document_id"], right["document_id"])
        self.assertEqual(left["evidence"][0]["sha256"], right["evidence"][0]["sha256"])
        base["select"] = "2"
        self.assertEqual(classify(source)["documents"], [right])
        base["reviews"][1]["revision_id"] = left["revision_id"]
        with self.assertRaisesRegex(ValueError, "Unbound"):
            classify(source)

    def test_receipt_source_and_time_bindings(self):
        for change in ("digest", "tenant", "clock", "review", "extra", "size"):
            source = fixture(1)
            manifest = source["manifest"]
            if change == "digest":
                manifest["reviews"][0]["attempts"][0]["sha256"] = "1" * 64
            elif change == "tenant":
                manifest["details"][0]["request"]["tenant"] = "north"
            elif change == "clock":
                source["processed_at"] = "2026-04-05T07:59:59Z"
            elif change == "review":
                manifest["reviews"][0]["access"] = "official_link_only"
            elif change == "extra":
                source["roles"] = ["boq"]
            else:
                manifest["reviews"][0]["citation"] = "a" * MAX_INPUT
            with self.subTest(change=change), self.assertRaises(ValueError):
                classify(source)

    def test_meeting_clock(self):
        body = b"Minutes of Pre-bid Meeting\nMeeting: 2026-02-01T14:30:00Z\nBuyer answer: Yes"
        doc = one(body)
        self.assertEqual(doc["evidence"][0]["meeting_at"], "2026-02-01T14:30:00Z")
        with self.assertRaisesRegex(ValueError, "meeting"):
            one(body.replace(b"2026", b"2028"))
        self.assertNotIn("meeting_at", one(b"Pre-bid meeting minutes")["evidence"][0])

    def test_audit_scope_duplicates_and_denominator(self):
        source = fixture(26)
        source["audit"] = [source["audit"][0], source["audit"][-1]]
        self.assertEqual(classify(source)["audit"]["accuracy"], "1/2")
        for change in ("duplicate", "digest", "role", "revision"):
            trial = deepcopy(source)
            record = trial["audit"][0]
            if change == "duplicate":
                trial["audit"].append(record)
            elif change == "digest":
                record["sha256"] = "0"*64
            elif change == "role":
                record["roles"] = ["new_unknown"]
            else:
                record["revision_id"] = trial["audit"][1]["revision_id"]
            with self.subTest(change=change), self.assertRaises(ValueError):
                classify(trial)
        del source["audit"]
        self.assertIsNone(classify(source)["audit"]["accuracy"])

    def test_selectors_and_proof_replays(self):
        self.assertEqual(CASES["C042.15"], (15, 16))
        self.assertEqual([n for i in range(1, 26) for n in CASES[f"C042.{i:02}"]], list(range(1, 27)))
        for i in CASES["all"]:
            with self.subTest(i=i):
                result = prove(i)
                self.assertIn(i, CASES[result["pocket"]])
                self.assertEqual(result["input_sha256"], sha256(encode(result["fixture"]).encode()).hexdigest())
                self.assertEqual(result["replay"], "pass")

    def test_exclusive_cli_and_invalid_input(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(temp)
            source = root / "panel.json"
            target = root / "out"
            argv = ["documents", "classify", "--input", str(source), "--out", str(target)]
            for text in ('{"manifest":null,"manifest":{}}', " "* (MAX_INPUT+1), '{"manifest":NaN}'):
                source.write_text(text, encoding="utf-8")
                self.assertEqual(main(argv), 1)
                self.assertFalse(target.exists())
            source.write_text(encode(fixture(1)), encoding="utf-8")
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(main, [argv, argv])), [0, 1])
            path = target / REPORT
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(path.read_bytes()), classify(fixture(1)))
            self.assertEqual(main(argv), 1)
