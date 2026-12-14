"""B21 group 2 (Haryana): A, B and A-prime runs on synthetic searches, urban notices, wards, joins and lots."""
from v3.b21 import checks as C
from v3.b21 import fixtures as F
from v3.b21 import haryana as H
from v3.b21.common import digest, scoped_key
from v3.b21.tests.base import B21Case

D06 = "7d8f4f5d5fd014f7b7eb2a3ce8189bfcf4012f6b1185c133f1ba96f86e943075"
D07 = "3a6c3ff4f726ea8432d9bf8e24beca49ce669d5def0b9031e3aa45b41c7597c6"
D08 = "a51ca146b056709938a6c4b1c8cd1cd165c38685ebd9ad92e1797f01801f6479"
D09 = "a24b01b48896d2ed5baecfed8af474c6cf0219ee715a0fd05ce567f09f940aa8"
D10 = "fc9ad1f61ee3b4d0e33a4d7c5d07e0a225b9006c649acd1064dab8f13cb636c4"
DG2 = "11b26980742486b10319945f4583980f4d6740aad800088c749a9a062dd7516f"
MCF = scoped_key("b21-office", "HR-MCF", F.HR_MANDATES[0]["office"])
FWB = scoped_key("b21-office", "HR-FWB", F.HR_MANDATES[1]["office"])


def run_06(interrupt=False):
    return [H.register_search(F.hr_search(interrupt)), H.register_search(F.HR_EMPTY_SEARCH)]


def run_07(city="Gurugram"):
    return [H.urban_notice(F.ud_notice(city), F.REGISTRY, F.HR_CITIES),
            H.urban_notice(F.MCG_NOTICE, F.REGISTRY, F.HR_CITIES)]


def run_08(shared=False):
    return H.purchasing_offices(F.HR_MANDATES, F.ward_links(shared))


def run_09(shift=False):
    return H.reconcile_posting(F.hr_state_rows(shift), F.HR_MUNICIPAL_ROWS)


def run_10(extend=False):
    return H.lot_extension(F.HR_INVITATION, F.hr_corrections(extend))


def run_g2():
    return C.group2()


class TestB21_06(B21Case):
    """B21.06 A Haryana search separates a genuinely empty date range from interrupted pagination."""

    def test_a_original(self):
        full, empty = run_06()
        self.assertEqual((full["outcome"], full["declared_pages"], full["last_completed_page"], full["rows_read"]),
                         ("complete", 3, 3, 25))
        self.assertEqual((empty["outcome"], empty["total"], empty["is_empty"]), ("verified-empty", 0, True))
        self.assertEqual(digest(run_06()), D06)

    def test_b_changed(self):
        original = run_06()
        cut, empty = run_06(interrupt=True)
        self.assertEqual((cut["outcome"], cut["declared_pages"], cut["last_completed_page"], cut["rows_read"],
                          cut["is_empty"]), ("interrupted", 3, 1, 10, False))
        self.assertEqual(empty, original[1])
        silent = H.register_search(dict(F.HR_EMPTY_SEARCH, empty_indicator=None))
        self.assertEqual((silent["outcome"], silent["is_empty"]), ("unconfirmed-zero", False))
        unread = H.register_search(dict(F.hr_search(), total=None, pages=[]))
        self.assertEqual((unread["outcome"], unread["is_empty"]), ("interrupted", False))

    def test_a_replay(self):
        run_06(interrupt=True)
        again = self.assert_replay("b21-06", run_06, D06)
        self.assertEqual(again[0]["outcome"], "complete")


class TestB21_07(B21Case):
    """B21.07 The urban development notice keeps its issuing authority apart from the city in its title."""

    def test_a_original(self):
        ud, mcg = run_07()
        self.assertEqual((ud["authority"], ud["authority_kind"], ud["location"]["city"]),
                         ("HR-HSVP", "development-authority", "HR-C-GGN"))
        self.assertEqual((mcg["authority"], mcg["location"]["city"]), ("HR-MCG", "HR-C-GGN"))
        self.assertEqual(digest(run_07()), D07)

    def test_b_changed(self):
        original = run_07()
        ud, mcg = run_07(city="Faridabad")
        self.assertEqual((ud["authority"], ud["location"]["city"]), ("HR-HSVP", "HR-C-FBD"))
        self.assertEqual(mcg, original[1])
        anonymous = dict(F.ud_notice(), inviting_officer="Executive Engineer, Division No. 7, Gurugram")
        err = self.rejected(H.urban_notice, anonymous, F.REGISTRY, F.HR_CITIES)
        self.assertEqual((err.reason, err.detail["found"]), ("officer-title-unresolved", []))

    def test_a_replay(self):
        run_07(city="Faridabad")
        again = self.assert_replay("b21-07", run_07, D07)
        self.assertEqual(again[0]["location"]["city"], "HR-C-GGN")


