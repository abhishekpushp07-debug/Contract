"""L09.01 Documents, EMD and fees of a Bihar tender, from its public preview; misses capped for the
outcomes that end the detail phase; transport() turning a socket timeout into its timeout stop.
Synthetic previews only, every name, id and amount invented; no test touches a network (the
tripwire proves it)."""
import contextlib
from datetime import timedelta
import http.client
import io
import json
import socket
import urllib.error
import urllib.request

import _l06_support as f
from live import editions as ed
from live import eproc2 as p
from live import eproc2_export as ee
from live import eproc2_fetch as ef
from live import gepnic_export as ex
from live import gepnic_store as st

PRE = ef.PREVIEW
OFFICER = "DEALING-OFFICER-SENTINEL-0001"
PERSONAL = "PERSONAL-DATA-SENTINEL-4471"  # in uploader, user, payment mode and supporting document fields
REF_MARK = "STORED-REF-SENTINEL-9182"  # inside every stored-file reference of the fixed preview
WATER = ["Government of Bihar", "Demo Water Department", "Demo Chief Engineer", "Demo Water Division"]
ROADS = ["Government of Bihar", "Demo Roads Department", "Demo Roads Circle", "Demo Roads Division East"]
ORDER = [900006, 900008, 900002, 900001, 900007, 900004]  # open, not cancelled, newest published first
CAPTCHA = b"<html>please enter the captcha</html>"


def attach(name, ref, flag="Y", fields=None):
    """One rfqattachment item shaped as the portal lists it, with uploader and user fields that must
    never be read."""
    fields = fields if fields is not None else [
        {"shortName": "label", "value": "3", "dataFormat": "X"}, {"shortName": "file_name", "value": name},
        {"shortName": "attach_file", "value": ref}, {"shortName": "uploaded_by", "value": PERSONAL},
        {"shortName": "user_email", "value": PERSONAL + "@demo.invalid"}]
    return {"shortName": "rfqattachment", "isDownloadPossible": flag, "templategroupId": 33396, "templateFieldList": fields,
            "uploadedBy": PERSONAL, "userName": PERSONAL, "createdBy": {"name": PERSONAL}}


def payment(kind, amount, currency="INR", exempt="N", fields=None):
    """One rfqpayment item; its payment mode and supporting document carry the sentinel."""
    fields = fields if fields is not None else [
        {"shortName": "payment_type", "value": kind}, {"shortName": "amount", "value": amount, "dataFormat": "X.XX"},
        {"shortName": "payment_mode", "value": "Internet Payment Gateway(IPG),Challan|" + PERSONAL},
        {"shortName": "payment_currency", "value": currency}, {"shortName": "exemption_flag", "value": exempt},
        {"shortName": "supporting_doc", "value": "Scan by " + PERSONAL}]
    return {"shortName": "rfqpayment", "templategroupId": 33397, "templateFieldList": fields, "uploadedBy": PERSONAL}


def ref(n, stored="file.pdf", tail="|1000|label"):
    return f"33396/17973209797{n:02d}_{stored}{tail}"


R1 = "33396/1797320979780_" + REF_MARK + "-nit.pdf|10241|Demo NIT 41 R1.pdf"
R2 = "33396/1797320979781_" + REF_MARK + "-drawings.zip|1572864|Demo Drawings.zip"
R3 = "33396/1797320979782_" + REF_MARK + "-boq.xlsx|1572864|Demo BOQ Sheet.xlsx"
R4 = "33397/1797320979783_" + REF_MARK + "-plan.dwg"
TEMPLATES = [
    {"shortName": "rfqinfo", "templateFieldList": [{"shortName": "remarks", "value": "Demo remark"}]},
    attach("Demo NIT 41 R1.pdf", R1),
    attach("Demo Drawings.zip", R2, flag="N"),  # behind a sign-in or an NDA: ignored entirely
    payment("EMD", "92900"),
    attach("Demo BOQ Sheet.xlsx", R3),
    payment("Tender Fee", "5000"),
    attach("Demo  Site\tPlan.dwg", R4),
    payment("Tender Processing Fee", "1180"),
]
DOCS = (p.Doc("Demo NIT 41 R1.pdf", "pdf", 10241, R1), p.Doc("Demo BOQ Sheet.xlsx", "xlsx", 1572864, R3),
        p.Doc("Demo Site Plan.dwg", "dwg", None, R4))
PAY = p.Pay(92900, 5000, 1180, False)
STORED = {"estimate": 50391525, "offices": WATER,
          "docs": [["Demo NIT 41 R1.pdf", "pdf", 10241, R1], ["Demo BOQ Sheet.xlsx", "xlsx", 1572864, R3],
                   ["Demo Site Plan.dwg", "dwg", None, R4]],
          "pay": {"emd": 92900, "fee": 5000, "processing": 1180, "exempt": False}}
FEES_NOTE = "Tender fee ₹5,000 and processing fee ₹1,180, as published on Bihar eProcurement."
PORTAL_FILES = [{"name": "Demo NIT 41 R1.pdf", "kind": "pdf", "size": 10241},
                {"name": "Demo BOQ Sheet.xlsx", "kind": "xlsx", "size": 1572864},
                {"name": "Demo Site Plan.dwg", "kind": "dwg"}]
NONE = {"docs": [], "pay": {"emd": None, "fee": None, "processing": None, "exempt": None}}


def preview(tid, templates=(), offices=None, pac=50391525.0):
    chain = {"DealingOfficer": OFFICER}
    if offices:
        chain["OrgHirarchy"] = {str(i): n for i, n in enumerate(offices, 1)}
    return f.dump({"tenderid": tid, "tenderrefno": "X/1", "pacamt": pac, "pacVisibilityFlag": "Y",
                   "tenderPreviewMap": {"tenderType": "Open Tender", "creatorDetail": chain}, "templates": list(templates)})


FIXED = preview(900001, TEMPLATES, WATER)


def previews(given=None):
    """Routes for every candidate; `given` maps a tender id to a body, (status, body) or an exception."""
    given, out = given or {}, {}
    for tid in ORDER:
        body = given.get(tid, preview(tid, offices=WATER if tid == 900001 else ROADS))
        out[("POST", PRE + str(tid))] = body if isinstance(body, (tuple, BaseException)) else (200, body)
    return out


