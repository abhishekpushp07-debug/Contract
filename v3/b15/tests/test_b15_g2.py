"""B15 group 2 (Delhi public procurement): A, B and A-prime runs on synthetic portal views, lookups, GeM and PPP records."""
from copy import deepcopy

from v3.b15 import directory as D
from v3.b15 import eproc as E
from v3.b15 import fixtures as F
from v3.b15.common import digest
from v3.b15.tests.base import B15Case

D06 = "2be797a417d91cf955c1965d16c0ab2ed52bc5fc70dffbef20777946e761872d"
D07 = "4d3da9ae9ae698f83a31920d0a82ffecd4a7a2dde0591beb5f597cd6c633d5a3"
D08 = "9fa5b63d80337b479ebe312e48668ecd96e890a7e240127aa1531186e8930003"
D09 = "f821eb9e0e687f19cd598ffc98832efbeb9b457846d0a492ba4591ee006e65f2"
D10 = "ee578ac107722f8f578456f1101e7e440a1fed22328711400f0971bd322585da"
DG2 = "7060bab5a72bbca3565f0057254c1b259ebdf640e134725b05f91ed05b486930"
SEEN = "2026-12-14T10:00"


def run_06(expired=False, page=None):
    return E.read_org_view(page or F.org_page(expired), F.ORG_HEADERS, F.prior_store(), SEEN)


def run_07(extra=(), **snapshot):
    return E.compare_portal(F.portal_snapshot(extra, **snapshot), F.directory_rows(), F.EPROC_EXPECTED)


def run_08(education_unavailable=False, table=None):
    return E.trace_references([F.DJB_ID, F.DE_ID], (table or F.lookups(education_unavailable)).get, F.EXPECTED_ISSUERS)


def run_09(link=F.GEM_REVISION_URL):
    return E.verify_gem_change(F.edu_gem_notice(link), F.GEM_PAGES.get)


def run_10(replace=None, listing=None):
    return E.match_ppp(F.MCD_PPP, listing or F.central_listing(replace))


def run_g2(same_worksite=False):
    register = deepcopy(F.BUYERS)
    notices = [dict(n) for n in F.WORKSITE_NOTICES]
    if same_worksite:
        notices = [dict(n, worksite=F.COMMON_WORKSITE) if n["id"] != "N-POL-2" else n for n in notices]
    juris = D.jurisdiction(register)
    traced = run_08()
    ppp = run_10()
    return {"delhi": E.worksite_filter(notices, juris, place="Delhi"),
            "gnctd_delhi": E.worksite_filter(notices, juris, group="gnctd", place="Delhi"),
            "municipal_delhi": E.worksite_filter(notices, juris, group="municipal", place="Delhi"),
            "union": E.worksite_filter(notices, juris, group="union"),
            "union_delhi": E.worksite_filter(notices, juris, group="union", place="Delhi"),
            "djb_issuer": traced["located"][F.DJB_ID]["issuer"], "ppp_issuer": ppp["issuer"],
            "police_group": juris["buyers"]["POLICE"]["group"]}


