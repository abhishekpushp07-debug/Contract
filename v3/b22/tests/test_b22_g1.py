"""B22 group 1 (Delhi): A, B and A-prime runs on synthetic Delhi notices, civic bodies, hosts and corrections."""
from v3.b22 import delhi as D
from v3.b22 import fixtures as F
from v3.b22.tests.base import B22Case
from v3.b22.common import digest

R = F.registry()
D01 = "76503884d4438ff0d6aed7622999a3db8e9a0fac812b76b7bc5c2df3177f668b"
D02 = "dab4abbf81cc5a667454764d050e1e2fa4392ff195ad3c10ab7a1d9db6d3fda6"
D03 = "b2dc33a86fc9f45316af07391e4691faa4ef9714aa8639596ee1b91f1ca83914"
D04 = "6bf5aa82712095885692679c9e34307dafe7e313a1f290e738c347d189b648c1"
D05 = "bc6ef5cf87251b24064054e2e650def21c2be8686395f4734fc2012952812209"
DG1 = "d18c5376d84ab7a511b94290bf77a1e928dd47d1ac3756404198594b53a2b18c"


def run_01(add_ministry=False):
    return D.delhi_buyers(F.delhi_notices(add_ministry), F.registry(), F.WINDOW)


def run_02(same_title=False):
    return D.authority_records(F.civic_notices(same_title), F.AUTHORITIES)


def run_03(move_filing=False):
    return D.civic_invitations(F.civic_invitations(move_filing), F.WARDS, F.AUTHORITIES)


def run_04(on_utility=False):
    return D.hosted_buyers(F.hosted_notices(on_utility), F.registry())


def run_05(sibling=False):
    return D.apply_correction(F.pwd_tenders(), F.pwd_correction(sibling), F.registry())


def run_g1():
    return D.group_check(F.group1_parts(), F.registry(), F.WINDOW)


class TestB22_01(B22Case):
    """B22.01 A central ministry with a Delhi pin code stays outside the Delhi government buyer count."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual(out["buyer_count"], 3)
        self.assertEqual(out["buyers"], {"dl:djb": ["DL-N1", "DL-N2"], "dl:pwd": ["DL-N3"], "dl:doe": ["DL-N4"]})
        self.assertEqual((out["outside"], out["out_of_window"], out["delhi_pin_notices"]), ([], ["DL-N5"], 4))
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(add_ministry=True)
        self.assertEqual(out["buyer_count"], 3)
        self.assertEqual(out["outside"], [{"notice": "DL-N6", "government": "gov:IN", "buyer": "in:moc",
                                           "pin": "110001", "reason": "controlling-government-not-delhi"}])
        self.assertEqual(out["delhi_pin_notices"], 5)  # an address-based count would have grown
        self.assertEqual(out["buyers"], original["buyers"])
        self.assertEqual(out["out_of_window"], original["out_of_window"])
        stray = F.delhi_notices() + [{"id": "DL-N7", "ref": "X", "office": "dl:unknown", "pin": "110001",
                                      "published": "2026-12-06"}]
        self.assertEqual(self.rejected(D.delhi_buyers, stray, R, F.WINDOW).reason, "unknown-entity")

    def test_a_replay(self):
        again = self.assert_replay("b22-01", run_01, D01, between=lambda: run_01(add_ministry=True))
        self.assertEqual(again["buyer_count"], 3)


class TestB22_02(B22Case):
    """B22.02 MCD, NDMC and DDA keep separate authority IDs and purchase histories under one shared title."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(sorted(out["records"]), ["gov:MCD|2026_MCD_288001_1", "gov:MCD|2026_MCD_300112_1",
                                                  "in:dda|2026_DDA_300457_1", "in:ndmc|2026_NDMC_301903_1"])
        self.assertEqual(out["history"], {"gov:MCD": ["2026_MCD_288001_1", "2026_MCD_300112_1"],
                                          "in:ndmc": ["2026_NDMC_301903_1"], "in:dda": ["2026_DDA_300457_1"]})
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(same_title=True)
        shared = {r["title"] for r in out["records"].values() if r["notice"] != "CIV-0"}
        self.assertEqual(shared, {"Road repair, Ring Road segment (synthetic)"})
        self.assertEqual(sorted(out["records"]), sorted(original["records"]))
        self.assertEqual(out["history"], original["history"])
        self.assertEqual(len({r["authority"] for r in out["records"].values()}), 3)
        mcd_old = "gov:MCD|2026_MCD_288001_1"
        self.assertEqual(out["records"][mcd_old], original["records"][mcd_old])
        acronym = self.rejected(D.resolve_authority, "NDMC", "2026-12-04", F.AUTHORITIES)
        self.assertEqual((acronym.reason, acronym.detail["candidates"]), ("acronym-only", ["gov:NDMC-N", "in:ndmc"]))
        self.assertEqual(self.rejected(D.resolve_authority, "North Delhi Municipal Corporation", "2026-12-04",
                                       F.AUTHORITIES).reason, "authority-not-resolved")

    def test_a_replay(self):
        again = self.assert_replay("b22-02", run_02, D02, between=lambda: run_02(same_title=True))
        self.assertEqual(again["authorities"], ["gov:MCD", "in:dda", "in:ndmc"])