def asked(opener):
    return [c["url"].removeprefix(PRE) for c in opener.calls if c["url"].startswith(PRE)]


def at(hours):
    return f.Clock(f.NOW + timedelta(hours=hours))


def state(case, folder=None):
    return ef.load_state((folder or case.state) / "bihar.json")


def edition(folder):
    folder = folder / "bihar"
    return (folder / json.loads((folder / "current.json").read_text())["file"]).read_text()


def records(folder):
    return {r["id"]: r for r in json.loads(edition(folder))}


def tamper(case, details=None, **change):
    """Reseal the state with a change, as an attacker with write access could: the seal verifies."""
    path = case.state / "bihar.json"
    data = json.loads(path.read_bytes())["data"]
    if details is not None:
        data["details"] = data["details"] | details
    path.write_bytes(st._seal("bihar", data | change))
    return path


def docs_of(*items):
    return p.documents({"templates": list(items)})


class Fixed(f.Offline):
    def test_the_fixed_preview_gives_the_exact_documents_and_payments(self):
        found = p.detail(FIXED, 900001)
        self.assertEqual(found, p.Detail(900001, 50391525, tuple(WATER), DOCS, PAY))
        self.assertEqual(p.documents(FIXED), DOCS)  # its bytes or the decoded preview: the same
        self.assertEqual(p.documents(json.loads(FIXED)), DOCS)
        self.assertEqual(p.payments(json.loads(FIXED)), PAY)
        for secret in (PERSONAL, OFFICER):
            self.assertNotIn(secret, repr(found))

    def test_a_round_stores_the_exact_detail_and_the_edition_carries_the_exact_notes(self):
        code, summary, opener, _ = f.run(self.state, route=f.routes() | previews({900001: FIXED}), max_details=20)
        self.assertEqual((code, summary["status"], summary["details"], summary["detail_refused"]), (0, "written", 6, {}))
        details = state(self)["details"]
        self.assertEqual(details["900001"], STORED)
        self.assertEqual(details["900002"], {"estimate": 50391525, "offices": ROADS} | NONE)
        code, _ = ee.export(self.state, self.editions, f.NOW)
        self.assertEqual(code, 0)
        lot = records(self.editions)["bihar-900001"]["lots"][0]
        self.assertEqual(lot["notes"], [ee.NOTE.format(900001, "DWD/DEMO/001/2026-27"), ee.ESTIMATE_NOTE, FEES_NOTE])
        self.assertEqual(lot["portalFiles"], PORTAL_FILES)
        self.assertEqual((lot["estimate"], lot["emd"]), (50391525, 92900))

    def test_nothing_else_changes_the_notes_are_appended_in_order_with_the_documents_last(self):
        plain = self.dir / "plain"
        plain_editions = self.dir / "plain-editions"
        plain.mkdir()
        plain_editions.mkdir()
        f.run(plain, route=f.routes() | previews(), max_details=20)
        ee.export(plain, plain_editions, f.NOW)
        f.run(self.state, route=f.routes() | previews({900001: FIXED}), max_details=20)
        ee.export(self.state, self.editions, f.NOW)
        before, after = records(plain_editions), records(self.editions)
        self.assertEqual(sorted(before), sorted(after))
        old = before["bihar-900001"]
        lot = old["lots"][0]
        expected = old | {"lots": [lot | {"emd": 92900, "notes": lot["notes"] + [FEES_NOTE], "portalFiles": PORTAL_FILES}]}
        self.assertEqual(after["bihar-900001"], expected)
        self.assertEqual((old["division"], lot["estimate"], len(lot["notes"])), ("Demo Water Division", 50391525, 2))
        for other in ("bihar-900002", "bihar-900008"):
            self.assertEqual(after[other], before[other])

    def test_the_merged_edition_keeps_the_emd_and_the_notes(self):
        f.run(self.state, route=f.routes() | previews({900001: FIXED}), max_details=20)
        ee.export(self.state, self.editions, f.NOW)
        code, summary = ed.run(self.editions, ["bihar"], f.NOW)
        self.assertEqual((code, summary["status"], summary["exported"]), (0, "written", 3))
        merged = self.editions / json.loads((self.editions / "current.json").read_text())["file"]
        lot = next(r for r in json.loads(merged.read_text()) if r["id"] == "bihar-900001")["lots"][0]
        self.assertEqual((lot["emd"], lot["notes"][-1:], lot["portalFiles"]), (92900, [FEES_NOTE], PORTAL_FILES))


