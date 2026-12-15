"""B22 group 4 (Ladakh): A, B and A-prime runs on synthetic channels, invitations, district notices and seasons."""
from v3.b22 import fixtures as F
from v3.b22 import ladakh as L
from v3.b22.tests.base import B22Case
from v3.b22.common import digest

R = F.registry()
D16 = "621f9679cb236cdae3dee8d0981658e0d8a596c320ac46d0781da28a4d258af2"
D17 = "9a9ce9ca460fef7ff626f6e6d7add1fc102243520c6c02eab69df0acd818d553"
D18 = "ef81969d21b89b8802ed9e12567aac6be6c7178a7437cf7dfe0c57a134729b09"
D19 = "00e726676d4648adb91050763a61339346092e173bbcee3af58007334e89afc6"
D20 = "730b8a8b467b45c417663e72947d753d42ecba177b304e49b533d7411fd7ae21"
DG4 = "0425d2ea70ef5a7508d84e36157b264423315de43f5ce0420b1e1a53f78e58a3"


def run_16(drop_bid=False):
    return L.ladakh_coverage(F.LA_DEPARTMENTS, F.la_channels(drop_bid), F.WINDOW)


def run_17(legacy_prefix=False):
    return L.ladakh_works_all(F.la_invitations(legacy_prefix), F.registry(), F.LEGACY_PREFIXES)


def run_18(same_serial=False):
    return L.district_notices(F.la_district_notices(same_serial), F.registry())


def run_19(district_banner=False):
    return L.council_purchases(F.la_council_purchases(district_banner), F.registry())


def run_20(season=False):
    return L.apply_season_extensions(F.la_tenders(), F.la_extensions(season))


def run_g4():
    return L.group_check(F.group4_parts(), F.registry(), F.LA_DEPARTMENTS, F.LEGACY_PREFIXES, F.WINDOW)


class TestB22_16(B22Case):
    """B22.16 With the PWD bid gone, la:pwd reads uncovered and the old link survives only as a lead."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual(out["covered"], ["la:ped", "la:pwd"])
        self.assertEqual(out["departments"]["la:pwd"]["trace"], {"notice": "LA-N1", "bid": "UTL/PWD/LEH/2026-27/112",
                                                                 "host": "ladakh-tenders.invalid"})
        self.assertEqual(out["departments"]["la:pwd"]["historical_leads"], ["https://legacy-region.invalid/ladakh/pwd"])
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(drop_bid=True)
        self.assertEqual(out["departments"]["la:pwd"], {"covered": False, "trace": None, "reason": "legacy-link-only",
                                                        "historical_leads": ["https://legacy-region.invalid/ladakh/pwd"]})
        self.assertEqual(out["covered"], ["la:ped"])
        self.assertEqual(out["departments"]["la:ped"], original["departments"]["la:ped"])
        stale = F.la_channels()
        stale["bids"][1]["dated"] = "2026-11-02"
        self.assertEqual(L.ladakh_coverage(F.LA_DEPARTMENTS, stale, F.WINDOW)["departments"]["la:ped"]["reason"],
                         "no-current-channel")

    def test_a_replay(self):
        again = self.assert_replay("b22-16", run_16, D16, between=lambda: run_16(drop_bid=True))
        self.assertEqual(again["covered"], ["la:ped", "la:pwd"])


class TestB22_17(B22Case):
    """B22.17 An older regional prefix is kept verbatim and never replaces the current contracting authority."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out["LA-W1"], {"authority": "la:pwd-leh", "government": "gov:LA",
                                        "reference": "UTL/PWD/LEH/2026-27/112", "legacy_prefix": None,
                                        "legacy_prefix_points_to": None, "basis": "signed-invitation"})
        self.assertEqual(out["LA-W2"]["authority"], "la:pwd-kargil")
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(legacy_prefix=True)
        self.assertEqual((out["LA-W1"]["authority"], out["LA-W1"]["government"]), ("la:pwd-leh", "gov:LA"))
        self.assertEqual((out["LA-W1"]["reference"], out["LA-W1"]["legacy_prefix"], out["LA-W1"]["legacy_prefix_points_to"]),
                         ("JK/UTL/PWD/LEH/2026-27/112", "JK", "hist:JK-STATE"))
        self.assertEqual(out["LA-W2"], original["LA-W2"])
        unsigned = dict(F.la_invitations(legacy_prefix=True)[0], signature="")
        self.assertEqual(self.rejected(L.ladakh_works, unsigned, R, F.LEGACY_PREFIXES).reason, "no-signing-authority")

    def test_a_replay(self):
        again = self.assert_replay("b22-17", run_17, D17, between=lambda: run_17(legacy_prefix=True))
        self.assertIsNone(again["LA-W1"]["legacy_prefix"])