class TestB21_08(B21Case):
    """B21.08 A city engineer and a water board serving one ward keep separate purchasing mandates."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["count"], 2)
        self.assertEqual(out["wards"], {"FBD-W12": [MCF], "FBD-W13": [FWB], "FBD-W14": [MCF]})
        self.assertEqual(out["mandates"], {"HR-FWB": "water-supply-and-sewerage", "HR-MCF": "roads-and-drains"})
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(shared=True)
        self.assertEqual(out["count"], 2)
        self.assertEqual(out["wards"], {"FBD-W12": sorted([MCF, FWB]), "FBD-W14": [MCF]})
        self.assertEqual(out["mandates"], original["mandates"])
        self.assertEqual(next(o for o in out["offices"] if o["office_id"] == MCF),
                         next(o for o in original["offices"] if o["office_id"] == MCF))
        clash = F.HR_MANDATES + [dict(F.HR_MANDATES[1], mandate_id="SYN-HR-MND-03", mandate="roads-and-drains")]
        self.assertEqual(self.rejected(H.purchasing_offices, clash, F.ward_links()).reason, "mandate-conflict")

    def test_a_replay(self):
        run_08(shared=True)
        again = self.assert_replay("b21-08", run_08, D08)
        self.assertEqual(again["wards"]["FBD-W13"], [FWB])


class TestB21_09(B21Case):
    """B21.09 A municipal invitation on the Haryana list counts once and keeps both dated publications."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual((out["count"], out["cross_listed"]), (3, ["MCF/EE-II/2026/88"]))
        joined = out["bids"][1]
        self.assertEqual([(p["source"], p["posted_on"]) for p in joined["publications"]],
                         [("HR-ETENDERS", "2026-11-18"), ("HR-MCF-SITE", "2026-11-17")])
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(shift=True)
        self.assertEqual((out["count"], out["cross_listed"]), (3, ["MCF/EE-II/2026/88"]))
        self.assertEqual([(p["source"], p["posted_on"]) for p in out["bids"][1]["publications"]],
                         [("HR-ETENDERS", "2026-11-19"), ("HR-MCF-SITE", "2026-11-17")])
        self.assertEqual(out["bids"][1]["publications"][1], original["bids"][1]["publications"][1])
        self.assertEqual((out["bids"][0], out["bids"][2]), (original["bids"][0], original["bids"][2]))
        undated = [dict(F.hr_state_rows()[0], year=None)]
        self.assertEqual(self.rejected(H.reconcile_posting, undated, F.HR_MUNICIPAL_ROWS).reason, "undated-row")

    def test_a_replay(self):
        run_09(shift=True)
        again = self.assert_replay("b21-09", run_09, D09)
        self.assertEqual(again["bids"][1]["publications"][0]["posted_on"], "2026-11-18")


class TestB21_10(B21Case):
    """B21.10 An extension for one Haryana lot leaves the other lots' closing times intact."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual({k: v["closing"] for k, v in out["lots"].items()},
                         {"1": F.t("11-28", "15:00"), "2": F.t("11-28", "15:00"), "3": F.t("11-28", "15:00")})
        self.assertEqual((out["applied"], out["ignored"], out["changed_lots"]), ([], ["SYN-HR-CORR-07"], []))
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(extend=True)
        self.assertEqual(out["lots"]["2"]["closing"], F.t("12-05", "15:00"))
        self.assertEqual(out["lots"]["2"]["history"], [{"correction": "SYN-HR-CORR-08", "prior": F.t("11-28", "15:00"),
                                                        "new": F.t("12-05", "15:00")}])
        self.assertEqual((out["lots"]["1"], out["lots"]["3"]), (original["lots"]["1"], original["lots"]["3"]))
        self.assertEqual((out["changed_lots"], out["ignored"]), (["2"], original["ignored"]))
        bad = F.hr_corrections() + [dict(F.hr_corrections(True)[1], lots="Lot 4")]
        err = self.rejected(H.lot_extension, F.HR_INVITATION, bad)
        self.assertEqual((err.reason, err.detail["lots"]), ("unknown-lot", ["4"]))
        self.assertEqual(H.expand_lots("Lots 1-3", F.HR_INVITATION["lots"]), ["1", "2", "3"])

    def test_a_replay(self):
        run_10(extend=True)
        again = self.assert_replay("b21-10", run_10, D10)
        self.assertEqual(again["changed_lots"], [])


class TestGroupB21_2(B21Case):
    """B21-2 Similar city names cannot merge municipal and development authorities."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual((out["authorities"], out["kinds"], out["cities"]),
                         (["HR-GMDA", "HR-MCG"], ["development-authority", "municipal"], ["HR-C-GGN"]))
        self.assertEqual((out["offices"], len(out["ward"])), (2, 2))
        self.assertEqual(out["bids"], [("HR-GMDA", 1), ("HR-MCG", 2)])
        self.assertEqual((out["search"], out["gmda_lots_changed"], out["gmda_ignored"]),
                         ("complete", [], ["SYN-HR-CORR-21"]))
        same = C.group2(gmda_title="Strengthening of roads in Sector 45, Gurugram")
        self.assertEqual((same["authorities"], same["cities"]), (out["authorities"], ["HR-C-GGN"]))
        self.assert_group_replay("B21-2", run_g2, DG2)