class Documents(f.Offline):
    def test_only_attachments_marked_exactly_Y_are_listed(self):
        items = [attach(f"Demo {i}.pdf", ref(i), flag=flag) for i, flag in
                 enumerate(("Y", "N", "y", "YES", True, None, 1, "Y ", "Y"))]
        self.assertEqual([d.name for d in docs_of(*items)], ["Demo 0.pdf", "Demo 8.pdf"])
        missing = attach("Demo 9.pdf", ref(9))
        del missing["isDownloadPossible"]
        self.assertEqual(docs_of(missing), ())
        for short in ("rfqAttachment", "RFQATTACHMENT", "rfqattachment ", "rfqpayment", None, ["rfqattachment"]):
            with self.subTest(short=short):
                self.assertEqual(docs_of(attach("Demo.pdf", ref(1)) | {"shortName": short}), ())

    def test_at_most_twelve_the_first_in_order_and_skipped_ones_do_not_count(self):
        many = [attach(f"Demo {i:02d}.pdf", ref(i)) for i in range(14)]
        self.assertEqual([d.name for d in docs_of(*many)], [f"Demo {i:02d}.pdf" for i in range(12)])
        bad = [attach("a/b.pdf", ref(98)), attach("Demo.pdf", "nope"), attach("Demo N.pdf", ref(97), flag="N")]
        self.assertEqual([d.name for d in docs_of(*bad, *many[:13])], [f"Demo {i:02d}.pdf" for i in range(12)])
        self.assertEqual(len(docs_of(*many[:11])), 11)
        self.assertEqual(p.MAX_DOCS, 12)

    def test_bad_names_are_skipped_alone(self):
        good = attach("Demo Good.pdf", ref(1))
        bads = ["", "   ", "a/b.pdf", "a\\b.pdf", "x" * 117 + ".pdf", "a\x00.pdf", "a\x7f.pdf", "a\x85.pdf",
                "\ud800.pdf", "a﻿.pdf", 5, None, ["a.pdf"], {"v": "a.pdf"}]
        for bad in bads:
            with self.subTest(bad=bad):
                self.assertEqual(docs_of(attach(bad, ref(2)), good), docs_of(good))
        self.assertEqual(docs_of(attach("x" * 116 + ".pdf", ref(2)))[0].name, "x" * 116 + ".pdf")  # 120: the limit
        self.assertEqual(docs_of(attach(" Demo \t Tab\n.pdf ", ref(2)))[0].name, "Demo Tab .pdf")  # whitespace collapsed
        fields = attach("a.pdf", ref(3))["templateFieldList"]
        for broken in ([x for x in fields if x["shortName"] != "file_name"], fields + [{"shortName": "file_name", "value": "b.pdf"}],
                       [x for x in fields if x["shortName"] != "attach_file"], fields + [{"shortName": "attach_file", "value": ref(4)}]):
            with self.subTest(broken=len(broken)):
                self.assertEqual(docs_of(attach("", "", fields=broken), good), docs_of(good))

    def test_bad_refs_are_skipped_alone(self):
        good = attach("Demo Good.pdf", ref(1))
        stem = "33396/1797320979780_"
        bads = ["", "x/1797320979780_a.pdf", "1234567890123/1797320979780_a.pdf", "33396/12345_a.pdf",
                "33396/12345678901234567_a.pdf", "33396/1797320979780a.pdf", stem, stem + "|5|a", stem + "a/b.pdf",
                stem + "a\\b.pdf", stem + "a" * 301, stem + "a.pdf|1|" + "x" * 600, stem + "a.pdf|12\n|x", stem + "a.pdf|1|\tx",
                stem + "a\x7f.pdf", stem + "a\x85.pdf", stem + "a﻿.pdf", stem + "a\ud800.pdf", " " + stem + "a.pdf",
                stem + "a.pdf\n", "/" + stem + "a.pdf", "../" + stem + "a.pdf", "33396//1797320979780_a.pdf", 5, None,
                [stem + "a.pdf"]]
        for bad in bads:
            with self.subTest(bad=bad):
                self.assertEqual(docs_of(attach("Demo.pdf", bad), good), docs_of(good))
        longest = stem + "a.pdf|1|" + "x" * (600 - len(stem + "a.pdf|1|"))
        self.assertEqual(docs_of(attach("Demo.pdf", longest))[0].ref, longest)  # 600: the limit
        self.assertEqual(docs_of(attach("Demo.pdf", stem + "a" * 300))[0].ref, stem + "a" * 300)
        self.assertEqual(docs_of(attach("Demo.pdf", "1/123456_a|/\\|"))[0].size, None)  # a tail may hold anything clean

    def test_the_size_is_a_positive_digit_string_up_to_2_31(self):
        def size(tail):
            return docs_of(attach("Demo.pdf", "33396/1797320979780_a.pdf" + tail))[0].size
        for tail, want in (("|1|x", 1), ("|492473|x", 492473), ("|0010|x", 10), ("|2147483648|x", 2 ** 31), ("|7", 7),
                           ("", None), ("|0|x", None), ("|-5|x", None), ("|1.5|x", None), ("|abc|x", None), ("||x", None),
                           ("|2147483649|x", None), ("|２|x", None), ("|٥|x", None), ("| 5|x", None), ("|", None)):
            with self.subTest(tail=tail):
                self.assertEqual(size(tail), want)

    def test_the_extension_allowlist(self):
        def kind(name):
            return docs_of(attach(name, ref(1)))[0].kind
        for ext in ("pdf", "xls", "xlsx", "doc", "docx", "zip", "rar", "dwg", "jpg", "jpeg", "png"):
            with self.subTest(ext=ext):
                self.assertEqual((kind("Demo." + ext), kind("Demo." + ext.upper())), (ext, ext))
        for name in ("Demo.exe", "Demo.html", "Demo.pdfx", "Demo.tar.gz", "Demo", "Demo.", "Demo.p df", "Demo.txt", "Demo.svg"):
            with self.subTest(name=name):
                self.assertEqual(kind(name), "file")
        self.assertEqual((kind("v1.2 Demo.PdF"), kind(".pdf")), ("pdf", "pdf"))
        self.assertEqual(p.DOC_KINDS, {"pdf", "xls", "xlsx", "doc", "docx", "zip", "rar", "dwg", "jpg", "jpeg", "png"})

    def test_a_missing_or_malformed_templates_list_gives_nothing_and_never_a_refusal(self):
        for templates in (None, {}, "x", 5, [None, 5, "x", [], {}], [{"shortName": "rfqattachment", "isDownloadPossible": "Y"}],
                          [attach("", "", fields="x")], [attach("", "", fields=[None, 5, [], {"shortName": ["x"]}, {"shortName": {}}])],
                          [payment("", "", fields=[None, {"shortName": []}, {"value": 5}])]):
            with self.subTest(templates=templates):
                body = f.dump({"tenderid": 5, "templates": templates})
                self.assertEqual(p.detail(body, 5), p.Detail(5, None, ()))
        self.assertEqual(p.detail(f.dump({"tenderid": 5}), 5), p.Detail(5, None, (), (), p.Pay()))


