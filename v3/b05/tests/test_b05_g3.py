"""B05 group 3 (CPPP ePublishing): A, B and A-prime runs on synthetic windows, documents, clauses and links."""
from v3.b05 import epublish as P
from v3.b05 import fixtures as F
from v3.b05.common import digest
from v3.b05.tests.base import B05Case

D11 = "7523a86d88ee88a41ff87b8c9b6d89976d60c0e2c148fa5c59a971e941b981e8"
D12 = "bdbda45fc8961ad4bc2d46d8c2e6657b86c82b98716f5d5a841deeae5b570f53"
D13 = "2cc33f37e1d780f3d1dd63766ad00bc6e401df57d4d5b63372afcb22f2932e41"
D14 = "2843ab639092ecce58d44cdfd0f1b0ee21ab5cc6439911dc4b9c5781f2820b4b"
D15 = "94a7a4e7898f65d7606ca376a743db08914561e5683dd7277ec9d64b506610f4"
DG3 = "54e693d7062b97c6292a56d713581e950af2dfe3781d83912849d55d70059c5b"
EAST, WEST = "09/EE/DIV-EAST/2026-27", "21/EE/DIV-WEST/2026-27"


def run_11(late=False):
    return P.outer_join(F.epub_records(), F.transaction_records(late), F.WINDOW)


def run_12(circular_first=False):
    return P.read_published(F.published_row(circular_first))


def run_13(download=False):
    return P.submission_channel(F.physical_notice(download))


def run_14(drop=False):
    return P.map_dates(F.date_fields(drop))


def run_15(wrong=False):
    return P.canonical_link(F.linked_nit(wrong), F.BID_PAGES)


def run_g3(late=False):
    return P.submission_view(F.INFO_NOTICE, run_11(late), F.BID_PAGES)


class TestB05_11(B05Case):
    """B05.11 An ePublishing-only record stays visible when no transaction listing matches in the window."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["counts"], {"both": 2, "epub-only": 1, "transaction-only": 2})
        self.assertIn({"issuer": "SB-CDA", "ref": "CDA/EE/18/2026-27", "class": "epub-only"}, out["rows"])
        self.assertIn({"issuer": "DIV-WEST", "ref": EAST, "class": "transaction-only"}, out["rows"])
        self.assertEqual(out["excluded"], [])
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(late=True)
        self.assertIn({"issuer": "DIV-WEST", "ref": WEST, "class": "epub-only"}, out["rows"])
        self.assertEqual(out["excluded"], [{"source": "transaction", "issuer": "DIV-WEST", "ref": WEST,
                                            "reason": "outside-window"}])
        self.assertEqual(out["counts"], {"both": 1, "epub-only": 2, "transaction-only": 2})
        east = {"issuer": "DIV-EAST", "ref": EAST, "class": "both"}
        self.assertIn(east, original["rows"])
        self.assertIn(east, out["rows"])
        self.assertEqual(out["window"], original["window"])

    def test_a_replay(self):
        self.assert_replay("b05-11", run_11, D11)


class TestB05_12(B05Case):
    """B05.12 An official circular beside an invitation does not count as a second published tender."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual((out["tender"], out["counted"], out["others"]), ("NIT_09_EE_DIV-EAST.pdf", 1, []))
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        sibling = P.read_published(F.SIBLING_ROW)
        out = run_12(circular_first=True)
        self.assertEqual((out["tender"], out["counted"]), ("NIT_09_EE_DIV-EAST.pdf", 1))
        self.assertEqual(out["others"], [{"name": "OM_thresholds_2026.pdf", "class": "circular",
                                          "missing": ["invitation", "response", "issuer"],
                                          "circular_no": "SYN-PPD/2026/14", "policy_date": "01.07.2026",
                                          "topics": ["threshold"]}])
        self.assertEqual(P.read_published(F.SIBLING_ROW), sibling)
        self.assertEqual(sibling["counted"], 1)
        twice = F.published_row()
        twice["documents"].append(dict(twice["documents"][0], name="NIT_copy.pdf"))
        err = self.rejected(P.read_published, twice)
        self.assertEqual((err.reason, err.detail["documents"]), ("multiple-invitations",
                                                                 ["NIT_09_EE_DIV-EAST.pdf", "NIT_copy.pdf"]))

    def test_a_replay(self):
        self.assert_replay("b05-12", run_12, D12)