class TestB15_06(B15Case):
    """B15.06 A valid organisation table replaces the snapshot; an expiry page on HTTP 200 is unavailable and keeps it."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual((out["status"], out["reason"]), ("available", None))
        self.assertEqual(out["store"]["snapshot"], {"at": SEEN, "organisations": {r[1]: r[2] for r in F.ORG_ROWS}})
        self.assertEqual(out["store"]["failures"], [])
        bad_headers = run_06(page=dict(F.org_page(), headers=["Organisation", "Count"]))
        self.assertEqual((bad_headers["status"], bad_headers["reason"]), ("unavailable", "unexpected-headers"))
        blank = run_06(page=dict(F.org_page(), rows=[]))
        self.assertEqual((blank["reason"], blank["store"]["snapshot"]), ("unconfirmed-empty", F.prior_store()["snapshot"]))
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        out = run_06(expired=True)
        self.assertEqual((out["status"], out["reason"]), ("unavailable", "stale-session"))
        self.assertEqual(out["store"]["failures"], [{"at": SEEN, "reason": "stale-session", "http": 200}])
        self.assertEqual(digest(out["store"]["snapshot"]), digest(F.prior_store()["snapshot"]))
        self.assertEqual(out["store"]["snapshot"]["organisations"]["Delhi Jal Board"], 12)

    def test_a_replay(self):
        again = self.assert_replay("b15-06", run_06, D06)
        self.assertEqual(again["status"], "available")


class TestB15_07(B15Case):
    """B15.07 Portal and directory IDs are compared both ways; completeness is never declared without a dated list."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(sorted(out["matched"]), ["DHE", "DJB", "DOE", "DTC", "IFC", "PWD"])
        self.assertEqual(out["matched"]["DJB"], [
            {"org_id": "SYN-P-01", "path": ["Govt of NCT of Delhi", "Delhi Jal Board", "Executive Engineer (IT)"]},
            {"org_id": "SYN-P-02", "path": ["Govt of NCT of Delhi", "Delhi Jal Board", "Executive Engineer (Okhla)"]}])
        self.assertEqual([r["org_id"] for r in out["portal_only"]], ["SYN-P-08"])
        self.assertEqual(out["directory_only"], ["GTBH", "TRANSPORT"])
        self.assertEqual(out["completeness"], {"declared": False, "as_of": None, "reason": "no-dated-list"})
        dated = run_07(kind="dated-official-list", list_date="2026-11-30")
        self.assertEqual((dated["completeness"], dated["portal_only"]),
                         ({"declared": True, "as_of": "2026-11-30", "reason": None}, out["portal_only"]))
        self.assertFalse(run_07(kind="dated-official-list")["completeness"]["declared"])
        self.assertEqual(self.rejected(E.compare_portal, dict(F.portal_snapshot(), permitted=False),
                                       F.directory_rows(), F.EPROC_EXPECTED).reason, "snapshot-not-permitted")
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(extra=[F.PORTAL_ONLY_EXTRA])
        self.assertEqual([r["org_id"] for r in out["portal_only"]], ["SYN-P-08", "SYN-P-09"])
        self.assertEqual(out["portal_only"][1]["path"], ["Govt of NCT of Delhi", "SYN Delhi Skill Mission", "Admin"])
        self.assertEqual((out["matched"], out["directory_only"]), (original["matched"], original["directory_only"]))
        self.assertEqual(out["completeness"], {"declared": False, "as_of": None, "reason": "no-dated-list"})

    def test_a_replay(self):
        again = self.assert_replay("b15-07", run_07, D07)
        self.assertFalse(again["completeness"]["declared"])


class TestB15_08(B15Case):
    """B15.08 Each portal ID is looked up on its own and checked against its issuer; a failure is its own gap."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out, {"located": {
            F.DJB_ID: {"issuer": "Delhi Jal Board", "unit": "Executive Engineer (IT)", "checked_against": "DL07"},
            F.DE_ID: {"issuer": "Directorate of Education", "unit": "Patrachar Vidyalaya", "checked_against": "DL06"}},
            "gaps": []})
        wrong = F.lookups()
        wrong[F.DJB_ID] = dict(wrong[F.DJB_ID], org_chain="Public Works Department||EE M-12")
        mismatch = run_08(table=wrong)
        self.assertEqual(mismatch["gaps"], [{"id": F.DJB_ID, "reason": "issuer-mismatch",
                                             "printed": "Public Works Department", "expected": "Delhi Jal Board"}])
        self.assertEqual(list(mismatch["located"]), [F.DE_ID])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(education_unavailable=True)
        self.assertEqual(out["gaps"], [{"id": F.DE_ID, "reason": "retrieval-failed:http-404"}])
        self.assertEqual(out["located"], {F.DJB_ID: original["located"][F.DJB_ID]})

    def test_a_replay(self):
        again = self.assert_replay("b15-08", run_08, D08)
        self.assertEqual(again["gaps"], [])


class TestB15_09(B15Case):
    """B15.09 GEM/2022/B/2059577 must match a bid-specific revision exactly; the GeM homepage verifies nothing."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual(out, {"notice": "SYN-DOE-ELIB-CORR", "bid_number": F.GEM_BID, "link": F.GEM_REVISION_URL,
                               "state": "verified", "reason": None, "revision": 2})
        near = run_09("https://gem.syn.invalid/bidding/bid/showbidDocument/2059578?rev=1")
        self.assertEqual((near["state"], near["reason"], near["page_bid"]),
                         ("unverified", "bid-number-mismatch", "GEM/2022/B/2059578"))
        two = dict(F.edu_gem_notice(), text=F.edu_gem_notice()["text"] + " See also GEM/2022/B/2059578.")
        self.assertEqual(self.rejected(E.verify_gem_change, two, F.GEM_PAGES.get).reason, "bid-number-count")
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        out = run_09(F.GEM_HOME)
        self.assertEqual(out, {"notice": "SYN-DOE-ELIB-CORR", "bid_number": F.GEM_BID, "link": F.GEM_HOME,
                               "state": "unverified", "reason": "generic-gem-link"})
        self.assertEqual(F.edu_gem_notice()["link"], F.GEM_REVISION_URL)

    def test_a_replay(self):
        again = self.assert_replay("b15-09", run_09, D09)
        self.assertEqual(again["state"], "verified")