class Payments(f.Offline):
    def pay(self, *items):
        return p.payments({"templates": list(items)})

    def fixed(self):
        return [payment("EMD", "92900"), payment("Tender Fee", "5000"), payment("Tender Processing Fee", "1180")]

    def test_the_three_items_give_emd_fee_and_processing_fee(self):
        self.assertEqual(self.pay(*self.fixed()), p.Pay(92900, 5000, 1180, False))
        self.assertEqual(ee.fees_note({"emd": 92900, "fee": 5000, "processing": 1180, "exempt": False}), FEES_NOTE)

    def test_amounts_are_whole_rupees_rounded_half_up(self):
        for amount, want in (("92900.50", 92901), ("92900.5", 92901), ("92900.49", 92900), ("92900.00", 92900), ("0.50", 1),
                             ("0.49", 0), ("0", 0), ("1000000000000", 10 ** 12), ("999999999999.50", 10 ** 12),
                             ("1000000000000.49", 10 ** 12)):
            with self.subTest(amount=amount):
                self.assertEqual(self.pay(payment("EMD", amount)).emd, want)
                self.assertEqual(p.rupees(amount), want)

    def test_an_amount_that_is_not_a_plain_decimal_string_in_range_is_skipped(self):
        for bad in ("", "1,000", "1e5", "-5", " 5", "5 ", "5.", ".5", "5.123", "12345678901234", "9999999999999",
                    "1000000000000.50", "٥", "５", "5\n", 5000, 5000.0, True, None, ["5"]):
            with self.subTest(bad=bad):
                self.assertEqual(self.pay(payment("EMD", bad), payment("Tender Fee", "5000")), p.Pay(None, 5000, None, None))

    def test_a_non_inr_item_is_skipped(self):
        for currency in ("USD", "inr", " INR", "INR ", "", None, ["INR"]):
            with self.subTest(currency=currency):
                self.assertEqual(self.pay(payment("EMD", "92900", currency), payment("Tender Fee", "5000")),
                                 p.Pay(None, 5000, None, None))
        no_currency = payment("EMD", "92900")
        no_currency["templateFieldList"] = [x for x in no_currency["templateFieldList"] if x["shortName"] != "payment_currency"]
        self.assertEqual(self.pay(no_currency).emd, None)

    def test_a_type_named_twice_is_unknown_never_a_sum(self):
        fee, processing = payment("Tender Fee", "5000"), payment("Tender Processing Fee", "1180")
        self.assertEqual(self.pay(payment("EMD", "92900"), payment("EMD", "100"), fee, processing), p.Pay(None, 5000, 1180, None))
        self.assertEqual(self.pay(payment("EMD", "92900"), payment("EMD", "92900")).emd, None)  # even when equal
        self.assertEqual(self.pay(payment("EMD", "92900"), fee, fee, processing), p.Pay(92900, None, 1180, False))
        self.assertEqual(self.pay(payment("EMD", "92900"), payment("EMD", "100", "USD")).emd, None)  # which one is it?
        twice = payment("EMD", "92900")
        twice["templateFieldList"].append({"shortName": "amount", "value": "100"})
        self.assertEqual(self.pay(twice).emd, None)

    def test_an_unknown_type_is_ignored(self):
        for kind in ("Performance Security", "emd", "EMD ", "Tender fee", "", None, 5, ["EMD"]):
            with self.subTest(kind=kind):
                self.assertEqual(self.pay(payment(kind, "777"), payment(kind, "778"), *self.fixed()), p.Pay(92900, 5000, 1180, False))

    def test_the_exemption_comes_only_from_the_one_emd_item(self):
        for flag, want in (("Y", True), ("N", False), ("y", None), ("YES", None), ("", None), (None, None), (True, None)):
            with self.subTest(flag=flag):
                self.assertEqual(self.pay(payment("EMD", "0", exempt=flag)), p.Pay(0, None, None, want))
        self.assertEqual(self.pay(payment("Tender Fee", "5000", exempt="Y")).exempt, None)
        self.assertEqual(self.pay(payment("EMD", "bad", exempt="Y")).exempt, None)  # no EMD amount: no flag

    def test_indian_digit_grouping(self):
        for amount, want in ((0, "0"), (999, "999"), (1000, "1,000"), (12345, "12,345"), (99999, "99,999"),
                             (100000, "1,00,000"), (1234567, "12,34,567"), (10 ** 12, "10,00,00,00,00,000")):
            with self.subTest(amount=amount):
                self.assertEqual(ee.indian(amount), want)

    def test_the_fees_note(self):
        def note(fee, processing, exempt=None, emd=None):
            return ee.fees_note({"emd": emd, "fee": fee, "processing": processing, "exempt": exempt})
        self.assertEqual(note(5000, 1180), FEES_NOTE)
        self.assertEqual(note(5000, None), "Tender fee ₹5,000, as published on Bihar eProcurement.")
        self.assertEqual(note(None, 1180), "Processing fee ₹1,180, as published on Bihar eProcurement.")
        self.assertEqual(note(100000, 0, True, 0), "Tender fee ₹1,00,000 and processing fee ₹0, as published on Bihar "
                         "eProcurement. EMD exemption is allowed for eligible bidders; check the NIT.")
        self.assertEqual(note(5000, None, False, 1), "Tender fee ₹5,000, as published on Bihar eProcurement.")
        self.assertEqual(note(None, None, True, 0), "EMD exemption is allowed for eligible bidders; check the NIT.")
        self.assertIsNone(note(None, None, False, 0))
        self.assertIsNone(note(None, None, None, None))

    def test_an_exemption_with_no_fee_is_its_own_note_before_the_documents_and_never_twice(self):
        exempt = "EMD exemption is allowed for eligible bidders; check the NIT."
        alone = preview(900001, [payment("EMD", "0", exempt="Y"), attach("Demo NIT.pdf", ref(1, tail="|2048|x"))], WATER)
        both = preview(900002, [payment("EMD", "500", exempt="Y"), payment("Tender Fee", "5000")], ROADS)
        f.run(self.state, route=f.routes() | previews({900001: alone, 900002: both}), max_details=20)
        ee.export(self.state, self.editions, f.NOW)
        by = records(self.editions)
        self.assertEqual(by["bihar-900001"]["lots"][0]["notes"][1:], [
            ee.ESTIMATE_NOTE, exempt])
        self.assertEqual(by["bihar-900001"]["lots"][0]["portalFiles"], [{"name": "Demo NIT.pdf", "kind": "pdf", "size": 2048}])
        notes = by["bihar-900002"]["lots"][0]["notes"]
        self.assertEqual(notes[-1], "Tender fee ₹5,000, as published on Bihar eProcurement. " + exempt)
        self.assertEqual(" ".join(notes).count(exempt), 1)

    def test_an_exempt_emd_of_zero_is_exported_with_the_exemption_sentence(self):
        body = preview(900001, [payment("EMD", "0", exempt="Y"), payment("Tender Fee", "1234567")], WATER)
        f.run(self.state, route=f.routes() | previews({900001: body}), max_details=20)
        self.assertEqual(state(self)["details"]["900001"]["pay"], {"emd": 0, "fee": 1234567, "processing": None, "exempt": True})
        ee.export(self.state, self.editions, f.NOW)
        lot = records(self.editions)["bihar-900001"]["lots"][0]
        self.assertEqual(lot["emd"], 0)
        self.assertEqual(lot["notes"][1:], [ee.ESTIMATE_NOTE, "Tender fee ₹12,34,567, as published on Bihar eProcurement. "
                                            "EMD exemption is allowed for eligible bidders; check the NIT."])


