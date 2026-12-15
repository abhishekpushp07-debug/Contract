"""B19 group 3 (bulletins and issuers): A, B and A-prime runs on a synthetic bulletin, notices, districts and rows."""
from v3.b19 import bulletins as B
from v3.b19 import fixtures as F
from v3.b19.common import Ledger, digest
from v3.b19.tests.base import B19Case

D11 = "6aeeac28b3b2cdcd00180ff033c217b0548a3b7c5b781b0582704113938166e7"
D12 = "235790ad11e7c32ad3cd7d947eac16eba8e3be73e17c1a84addb1c3e19ffa516"
D13 = "32aeb783d077adef844c2500aa006f0b850e8c024bfe3e80ecadaed43ec594a5"
D14 = "145f4238fe5001b195bc8617b22ac84ac39f9adbff5a613ade89c6932bc34d00"
D15 = "d3cc1027420d40bcd594be6c7d3400d9112d20260bc9f80478b07e67c014f009"
DG3 = "58d016080165c3a8395f4b8d1e2116a52e043ab8447d257111df10c23e3856ad"


def run_11(footer_below_row20=False):
    return B.walk_bulletin(F.bulletin_pages(footer_below_row20))


def run_12(receipt="04.12.2026"):
    return B.sealed_quotation(F.svc_quotation(receipt), F.ISSUERS)


def run_13(kolkata_to_municipal=False):
    return B.inspect_districts(F.district_links(kolkata_to_municipal))


def run_14(gorsha_same_subject=False):
    return B.index_archive(F.birbhum_archive(gorsha_same_subject))


def run_15(cancel_in_documents_cell=False):
    return B.utility_rows(F.utility_html(cancel_in_documents_cell), F.UTILITY_FILES, F.UTILITY_URL)


def run_g3(drop_page=None):
    return B.district_pagination(F.district_archive_pages(drop_page), run_11()["records"])


class TestB19_11(B19Case):
    """B19.11 All 20 first-page rows keep their own issue and receipt dates and files; the stale footer is ignored."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual((out["per_page"], out["pages_declared"], out["missing_pages"]), ({1: 20, 2: 5}, 2, []))
        first = [r for r in out["records"] if r["page"] == 1]
        self.assertEqual([r["serial"] for r in first], list(range(1, 21)))
        self.assertEqual(first[6], {"page": 1, "serial": 7, "memo": F.SVC_MEMO, "department": "Home & Hill Affairs",
                                    "issued": "2026-11-30", "receipt": "2026-12-04",
                                    "file": F.BULLETIN + "/files/p1-07.pdf"})
        self.assertEqual(len({r["file"] for r in first}), 20)
        self.assertEqual((out["template_dates"], out["ignored"]), (["2019-03-14"], []))
        self.assertNotIn("2019-03-14", [d for r in out["records"] for d in (r["issued"], r["receipt"])])
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(footer_below_row20=True)
        self.assertEqual(out["ignored"], [{"page": 1, "text": F.STALE_FOOTER}])
        self.assertEqual(out["per_page"], {1: 20, 2: 5})
        self.assertEqual(out["records"], original["records"])  # row 20 keeps its own dates, no 21st record
        self.assertEqual([r for r in out["records"] if r["serial"] == 20][0]["receipt"], "2026-12-21")
        self.assertEqual(out["template_dates"], ["2019-03-14"])

    def test_a_replay(self):
        again = self.assert_replay("b19-11", run_11, D11)
        self.assertEqual(again["per_page"][1], 20)


class TestB19_12(B19Case):
    """B19.12 Vigilance quotation maps to its parent department and own receipt date; a receipt not after issue is held."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual(out, {"memo": F.SVC_MEMO, "issuer": "ISS-SVC", "department": F.HOME, "issued": "2026-11-30",
                               "receipt": "2026-12-04T15:00",
                               "addressee": "The Secretary, West Bengal State Vigilance Commission",
                               "receipt_clause": "Sealed quotations will be received up to 04.12.2026 till 15:00 hrs."})
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        register = B.NoticeRegister(self.tmpdir() / "notices.jsonl")
        self.assertEqual(register.record(F.svc_quotation(), F.ISSUERS)["outcome"], "written")
        sibling = register.record(F.OTHER_QUOTATION, F.ISSUERS)["record"]
        before = register.ledger.bytes()
        out = register.record(F.svc_quotation(receipt="30.11.2026"), F.ISSUERS)
        self.assertEqual((out["outcome"], out["reason"]), ("held", "receipt-not-after-issue"))
        self.assertEqual(out["detail"], {"memo": F.SVC_MEMO, "issued": "2026-11-30", "receipt": "2026-11-30T15:00"})
        kept = register.get(F.SVC_MEMO)
        self.assertEqual((kept["department"], kept["receipt"]), (F.HOME, "2026-12-04T15:00"))
        self.assertEqual(register.ledger.bytes(), before)
        self.assertEqual(register.get("SAO/Q/2026/31"), sibling)

    def test_a_replay(self):
        again = self.assert_replay("b19-12", run_12, D12)
        register = B.NoticeRegister(self.tmpdir() / "notices.jsonl")
        self.assertEqual([register.record(F.svc_quotation(), F.ISSUERS)["outcome"] for _ in range(2)],
                         ["written", "duplicate"])
        self.assertEqual(again["department"], F.HOME)