class TestB05_13(B05Case):
    """B05.13 A sealed bid advertised on CPPP keeps the issuer's physical submission address."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual((out["mode"], out["sealed"], out["recipient"]), ("physical", True, "the Executive Engineer, DIV-EAST"))
        self.assertEqual(out["address"], "Room 210, Synthetic Bhawan, New Delhi 110001")
        self.assertEqual((out["publication_url"], out["document_urls"]), (F.EPUB + "/notice/EPUB-0091", []))
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(download=True)
        self.assertEqual(out["document_urls"], [F.EPUB + "/docs/EPUB-0091.pdf"])
        for field in ("mode", "sealed", "recipient", "address", "due", "publication_url"):
            self.assertEqual(out[field], original[field])
        online = P.submission_channel(F.ONLINE_NOTICE)
        self.assertEqual((online["mode"], online["address"], online["recipient"]),
                         ("online", "https://etender.cda.invalid/", None))
        self.assertEqual(self.rejected(P.submission_channel, dict(F.ONLINE_NOTICE, text="No clause.")).reason,
                         "no-delivery-clause")

    def test_a_replay(self):
        self.assert_replay("b05-13", run_13, D13)


class TestB05_14(B05Case):
    """B05.14 Posting date and document expiry never stand in for a missing bid deadline."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(out["dates"]["bid_close"], "25-Aug-2026 03:00 PM")
        self.assertEqual((out["deadline"], out["unmapped"]), ("present", ["Closing Date"]))
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(drop=True)
        self.assertIsNone(out["dates"]["bid_close"])
        self.assertEqual(out["deadline"], "missing")
        self.assertEqual(out["dates"]["documents_until"], "25-Aug-2026 02:00 PM")
        self.assertEqual({k: v for k, v in out["dates"].items() if k != "bid_close"},
                         {k: v for k, v in original["dates"].items() if k != "bid_close"})
        self.assertEqual(out["unmapped"], ["Closing Date"])
        self.assertEqual(P.map_dates(F.SIBLING_DATES)["dates"]["bid_close"], "28-Aug-2026 03:00 PM")

    def test_a_replay(self):
        self.assert_replay("b05-14", run_14, D14)


class TestB05_15(B05Case):
    """B05.15 An external bidding page gets the canonical link only when issuer and reference both match."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out, {"reference": EAST, "canonical": F.CPWD + "/tender/811009",
                               "tender_id": "2026_CPWD_811009_1", "status": "linked"})
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        ledger = self.ledger()
        self.assertEqual(ledger.put("link-09-east", run_15()), "written")
        receipt = ledger.bytes()
        err = self.rejected(run_15, wrong=True)
        self.assertEqual((err.reason, err.detail["fields"]), ("external-page-mismatch", ["office", "reference"]))
        sibling = P.canonical_link(F.SIBLING_NIT, F.BID_PAGES)
        self.assertEqual((sibling["canonical"], sibling["tender_id"]), (F.CPWD + "/tender/811777", "2026_CPWD_811777_1"))
        self.assertEqual(P.canonical_link(dict(F.linked_nit(), external=None), F.BID_PAGES)["status"], "no-external-page")
        self.assertEqual(ledger.bytes(), receipt)

    def test_a_replay(self):
        self.assert_replay("b05-15", run_15, D15)


class TestGroupB05_3(B05Case):
    """B05-3 An information-only CPPP copy never turns a physical bid into an online one."""

    def test_group(self):
        out = run_g3()
        self.assertEqual((out["join"], out["mode"], out["online_submission"], out["bidding_page"]),
                         ("both", "physical", False, None))
        self.assertEqual(out["address"], "Block 4, Synthetic Nagar, Kolkata 700001")
        late = run_g3(late=True)
        self.assertEqual((late["join"], late["online_submission"]), ("epub-only", False))
        notice = dict(F.INFO_NOTICE, external=F.CPWD + "/tender/811777")
        err = self.rejected(P.submission_view, notice, run_11(), F.BID_PAGES)
        self.assertEqual((err.reason, err.detail["fields"]), ("external-page-mismatch", ["reference"]))
        self.assert_replay("b05-g3", run_g3, DG3)
