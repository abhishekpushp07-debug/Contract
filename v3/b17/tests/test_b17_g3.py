"""B17 group 3 (off-portal buyers): A, B and A-prime runs on synthetic company files, routes, notices, lines and archives."""
from v3.b17 import fixtures as F
from v3.b17 import offportal as O
from v3.b17.common import Ledger, digest
from v3.b17.tests.base import B17Case

D11 = "8fcca206740a980022d31b4ecbea35535cc3ab9b7d1ba47e153be420c8ce8a27"
D12 = "52742d094194ded4e09caa9abd958da580e7e9bcfdf74f08e4be22e0b84444c3"
D13 = "7ad94417cae965717c0618890cfc4014a2938e5bb322deac436ab95bc623bb7c"
D14 = "14fb28f2297a3472ecf59bcfdec54fd15f933c860133f850f53bfb04ab74cfef"
D15 = "d097a1bb734d045bb8f17f266b1f1967aaf525bec45fce015ef832572ea66888"
DG3 = "cfeaddf607f731504003c4b54a0eb12a3ed3eaaa7bdba74b3d220f59db80c1d1"
DOCS = ["RFP", "Corrigendum I", "Corrigendum II", "Corrigendum III"]


def run_11(copy=False, prior=None):
    return O.company_manifest(F.gmdc_listing(), F.gmdc_files(copy), prior)


def run_12(strip=False, rows=None):
    return O.energy_routes(rows or F.energy_rows(strip), F.EXPECTED_PARAMS, F.PUBLISHERS, F.SUBMISSION_SERVICES)


def run_13(drebp_capacity=250):
    return O.classify_re(F.re_notices(drebp_capacity))


def run_14(midnight=False):
    return O.municipal_items(F.SURAT_LINES, F.surat_extracted(midnight))


def run_15(image_only=False, current_rows=()):
    return O.district_archive(F.AHM_PAGE, F.ahmedabad_responses(image_only, current_rows))


def run_g3(midnight=False):
    return O.compare_channels(run_12(), run_14(midnight), "SMIMER")


class TestB17_11(B17Case):
    """B17.11 The GMDC reference resolves to the RFP and corrigenda I-III; files are rehashed when the listing is unchanged."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual((out["state"], out["resolved"], out["issues"], out["changed"]), ("resolved", DOCS, [], []))
        self.assertEqual(out["ref"], "GMDC/CO/IT/FMS/01/2026-27")
        self.assertEqual(len({f["sha256"] for f in out["files"]}), 4)
        again = run_11(prior=out)
        self.assertEqual((again["listing_unchanged"], again["changed"], again["files"]), (True, [], out["files"]))
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(copy=True, prior=original)
        self.assertEqual((out["listing_unchanged"], out["state"]), (True, "incomplete"))
        self.assertEqual(out["changed"], ["Corrigendum II"])
        self.assertEqual(out["issues"], [{"label": "Corrigendum II", "issue": "title-mismatch", "title": "Corrigendum I"},
                                         {"label": "Corrigendum II", "issue": "duplicate-content",
                                          "same_as": "Corrigendum I"}])
        self.assertEqual(out["resolved"], ["RFP", "Corrigendum I", "Corrigendum III"])
        self.assertEqual([f for f in out["files"] if f["label"] != "Corrigendum II"],
                         [f for f in original["files"] if f["label"] != "Corrigendum II"])

    def test_a_replay(self):
        again = self.assert_replay("b17-11", run_11, D11)
        self.assertEqual(again["state"], "resolved")


class TestB17_12(B17Case):
    """B17.12 GSECL keeps compcode=90 in its route key; Wind XII is published by GUVNL and submitted on another service."""

    def test_a_original(self):
        out = run_12()
        routes = {(r["buyer"], r["notice"]): r for r in out["routes"]}
        self.assertEqual(routes[("GSECL", "GSECL tender list")]["publisher_key"],
                         "guvnl.syn-gujarat.invalid/tenders/list?compcode=90")
        self.assertEqual(routes[("GUVNL", "GUVNL tender list")]["publisher_key"], "guvnl.syn-gujarat.invalid/tenders/list")
        wind = routes[("GUVNL", "Wind XII")]
        self.assertEqual((wind["publisher_org"], wind["submission_service"], wind["separate_submission"]),
                         ("GUVNL", "Bharat Electronic Tender", True))
        self.assertEqual(out["review"], [])
        clash = run_12(rows=F.energy_rows() + [{"buyer": "GETCO", "notice": "copy", "submission": None,
                                                "publisher": F.GUVNL_SITE + "/tenders/list?sid=zz"}])
        self.assertEqual(clash["review"], [{"buyer": "GETCO", "notice": "copy", "reason": "route-collision",
                                            "with": "GUVNL"}])
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(strip=True)
        self.assertEqual(out["review"], [{"buyer": "GSECL", "notice": "GSECL tender list",
                                          "reason": "buyer-param-missing", "expected": {"compcode": "90"}}])
        self.assertEqual(out["routes"][1]["state"], "review")
        self.assertEqual([r for i, r in enumerate(out["routes"]) if i != 1],
                         [r for i, r in enumerate(original["routes"]) if i != 1])

    def test_a_replay(self):
        again = self.assert_replay("b17-12", run_12, D12)
        self.assertTrue(again["routes"][1]["publisher_key"].endswith("?compcode=90"))


class TestB17_13(B17Case):
    """B17.13 DREBP is never a fresh competition; wind phases XI and XII stay apart at the same capacity."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual(out["competitions"], {"GUVNL/wind/XI": {"id": "RE-W11", "capacity_mw": 500},
                                               "GUVNL/wind/XII": {"id": "RE-W12", "capacity_mw": 500}})
        self.assertEqual(out["fresh_competitions"], 2)
        self.assertEqual(out["amendments"], [{"id": "RE-W12-A1", "phase_key": "GUVNL/wind/XII", "links_to": "RE-W12"}])
        self.assertEqual((out["policy"], out["review"]), ([{"id": "RE-DREBP", "capacity_mw": 250, "counted": False}], []))
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(drebp_capacity=500)
        self.assertEqual(out["policy"], [{"id": "RE-DREBP", "capacity_mw": 500, "counted": False}])
        self.assertEqual((out["fresh_competitions"], out["review"]), (2, []))
        self.assertEqual((out["competitions"], out["amendments"]), (original["competitions"], original["amendments"]))

    def test_a_replay(self):
        again = self.assert_replay("b17-13", run_13, D13)
        self.assertEqual(again["fresh_competitions"], 2)