class TestB19_13(B19Case):
    """B19.13 Each of 23 districts and its language variants is classified; redirects and missing routes are flagged."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual((out["districts"], out["variants"]), (23, 28))
        self.assertEqual(out["flagged"], [("Jhargram", "en"), ("Kalimpong", "en")])
        by = {(d["district"], d["lang"]): d for d in out["destinations"]}
        self.assertEqual((by[("Kalimpong", "en")]["class"], by[("Kalimpong", "en")]["flags"]),
                         ("district-tender-route", ["redirect"]))
        self.assertEqual((by[("Jhargram", "en")]["class"], by[("Jhargram", "en")]["tender_route"]),
                         ("district-no-tender-route", None))
        self.assertEqual(by[("Birbhum", "bn")]["tender_route"], "https://birbhum.district.invalid/bn/tenders/")
        self.assertEqual([by[("Kolkata", lang)]["class"] for lang in ("en", "bn")], ["district-tender-route"] * 2)
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(kolkata_to_municipal=True)
        kol = [d for d in out["destinations"] if d["district"] == "Kolkata"]
        self.assertEqual([(d["lang"], d["authority"], d["class"], d["tender_route"]) for d in kol],
                         [("en", "municipal", "other-authority", None), ("bn", "municipal", "other-authority", None)])
        self.assertEqual(kol[0]["flags"], ["redirect-other-site", "other-authority:municipal", "missing-tender-route"])
        self.assertEqual(kol[0]["chain"], ["https://kolkata.district.invalid/", "https://municipal-corp.invalid/"])
        self.assertEqual(out["flagged"], [("Jhargram", "en"), ("Kalimpong", "en"), ("Kolkata", "bn"), ("Kolkata", "en")])
        self.assertEqual([d for d in out["destinations"] if d["district"] != "Kolkata"],
                         [d for d in original["destinations"] if d["district"] != "Kolkata"])

    def test_a_replay(self):
        again = self.assert_replay("b19-13", run_13, D13)
        self.assertEqual(len(again["flagged"]), 2)


class TestB19_14(B19Case):
    """B19.14 Archive rows key on issuer, memo and call, so same-subject memos and a fourth call stay distinct events."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual([(e["memo"], e["call"], e["type"]) for e in out["events"]],
                         [("211/GGP/2026", 1, "nit"), ("214/GGP/2026", 1, "nit"), ("457/PDA", None, "quotation"),
                          ("RPHD/NIT/38/2026", 3, "nit"), ("RPHD/NIT/38/2026", 4, "nit")])
        pda = out["events"][2]
        self.assertEqual((pda["issuer"], pda["subject"]), ("Patharchapuri Gram Panchayat",
                                                           "Tender for supply of tube well parts"))  # type from column
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(gorsha_same_subject=True)
        gorsha = [e for e in out["events"] if e["issuer"] == "Gorsha Gram Panchayat"]
        self.assertEqual([(e["memo"], e["subject"], e["date"]) for e in gorsha],
                         [("211/GGP/2026", "Construction of concrete road at ward 3", "2026-12-02"),
                          ("214/GGP/2026", "Construction of concrete road at ward 3", "2026-12-02")])
        self.assertEqual(out["count"], 5)
        self.assertEqual([e for e in out["events"] if e["issuer"] != "Gorsha Gram Panchayat"],
                         [e for e in original["events"] if e["issuer"] != "Gorsha Gram Panchayat"])

    def test_a_replay(self):
        again = self.assert_replay("b19-14", run_14, D14)
        self.assertEqual(again["count"], 5)