class Sizes(f.Offline):
    def test_sizes_in_kb_rounded_up_and_mb_to_one_decimal_rounded_half_up(self):
        for size, want in ((1, "1 KB"), (1024, "1 KB"), (1025, "2 KB"), (10241, "11 KB"), (1048575, "1024 KB"),
                           (1048576, "1.0 MB"), (1310720, "1.3 MB"), (1572864, "1.5 MB"), (1205862, "1.1 MB"), (1205863, "1.2 MB"),
                           (2 ** 31, "2048.0 MB"), (None, "size not stated")):
            with self.subTest(size=size):
                self.assertEqual(ee.size_text(size), want)

    def test_the_portal_files_keep_the_kind_omit_an_unknown_size_and_never_carry_the_ref(self):
        files = ee.portal_files([["Demo Corrigendum", "file", None, R1], ["Demo.jpeg", "jpeg", 2048, R3]])
        self.assertEqual(files, [{"name": "Demo Corrigendum", "kind": "file"}, {"name": "Demo.jpeg", "kind": "jpeg", "size": 2048}])
        self.assertNotIn(REF_MARK, json.dumps(files))


class Corrupt(f.Offline):
    """One domain mutation: a stored detail that no round could have written makes the state corrupt;
    the round and the export refuse it and nothing changes."""
    def setUp(self):
        super().setUp()
        f.run(self.state, route=f.routes() | previews({900001: FIXED}), max_details=20)
        ee.export(self.state, self.editions, f.NOW)

    def refused(self, detail):
        path = tamper(self, details={"900001": detail})
        before, editions = path.read_bytes(), f.files(self.editions)
        with self.assertRaises(st.Corrupt):
            ef.load_state(path)
        code, summary, opener, _ = f.run(self.state, route=f.routes() | previews({900001: FIXED}), clock=at(1), max_details=20)
        self.assertEqual((code, summary["status"], summary["reasons"], opener.calls), (2, "refused", ["state-corrupt"], []))
        self.assertEqual(path.read_bytes(), before)
        code, summary = ee.export(self.state, self.editions, f.NOW)
        self.assertEqual((code, summary["reasons"]), (2, ["state-corrupt"]))
        self.assertEqual(f.files(self.editions), editions)

    def test_a_stored_document_with_a_bad_ref_or_thirteen_documents_is_corrupt(self):
        good = STORED["docs"][0]
        bads = [[[good[0], good[1], good[2], "33396/1797320979780_a/b.pdf|10241|x"]], [good[:3] + [good[3] + "\n"]],
                [good] * 13, [good[:3]], [good + ["x"]], [{"name": good[0]}], [[good[0], good[1], True, good[3]]],
                [[good[0], good[1], 10241.0, good[3]]], [[good[0], good[1], 10240, good[3]]], [[good[0], "PDF", 10241, good[3]]],
                [[good[0], "file", 10241, good[3]]], [["Demo  NIT.pdf", "pdf", 10241, good[3]]], [["a/b.pdf", "pdf", 10241, good[3]]],
                [[good[0], good[1], None, good[3]]], "x", None, {}]
        for bad in bads:
            with self.subTest(bad=bad):
                self.refused(STORED | {"docs": bad})

    def test_a_stored_pay_of_a_bad_shape_is_corrupt(self):
        pay = STORED["pay"]
        bads = [pay | {"emd": -1}, pay | {"fee": 10 ** 12 + 1}, pay | {"processing": True}, pay | {"emd": 1.5},
                pay | {"emd": "92900"}, pay | {"exempt": "Y"}, pay | {"exempt": 1}, pay | {"emd": None, "exempt": True},
                {k: v for k, v in pay.items() if k != "fee"}, pay | {"mode": "x"}, [], None, "x"]
        for bad in bads:
            with self.subTest(bad=bad):
                self.refused(STORED | {"pay": bad})

    def test_what_a_round_could_write_still_loads(self):
        twelve = [[f"Demo {i}.pdf", "pdf", 1000, ref(i)] for i in range(12)]
        tamper(self, details={"900001": STORED | {"docs": twelve}})
        self.assertEqual(len(state(self)["details"]["900001"]["docs"]), 12)
        edge = {"emd": 10 ** 12, "fee": 0, "processing": None, "exempt": None}
        tamper(self, details={"900001": STORED | {"pay": edge}})
        self.assertEqual(state(self)["details"]["900001"]["pay"], edge)


class OldShape(f.Offline):
    def test_a_detail_stored_before_l09_loads_exports_as_before_and_is_not_asked_again(self):
        f.run(self.state, route=f.routes() | previews(), max_details=20)
        old = {k: {"estimate": v["estimate"], "offices": v["offices"]} for k, v in state(self)["details"].items()}
        tamper(self, details=old)
        self.assertEqual(state(self)["details"], old)
        code, summary, opener, _ = f.run(self.state, route=f.routes() | previews({900001: FIXED}), clock=at(1), max_details=20)
        self.assertEqual((code, summary["status"], asked(opener), summary["details"]), (0, "written", [], 6))
        self.assertEqual(state(self)["details"], old)  # kept in its old shape
        code, _ = ee.export(self.state, self.editions, f.NOW + timedelta(hours=1))
        self.assertEqual(code, 0)
        lot = records(self.editions)["bihar-900001"]["lots"][0]
        self.assertEqual((lot["notes"][1:], "emd" in lot), ([ee.ESTIMATE_NOTE], False))
        half = {"900001": {"estimate": None, "offices": WATER, "docs": STORED["docs"]}}  # docs without pay loads too
        tamper(self, details=half)
        self.assertEqual(state(self)["details"]["900001"], half["900001"])