class TestB15_10(B15Case):
    """B15.10 The MCD PPP merges with the central listing only on buyer, reference and all seven facilities."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual((out["state"], out["issuer"], out["tender_id"]),
                         ("merged", "Municipal Corporation of Delhi", "2026_MCD_SYN_88213_1"))
        self.assertEqual(out["checks"], {"buyer": True, "reference": True, "facilities": True})
        self.assertEqual((out["facility_count"], out["routes"]), ({"notice": 7, "listing": 7},
                                                                  ["DL09", "eprocure.syn.invalid"]))
        central = run_10(listing=dict(F.central_listing(), org_chain="SYN Central Health Agency||Procurement"))
        self.assertEqual((central["state"], central["reasons"], central["issuer"]),
                         ("held", ["buyer-mismatch"], "Municipal Corporation of Delhi"))
        other = run_10(listing=dict(F.central_listing(), reference="SYN-MCD/PHD/PPP-DIALYSIS/2026/02"))
        self.assertEqual((other["state"], other["reasons"], other["tender_id"]), ("held", ["reference-mismatch"], None))
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        out = run_10(F.SWAPPED_FACILITY)
        self.assertEqual((out["state"], out["reasons"], out["tender_id"]), ("held", ["facilities-mismatch"], None))
        self.assertEqual((out["missing"], out["extra"]), (["SYN Dialysis Centre, Najafgarh Zone"],
                                                          ["SYN Dialysis Centre, Keshav Puram Zone"]))
        self.assertEqual((out["checks"]["buyer"], out["checks"]["reference"], out["issuer"]),
                         (True, True, "Municipal Corporation of Delhi"))
        self.assertEqual(F.MCD_PPP["facilities"], F.FACILITIES)

    def test_a_replay(self):
        again = self.assert_replay("b15-10", run_10, D10)
        self.assertEqual(again["state"], "merged")


class TestGroupB15_2(B15Case):
    """B15-2 A Delhi worksite filter returns Delhi Police, but the GNCTD buyer filter never does; Union stays separate."""

    def test_group(self):
        out = run_g2()
        self.assertEqual(out["delhi"], ["N-DJB", "N-MCD", "N-POL"])
        self.assertEqual((out["gnctd_delhi"], out["municipal_delhi"]), (["N-DJB"], ["N-MCD"]))
        self.assertEqual((out["union"], out["union_delhi"]), (["N-POL", "N-POL-2"], ["N-POL"]))
        self.assertEqual((out["djb_issuer"], out["ppp_issuer"], out["police_group"]),
                         ("Delhi Jal Board", "Municipal Corporation of Delhi", "union"))
        same = run_g2(same_worksite=True)
        self.assertEqual((same["gnctd_delhi"], same["municipal_delhi"], same["union"]),
                         (out["gnctd_delhi"], out["municipal_delhi"], out["union"]))
        self.assertEqual(digest(out), DG2)
        self.assert_replay("b15-g2", run_g2, DG2)