class TestB19_15(B19Case):
    """B19.15 Manual sale, download, submission and opening stay apart; /644 keeps separate extension and cancellation."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out["WBSEDCL/KKD/644"]["schedule"], {
            "manual_sale": {"from": "2026-12-02", "to": "2026-12-09"},
            "download": {"from": "2026-12-02", "to": "2026-12-10"},
            "submission": "2026-12-11T14:00", "opening": "2026-12-13T11:00"})
        self.assertEqual([(f["kind"], f["memo"], f["cell"]) for f in out["WBSEDCL/KKD/644"]["files"]],
                         [("cancellation", "WBSEDCL/KKD/706", "remarks"), ("extension", "WBSEDCL/KKD/691", "documents"),
                          ("nit", None, "documents")])
        self.assertEqual(out["WBSEDCL/KKD/643"]["schedule"]["submission"], "2026-12-10T14:00")
        self.assertEqual([o["foreign"] for o in out.values()], [[], []])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(cancel_in_documents_cell=True)
        files = out["WBSEDCL/KKD/644"]["files"]
        self.assertEqual([(f["url"].rsplit("/", 1)[1], f["kind"], f["cites"], f["cell"]) for f in files],
                         [("can-706.pdf", "cancellation", "WBSEDCL/KKD/644", "documents"),
                          ("ext-691.pdf", "extension", "WBSEDCL/KKD/644", "documents"),
                          ("nit-644.pdf", "nit", "WBSEDCL/KKD/644", "documents")])
        self.assertEqual(out["WBSEDCL/KKD/644"]["schedule"], original["WBSEDCL/KKD/644"]["schedule"])
        self.assertEqual(out["WBSEDCL/KKD/643"], original["WBSEDCL/KKD/643"])

    def test_a_replay(self):
        again = self.assert_replay("b19-15", run_15, D15)
        self.assertEqual(len(again["WBSEDCL/KKD/644"]["files"]), 3)


class TestGroupB19_3(B19Case):
    """B19-3 Every Birbhum archive page is walked past the state register; a missing page leaves it unverified."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual((out["pages_declared"], out["pages_seen"], out["missing_pages"], out["state"]),
                         (3, [1, 2, 3], [], "complete"))
        self.assertEqual(out["events"], 5)
        self.assertEqual(out["beyond_state_register"], [
            ("Gorsha Gram Panchayat", "211/GGP/2026", 1), ("Gorsha Gram Panchayat", "214/GGP/2026", 1),
            ("Patharchapuri Gram Panchayat", "457/PDA", None), ("Rampurhat Health District", "RPHD/NIT/38/2026", 3),
            ("Rampurhat Health District", "RPHD/NIT/38/2026", 4)])
        short = run_g3(drop_page=3)
        self.assertEqual((short["state"], short["missing_pages"], short["events"]), ("unverified", [3], 4))
        self.assertEqual(short["beyond_state_register"], [e for e in out["beyond_state_register"] if e[1] != "457/PDA"])
        self.assertEqual(digest(out), DG3)
        ledger = Ledger(self.tmpdir() / "g3.jsonl")
        self.assertEqual(ledger.put("b19-g3", out), "written")
        before = ledger.bytes()
        self.assertEqual(ledger.put("b19-g3", run_g3()), "duplicate")
        self.assertEqual(ledger.bytes(), before)