class TestB22_03(B22Case):
    """B22.03 The signing body and scheduled ward stand apart from a filing office in another ward."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual(out["CIV-1"], {"invitation": "CIV-1", "body": "gov:MCD",
                                        "officer": "Executive Engineer M-I (synthetic)", "ward": "W-012",
                                        "filing_address": "Office of the Executive Engineer, Lane Block A (synthetic), "
                                                          "Delhi 110005",
                                        "filing_ward": "W-012", "filing_in_work_ward": True})
        self.assertEqual((out["CIV-2"]["body"], out["CIV-2"]["ward"]), ("in:ndmc", "N-03"))
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(move_filing=True)
        self.assertEqual((out["CIV-1"]["body"], out["CIV-1"]["ward"]), ("gov:MCD", "W-012"))
        self.assertEqual((out["CIV-1"]["filing_ward"], out["CIV-1"]["filing_in_work_ward"]), ("W-041", False))
        self.assertEqual(out["CIV-2"], original["CIV-2"])
        no_ward = F.civic_invitations(move_filing=True)[0]
        no_ward["schedule"] = {}
        self.assertEqual(self.rejected(D.civic_invitation, no_ward, F.WARDS, F.AUTHORITIES).reason, "no-schedule-ward")
        wrong = F.civic_invitations()[0]
        wrong["schedule"]["work_ward"] = "Circle 3 (synthetic)"
        self.assertEqual(self.rejected(D.civic_invitation, wrong, F.WARDS, F.AUTHORITIES).reason,
                         "ward-not-of-signing-body")

    def test_a_replay(self):
        again = self.assert_replay("b22-03", run_03, D03, between=lambda: run_03(move_filing=True))
        self.assertTrue(again["CIV-1"]["filing_in_work_ward"])


class TestB22_04(B22Case):
    """B22.04 A transit operator buying electricity stays the buyer when a utility hosts the notice."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["PWR-1"], {"notice": "PWR-1", "buyer": "dl:transit", "government": "gov:DL",
                                        "publication_source": "transit.invalid", "host_owner": "dl:transit",
                                        "host_is_buyer": True})
        self.assertEqual(out["PWR-2"]["buyer"], "dl:power")
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(on_utility=True)
        self.assertEqual(out["PWR-1"], {"notice": "PWR-1", "buyer": "dl:transit", "government": "gov:DL",
                                        "publication_source": "utility.invalid", "host_owner": "dl:power",
                                        "host_is_buyer": False})
        self.assertEqual(out["PWR-2"], original["PWR-2"])
        bare = F.hosted_notices(on_utility=True)[0]
        bare["attachment"] = {}
        self.assertEqual(self.rejected(D.hosted_buyer, bare, R).reason, "no-inviting-party")

    def test_a_replay(self):
        again = self.assert_replay("b22-04", run_04, D04, between=lambda: run_04(on_utility=True))
        self.assertTrue(again["PWR-1"]["host_is_buyer"])


class TestB22_05(B22Case):
    """B22.05 A correction filed by a sibling branch of Division M-11 changes no bid."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["tenders"]["2026_PWD_299120_1"]["closing"], "2026-12-22T15:00")
        self.assertEqual(out["tenders"]["2026_PWD_299120_1"]["applied"], ["CORR-1"])
        self.assertEqual(out["tenders"]["2026_PWD_299121_1"]["closing"], "2026-12-19T15:00")
        self.assertEqual(out["unmatched"], [])
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(sibling=True)
        self.assertEqual(out["unmatched"], [{"correction": "CORR-1", "reason": "issuer-path-mismatch",
                                             "tender_path": ["gov:DL", "dl:pwd", "dl:pwd-m11", "dl:pwd-m11-b1"],
                                             "correction_path": ["gov:DL", "dl:pwd", "dl:pwd-m11", "dl:pwd-m11-b2"]}])
        self.assertEqual((out["tenders"]["2026_PWD_299120_1"]["closing"], out["tenders"]["2026_PWD_299120_1"]["applied"]),
                         ("2026-12-18T15:00", []))
        self.assertEqual(out["tenders"]["2026_PWD_299121_1"], original["tenders"]["2026_PWD_299121_1"])
        lost = dict(F.pwd_correction(), tender_id="2026_PWD_000000_1")
        self.assertEqual(D.apply_correction(F.pwd_tenders(), lost, R)["unmatched"][0]["reason"], "tender-id-not-found")

    def test_a_replay(self):
        again = self.assert_replay("b22-05", run_05, D05, between=lambda: run_05(sibling=True))
        self.assertEqual(again["tenders"]["2026_PWD_299120_1"]["applied"], ["CORR-1"])


class TestGroupB22_1(B22Case):
    """B22-1 A Delhi address, a GNCTD host and a GNCTD branch correction never make a ministry a Delhi buyer."""

    def test_group_check(self):
        out = self.assert_group("B22-1", run_g1, DG1)
        self.assertTrue(out["ministry_outside_delhi"])
        self.assertEqual(out["count"]["buyer_count"], 3)
        self.assertEqual(out["count"]["outside"][0]["notice"], "DL-N6")
        self.assertEqual((out["hosted"]["buyer"], out["hosted"]["host_owner"], out["hosted"]["government"]),
                         ("in:moc", "dl:eproc", "gov:IN"))
        self.assertEqual(out["corrected"]["unmatched"][0]["reason"], "issuer-path-mismatch")
        self.assertEqual(out["corrected"]["tenders"]["2026_MOC_299333_1"]["closing"], "2026-12-20T15:00")