class TestB17_14(B17Case):
    """B17.14 Surat work 3 and quotation 6793 are separate; 6793's postal receipt is 18 Dec 2026 with no time."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(sorted(out["items"]), ["quotation:6793", "work:3", "work:4"])
        q = out["items"]["quotation:6793"]
        self.assertEqual((q["page"], q["line"], q["receipt"]), (2, 2, {"mode": "post", "date": "2026-12-18",
                                                                        "time": None}))
        self.assertIn("૬૭૯૩", q["original"])
        self.assertTrue(q["translation"].startswith("Quotation No. 6793"))
        self.assertEqual(out["items"]["work:3"]["receipt"], {"mode": "online", "date": "2026-12-15", "time": "18:00"})
        self.assertEqual(out["flags"], [])
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(midnight=True)
        self.assertEqual(out["flags"], [{"item": "quotation:6793", "field": "receipt.time", "reason": "not-in-original",
                                         "value": "00:00"}])
        self.assertEqual(out["items"]["quotation:6793"]["receipt"], {"mode": "post", "date": "2026-12-18", "time": None})
        self.assertEqual({k: v for k, v in out["items"].items() if k != "quotation:6793"},
                         {k: v for k, v in original["items"].items() if k != "quotation:6793"})

    def test_a_replay(self):
        again = self.assert_replay("b17-14", run_14, D14)
        self.assertIsNone(again["items"]["quotation:6793"]["receipt"]["time"])


class TestB17_15(B17Case):
    """B17.15 An empty Ahmedabad list triggers the archive check; an unreadable attachment becomes a review item."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual((out["state"], out["archive_checked"], out["archive"]), ("valid-empty", True, F.AHM_ARCHIVE))
        self.assertEqual([(f["url"].rsplit("/", 1)[1], f["text_layer"]) for f in out["files"]],
                         [("a-101.pdf", True), ("a-102.pdf", True)])
        self.assertEqual(out["review"], [])
        listed = run_15(current_rows=[{"title": "x", "file": F.AHM_PAGE + "/files/c.pdf"}])
        self.assertEqual((listed["state"], listed["archive_checked"]), ("current-listing", False))
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(image_only=True)
        self.assertEqual(out["review"], [{"issuer_page": F.AHM_PAGE, "url": F.AHM_PAGE + "/files/a-102.pdf",
                                          "reason": "no-text-layer"}])
        self.assertFalse(out["files"][1]["text_layer"])
        self.assertEqual(out["files"][0], original["files"][0])

    def test_a_replay(self):
        again = self.assert_replay("b17-15", run_15, D15)
        self.assertTrue(again["archive_checked"])


class TestGroupB17_3(B17Case):
    """B17-3 Utility listings and the postal SMIMER request stay separate channels; replay is unchanged."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual(out["by_mode"], {
            "listing-only": ["GUVNL/GUVNL tender list", "GSECL/GSECL tender list"],
            "online": ["GUVNL/Wind XII", "GMDC/FMS III", "SMC/work:3", "SMC/work:4"],
            "post": ["SMIMER/quotation:6793"]})
        self.assertEqual(out["postal"], [{"item": "SMIMER/quotation:6793", "publisher": "SMIMER", "mode": "post",
                                          "submission": "postal address", "precision": "date"}])
        self.assertEqual(run_g3(midnight=True)["postal"], out["postal"])
        self.assertEqual(digest(out), DG3)
        ledger = Ledger(self.tmpdir() / "g3.jsonl")
        self.assertEqual(ledger.put("b17-g3", out), "written")
        before = ledger.bytes()
        self.assertEqual(ledger.put("b17-g3", run_g3()), "duplicate")
        self.assertEqual(ledger.bytes(), before)