class Replay(f.Offline):
    def test_a_second_round_asks_nothing_and_changes_only_the_fetch_instant_and_a_second_export_nothing(self):
        route = f.routes() | previews({900001: FIXED})
        f.run(self.state, route=route, max_details=20)
        first = state(self)
        code, first_export = ee.export(self.state, self.editions, f.NOW)
        before = f.files(self.editions)
        code2, second_export = ee.export(self.state, self.editions, f.NOW)
        self.assertEqual((code, code2, first_export["changed"], second_export["status"]), (0, 0, True, "unchanged"))
        self.assertEqual(f.files(self.editions), before)
        code, summary, opener, _ = f.run(self.state, route=route, clock=at(1), max_details=20)
        self.assertEqual((code, summary["status"], asked(opener), len(opener.calls)), (0, "written", [], 4))
        second = state(self)
        self.assertEqual(second, first | {"fetched_at": "2026-12-20T07:00:00Z"})


class Personal(f.Offline):
    def test_no_personal_field_or_stored_ref_reaches_the_edition_stdout_or_stderr(self):
        out, err = io.StringIO(), io.StringIO()
        clock = f.Clock()
        opener = f.Opener(clock, f.routes() | previews({900001: FIXED}))
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(ef.main(["--state-dir", str(self.state)], opener=opener, sleep=clock.sleep, mono=clock.mono,
                                     clock=clock.clock), 0)
            self.assertEqual(ee.main(["--state-dir", str(self.state), "--editions-dir", str(self.editions),
                                      "--now", f.ISO]), 0)
            self.assertEqual(ed.main(["--editions-dir", str(self.editions), "--sources", "bihar", "--now", f.ISO]), 0)
        raw = (self.state / "bihar.json").read_text()
        merged = (self.editions / json.loads((self.editions / "current.json").read_text())["file"]).read_text()
        printed = out.getvalue() + err.getvalue()
        for secret in (PERSONAL, OFFICER, "Internet Payment Gateway", "Scan by"):
            for where, text in (("state", raw), ("edition", edition(self.editions)), ("merged", merged), ("printed", printed)):
                with self.subTest(secret=secret, where=where):
                    self.assertNotIn(secret, text)
        for secret in (REF_MARK, R1, R3, R4, "1797320979780", "33397/"):
            for where, text in (("edition", edition(self.editions)), ("merged", merged), ("printed", printed)):
                with self.subTest(secret=secret, where=where):
                    self.assertNotIn(secret, text)
        self.assertIn(REF_MARK, raw)  # the refs are stored, for a later archive
        self.assertIn('{"kind":"pdf","name":"Demo NIT 41 R1.pdf","size":10241}', edition(self.editions))  # the files, never their refs

    def test_of_a_template_item_only_the_allowed_fields_are_ever_read(self):
        read = {}

        class Watched(dict):
            def __init__(self, name, value):
                super().__init__(value)
                self.name = name
                read[name] = set()

            def get(self, key, default=None):
                read[self.name].add(key)
                return super().get(key, default)

            def __getitem__(self, key):
                read[self.name].add(key)
                return super().__getitem__(key)

            def __iter__(self):
                read[self.name].add("*")
                return super().__iter__()

            def items(self):
                read[self.name].add("*")
                return super().items()

            def values(self):
                read[self.name].add("*")
                return super().values()

        def watched(prefix, item):
            fields = [Watched(f"{prefix}:{x['shortName']}", x) for x in item["templateFieldList"]]
            return Watched(prefix, item | {"templateFieldList": fields})
        top = {"templates": [watched(f"t{i}", item) for i, item in enumerate(TEMPLATES) if item["shortName"] != "rfqinfo"]}
        self.assertEqual((p.documents(top), p.payments(top)), (DOCS, PAY))
        for name, keys in read.items():
            with self.subTest(name=name):
                if ":" not in name:
                    self.assertLessEqual(keys, {"shortName", "isDownloadPossible", "templateFieldList"})
                elif name.split(":")[1] in ("file_name", "attach_file", "payment_type", "amount", "payment_currency",
                                            "exemption_flag"):
                    self.assertLessEqual(keys, {"shortName", "value"})
                else:  # uploader, user, label, payment mode, supporting document: the name only, never the value
                    self.assertLessEqual(keys, {"shortName"})
        self.assertEqual(read["t1:file_name"], {"shortName", "value"})  # the check above really watched the reads
        self.assertEqual(read["t1:uploaded_by"], {"shortName"})
        self.assertEqual(read["t7:supporting_doc"], {"shortName"})


class SharedValidator(f.Offline):
    def test_the_shared_validator_accepts_a_whole_rupee_emd_in_range_only(self):
        f.run(self.state, route=f.routes() | previews({900001: FIXED}), max_details=20)
        ee.export(self.state, self.editions, f.NOW)
        record = records(self.editions)["bihar-900001"]
        lot = record["lots"][0]
        self.assertTrue(ex.valid(record))
        for good in (0, 92900, 10 ** 12):
            with self.subTest(good=good):
                self.assertTrue(ex.valid(record | {"lots": [lot | {"emd": good}]}))
        for bad in (-1, 10 ** 12 + 1, True, 1.5, "92900", None, float("nan")):
            with self.subTest(bad=bad):
                self.assertFalse(ex.valid(record | {"lots": [lot | {"emd": bad}]}))
        self.assertTrue(all(isinstance(n, str) for n in lot["notes"]))

    def test_the_shared_validator_checks_portal_files_like_lib_search(self):
        f.run(self.state, route=f.routes() | previews({900001: FIXED}), max_details=20)
        ee.export(self.state, self.editions, f.NOW)
        record = records(self.editions)["bihar-900001"]
        lot = record["lots"][0]
        one = {"name": "a.pdf", "kind": "pdf", "size": 1}
        self.assertTrue(ex.valid(record))
        self.assertFalse(any("Documents published" in n for n in lot["notes"]))
        self.assertNotIn(REF_MARK, json.dumps(record))
        good = ([one], [{"name": "a", "kind": "file"}], [one] * 12, [one | {"size": 0}], [one | {"size": 2 ** 31}],
                [{"name": "x" * 120, "kind": "zip"}])
        for files in good:
            with self.subTest(good=files):
                self.assertTrue(ex.valid(record | {"lots": [lot | {"portalFiles": files}]}))
        bad = ([], [one] * 13, "x", {"name": "a", "kind": "pdf"}, [None], [{"name": "x" * 121, "kind": "pdf"}],
               [one | {"name": ""}], [one | {"name": " a.pdf"}], [one | {"name": "a.pdf "}], [one | {"name": "a/b.pdf"}],
               [one | {"name": "a\\b.pdf"}], [one | {"name": "a\nb.pdf"}], [one | {"name": "a\x85b.pdf"}], [one | {"name": 5}],
               [one | {"kind": "exe"}], [one | {"kind": "PDF"}], [one | {"kind": None}], [one | {"size": 1.5}],
               [one | {"size": -1}], [one | {"size": 2 ** 31 + 1}], [one | {"size": True}], [one | {"size": "1"}],
               [one | {"ref": "x"}], [{"name": "a.pdf"}], [{"kind": "pdf"}])
        for files in bad:
            with self.subTest(bad=files):
                self.assertFalse(ex.valid(record | {"lots": [lot | {"portalFiles": files}]}))