class TestB22_18(B22Case):
    """B22.18 Leh and Kargil notices with one serial stay apart; only a reproduced signed original merges."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual(sorted(out["records"]), ["Kargil|11", "Leh|07"])
        self.assertEqual(out["records"]["Leh|07"]["postings"], [{"notice": "KGL-X", "board": "kargil"},
                                                                {"notice": "LEH-1", "board": "leh"}])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(same_serial=True)
        self.assertEqual((sorted(out["records"]), out["count"], out["conflicts"]), (["Kargil|07", "Leh|07"], 2, []))
        self.assertEqual(out["records"]["Kargil|07"]["postings"], [{"notice": "KGL-1", "board": "kargil"}])
        self.assertEqual(out["records"]["Leh|07"], original["records"]["Leh|07"])
        other = F.la_district_notices()
        other[2]["signed_sha"] = "different (synthetic)"
        self.assertEqual(L.district_notices(other, R)["conflicts"],
                         [{"key": "Leh|07", "notices": ["KGL-X", "LEH-1"],
                           "reason": "same-district-number-different-original"}])
        self.assertEqual(sorted(L.district_notices(other, R)["records"]), ["Kargil|11"])

    def test_a_replay(self):
        again = self.assert_replay("b22-18", run_18, D18, between=lambda: run_18(same_serial=True))
        self.assertEqual(again["count"], 2)


class TestB22_19(B22Case):
    """B22.19 A council purchase under the district banner still traces to the council office in its signature."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["LC-1"], {"office": "lahdc-l:works", "council": "gov:LAHDC-L", "ref": "LAHDC/L/W/2026-27/19",
                                       "evidence": {"banner": "Executive Councillor Works LAHDC Leh",
                                                    "host_office": "lahdc-l:works"}})
        self.assertEqual(out["KC-1"]["council"], "gov:LAHDC-K")
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(district_banner=True)
        self.assertEqual((out["LC-1"]["office"], out["LC-1"]["council"]), ("lahdc-l:works", "gov:LAHDC-L"))
        self.assertEqual(out["LC-1"]["evidence"], {"banner": "Office of the Deputy Commissioner Leh",
                                                   "host_office": "la:dc-leh"})
        self.assertEqual(out["KC-1"], original["KC-1"])
        district_only = dict(F.la_council_purchases()[0], signing_clause="Signed for Office of the Deputy Commissioner Leh")
        self.assertEqual(self.rejected(L.council_purchase, district_only, R).reason,
                         "no-council-office-in-signing-clause")

    def test_a_replay(self):
        again = self.assert_replay("b22-19", run_19, D19, between=lambda: run_19(district_banner=True))
        self.assertEqual(again["LC-1"]["evidence"]["host_office"], "lahdc-l:works")


class TestB22_20(B22Case):
    """B22.20 A month-longer mountain work season leaves bid closing unchanged without bid wording."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual(out["tenders"]["LA-S1"], {"bid_closing": "2026-12-28T15:00", "season_end": "2027-10-15",
                                                   "applied": {"EXT-1": "bid_closing"}})
        self.assertEqual(out["review"], [])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(season=True)
        self.assertEqual(out["tenders"]["LA-S1"]["bid_closing"], original["tenders"]["LA-S1"]["bid_closing"])
        self.assertEqual(out["tenders"]["LA-S1"]["season_end"], "2027-11-15")
        self.assertEqual(out["tenders"]["LA-S1"]["applied"], {"EXT-1": "bid_closing", "EXT-2": "season_end"})
        self.assertEqual(out["tenders"]["LA-S2"], original["tenders"]["LA-S2"])
        self.assertEqual(L.classify("Working season and last date of bid submission extended"), "review:mixed-subject")
        self.assertEqual(L.classify("Period extended by one month"), "review:unclassified")

    def test_a_replay(self):
        again = self.assert_replay("b22-20", run_20, D20, between=lambda: run_20(season=True))
        self.assertEqual(again["tenders"]["LA-S1"]["season_end"], "2027-10-15")


class TestGroupB22_4(B22Case):
    """B22-4 Legacy links, prefixes and banners leave current Ladakh jurisdiction unchanged."""

    def test_group_check(self):
        out = self.assert_group("B22-4", run_g4, DG4)
        self.assertTrue(out["jurisdiction_current"])
        self.assertEqual(out["coverage"]["departments"]["la:pwd"]["reason"], "legacy-link-only")
        self.assertEqual((out["works"]["LA-W1"]["government"], out["works"]["LA-W1"]["legacy_prefix"]), ("gov:LA", "JK"))
        self.assertEqual(out["purchases"]["LC-1"]["council"], "gov:LAHDC-L")