# Part B: misses.

def misses_of(case):
    return state(case).get("detail_misses", {})


class Misses(f.Offline):
    def test_an_outage_of_many_rounds_never_drops_anyone(self):
        outcomes = [(403, b""), (503, b""), (429, b""), (401, b""), (302, b""), TimeoutError(), urllib.error.URLError("boom"),
                    (200, CAPTCHA), (200, b" " * (ef.DETAIL_CAP + 1)), (500, b""), (301, b""), (403, b""), (502, b""), (429, b"")]
        for n, outcome in enumerate(outcomes):
            route = f.routes() | {("POST", PRE + str(t)): outcome for t in ORDER}
            code, summary, opener, _ = f.run(self.state, route=route, clock=at(n), max_details=20)
            self.assertEqual((code, summary["status"], len(asked(opener))), (0, "written", 1))
            self.assertTrue(all(1 <= v <= 2 for v in misses_of(self).values()))
        self.assertEqual(misses_of(self), {str(t): 2 for t in ORDER})
        _, summary, opener, _ = f.run(self.state, route=f.routes() | previews(), clock=at(len(outcomes)), max_details=20)
        self.assertEqual((sorted(asked(opener)), summary["details"]), (sorted(str(t) for t in ORDER), 6))  # nobody was dropped
        self.assertNotIn("detail_misses", state(self))

    def test_a_tender_that_always_answers_403_settles_at_two_misses_at_the_back_of_the_queue(self):
        route = f.routes() | previews({900006: (403, b"")})
        seen = []
        for n in range(5):
            _, _, opener, _ = f.run(self.state, route=route, clock=at(n), max_details=20)
            seen.append(asked(opener))
        self.assertEqual(seen[0], ["900006"])
        self.assertEqual(seen[1], ["900008", "900002", "900001", "900007", "900004", "900006"])
        self.assertEqual(seen[2:], [["900006"]] * 3)
        self.assertEqual(misses_of(self), {"900006": 2})
        rows = f.rows()
        older = dict(rows[0], currenttenderid=900099, currenttenderrefno="DEMO/NEW/99",
                     currentTenderPublishDate=min(r["currentTenderPublishDate"] for r in rows) - 1000)
        route |= {("POST", f.LIST): (200, f.dump(rows + [older])), ("POST", PRE + "900099"): (200, preview(900099))}
        _, _, opener, _ = f.run(self.state, route=route, clock=at(5), max_details=20)
        self.assertEqual(asked(opener), ["900099", "900006"])  # a new tender, though older, goes first
        self.assertEqual(misses_of(self), {"900006": 2})

    def test_three_404s_or_parse_refusals_still_drop_a_tender_even_after_phase_ending_misses(self):
        seen = []
        for n in range(4):
            _, _, opener, _ = f.run(self.state, route=f.routes() | previews({900006: (404, b"")}), clock=at(n), max_details=20)
            seen.append(asked(opener))
        self.assertEqual((seen[1:], misses_of(self)), ([["900006"], ["900006"], []], {"900006": 3}))
        fresh = self.dir / "fresh"
        fresh.mkdir()
        for n, outcome in enumerate([(403, b""), (503, b""), (403, b""), b"[]"]):
            f.run(fresh, route=f.routes() | previews({900006: outcome}), clock=at(n), max_details=20)
        self.assertEqual(state(self, fresh)["detail_misses"], {"900006": 3})  # 1, 2, 2, then a refusal: 3
        _, _, opener, _ = f.run(fresh, route=f.routes() | previews(), clock=at(5), max_details=20)
        self.assertEqual(asked(opener), [])

    def test_the_queue_goes_by_miss_count_then_newest_published(self):
        f.run(self.state)
        tamper(self, detail_misses={"900006": 2, "900008": 1, "900001": 1})
        _, _, opener, _ = f.run(self.state, route=f.routes() | previews(), clock=at(1), max_details=20)
        self.assertEqual(asked(opener), ["900002", "900007", "900004", "900008", "900001", "900006"])

    def test_equal_publish_times_go_by_the_higher_id_first_with_no_miss_and_with_one(self):
        ids = [910005, 910002, 910009, 910001]
        rows = [dict(f.rows()[0], currenttenderid=i, currenttenderrefno=f"DEMO/EQ/{i}") for i in ids]  # one publish time
        route = f.routes() | {("POST", f.LIST): (200, f.dump(rows))}
        _, _, opener, _ = f.run(self.state, route=route | {("POST", PRE + str(i)): (404, b"") for i in ids}, max_details=20)
        self.assertEqual(asked(opener), ["910009", "910005", "910002", "910001"])
        self.assertEqual(misses_of(self), {str(i): 1 for i in ids})
        _, _, opener, _ = f.run(self.state, route=route | {("POST", PRE + str(i)): (200, preview(i)) for i in ids},
                                clock=at(1), max_details=20)
        self.assertEqual(asked(opener), ["910009", "910005", "910002", "910001"])

    def test_the_cap_is_two(self):
        self.assertEqual((ef.MISS_LIMIT, ef.ENDING_MISSES), (3, 2))
        misses = {"1": 2, "2": 1}
        for key in ("1", "2", "3"):
            ef._miss(misses, key, ending=True)
        ef._miss(misses, "2")
        self.assertEqual(misses, {"1": 2, "2": 3, "3": 1})


# Part B: transport.

class _Silent:
    """The file of a socket that served `head` and then timed out, as one whose timeout ran out."""
    def __init__(self, head):
        self.data, self.size = io.BytesIO(head), len(head)

    def _more(self):
        if self.data.tell() >= self.size:
            raise socket.timeout("timed out")

    def readline(self, limit=-1):
        self._more()
        return self.data.readline(limit)

    def read(self, n=-1):
        self._more()
        return self.data.read(n)

    def read1(self, n=-1):
        self._more()
        return self.data.read1(n)

    def readinto(self, buffer):
        self._more()
        return self.data.readinto(buffer)

    def flush(self):
        pass

    def close(self):
        pass


def fake_opener(head):
    """A real urllib opener whose connection gets a fake socket: no network, and every read past
    `head` raises socket.timeout at once, deterministically."""
    class Sock:
        def sendall(self, data):
            pass

        def makefile(self, mode, *args, **kwargs):
            return _Silent(head)

        def close(self):
            pass

    class Connection(http.client.HTTPConnection):
        def connect(self):
            self.sock = Sock()

    class Handler(urllib.request.HTTPHandler):
        handler_order = 100  # before the default HTTPS handler, which would really connect

        def http_open(self, request):
            return self.do_open(Connection, request)

        https_open = http_open
        https_request = urllib.request.HTTPHandler.http_request
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), Handler)


class Transport(f.Offline):
    URL = "http://fake.invalid/"

    def stop(self, opener):
        with self.assertRaises(ef.Stop) as stop:
            ef.transport(opener, urllib.request.Request(self.URL), 30, ef.CAP)
        return stop.exception.args

    def test_a_socket_timeout_before_the_status_line_is_the_timeout_stop(self):
        with self.assertRaises(TimeoutError):  # what the opener itself raises: a raw socket.timeout
            fake_opener(b"").open(urllib.request.Request(self.URL), timeout=30)
        self.assertEqual(self.stop(fake_opener(b"")), ("timeout",))
        self.assertEqual(self.stop(fake_opener(b"HTTP/1.1 200 OK\r\n")), ("timeout",))  # inside the headers

    def test_a_socket_timeout_inside_the_body_is_the_timeout_stop(self):
        self.assertEqual(self.stop(fake_opener(b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\nabc")), ("timeout",))

    def test_a_whole_answer_still_comes_through_and_other_errors_are_unchanged(self):
        opener = fake_opener(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello")
        self.assertEqual(ef.transport(opener, urllib.request.Request(self.URL), 30, ef.CAP), (200, b"hello"))

        class Raises:
            def __init__(self, error):
                self.error = error

            def open(self, request, timeout=None):
                raise self.error
        for error in (ConnectionResetError("reset"), urllib.error.URLError(TimeoutError()), ValueError("x")):
            with self.subTest(error=error), self.assertRaises(type(error)):
                ef.transport(Raises(error), urllib.request.Request(self.URL), 30, ef.CAP)

    def test_a_session_still_reports_the_timeout(self):
        clock = f.Clock()
        session = ef.Session(fake_opener(b""), clock.sleep, clock.mono, limit=30)
        with self.assertRaises(ef.Stop) as stop:
            session.call("GET", ef.ROBOTS)
        self.assertEqual(stop.exception.args, ("timeout",))


class Rotation(f.Offline):
    """Among tenders at 2 misses the lead is drawn afresh each round, so a newer tender that always
    ends the phase cannot starve an older one, at any cadence."""
    def fresh(self, name):
        folder = self.dir / name
        folder.mkdir()
        f.run(folder, route=f.routes() | previews({900006: (404, b""), 900001: (404, b"")}), max_details=20)
        path = folder / "bihar.json"
        data = json.loads(path.read_bytes())["data"]
        path.write_bytes(st._seal("bihar", data | {"detail_misses": {"900006": 2, "900001": 2}}))
        return folder

    def test_both_lead_a_fair_share_and_the_older_one_waits_a_bounded_number_of_rounds(self):
        route = f.routes() | previews({900006: (403, b""), 900001: (503, b"")})  # both always end the phase
        for step in (30, 60):
            with self.subTest(step=step):
                folder, leads = self.fresh(f"s{step}"), []
                for n in range(1, 49):
                    _, _, opener, _ = f.run(folder, route=route, clock=f.Clock(f.NOW + timedelta(minutes=step * n)), max_details=20)
                    leads.append(asked(opener))
                self.assertTrue(all(len(lead) == 1 for lead in leads))
                newer = "".join("n" if lead == ["900006"] else "o" for lead in leads)
                self.assertTrue(12 <= newer.count("o") <= 36, newer)
                self.assertLessEqual(max(map(len, newer.split("o"))), 6, newer)  # the older one is asked within 7 rounds
                self.assertEqual(state(self, folder)["detail_misses"], {"900006": 2, "900001": 2})

    def test_the_older_one_answering_is_stored_within_a_few_rounds_from_any_start(self):
        route = f.routes() | previews({900006: (403, b"")})
        for step in (30, 60):
            for start in range(6):
                with self.subTest(step=step, start=start):
                    folder = self.fresh(f"s{step}-{start}")
                    for n in range(1, 9):
                        clock = f.Clock(f.NOW + timedelta(minutes=step * (n + 8 * start)))
                        f.run(folder, route=route, clock=clock, max_details=20)
                        if "900001" in state(self, folder)["details"]:
                            break
                    self.assertIn("900001", state(self, folder)["details"])

    def test_the_draw_is_stateless_and_changes_with_the_ten_minute_window_only(self):
        rows = [p.Row(900006, "R", "T", 2, 2, 3, 3, False), p.Row(900001, "R", "T", 2, 1, 3, 3, False)]
        misses = {"900006": 2, "900001": 2}
        orders = {tuple(r.id for r in ef._queue(rows, misses, epoch)) for epoch in range(0, 600)}
        self.assertEqual(len(orders), 1)  # one window, one order
        orders = {tuple(r.id for r in ef._queue(rows, misses, 600 * w)) for w in range(64)}
        self.assertEqual(len(orders), 2)  # both orders happen
        self.assertEqual([r.id for r in ef._queue(rows, {"900006": 1, "900001": 1}, 600)], [900006, 900001])  # newest first
