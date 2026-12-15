"""B16 group 2 (MahaTenders): A, B and A-prime runs on synthetic organisation pages, chains, traces, samples and scans."""
from v3.b16 import fixtures as F
from v3.b16 import mahatenders as M
from v3.b16.common import digest
from v3.b16.tests.base import B16Case

D06 = "bed128389f58cd69d3c3f12eee91fe26de9d030786e72a64785e8900b95188c5"
D07 = "2a1da3cdd21873222a81a90bb58bdbfdd3499375f3b1b76ac7eb3cca77820933"
D08 = "7ca30260d394ee1277b19f7250906d8d97d904be2eadc69bb48b349e60f3d4f0"
D09 = "9cc2214bdfe8371140a5ef3b677c6fcbe50874604f786ec7dbce4f5d41e029b2"
D10 = "28570f2a8a115b597da6f6772e7226feb52f5d4910c0d4584ed680ceaec91283"
DG2 = "7d61f1fc41b041de3092a73c0162c30e493357324cc8e119d6e6afa2626e5e59"
T1, T2 = "2026-12-14T10:00", "2026-12-21T10:00"


def run_06(expired_page=None):
    return {route: M.read_org_list(pages) for route, pages in sorted(F.org_pages(expired_page).items())}


def run_07(extra_branch=False):
    return M.map_chains(F.portal_orgs(extra_branch), F.DEPARTMENTS, F.UNITS)


def run_08(drop_detail=False):
    return M.trace_reference(F.ICT_REF, F.ict_route(drop_detail))


def run_09(replaced=False):
    return M.compare_sample(M.freeze_sample(F.manual_sample(), F.SAMPLE_AT), F.observed_sample(replaced))


def run_10():
    return M.scan(M.new_scan(), F.full_listing())


def run_interrupted():
    first = M.scan(M.new_scan(), F.full_listing()[:2] + [F.expired_listing_page(3)])
    return first, M.scan(first, F.full_listing()[1:])


def run_g2():
    empty = {"roster": {}, "verified_at": None, "gaps": []}
    week1 = M.refresh_register(empty, M.read_org_list(F.org_pages()["navigation"]), T1)
    week2 = M.refresh_register(week1, M.read_org_list(F.org_pages(expired_page=1)["navigation"]), T2)
    scanned = M.scan(M.new_scan(), F.full_listing())
    final = M.rescan_final(scanned, F.full_listing(final_extra=True)[3])
    again = M.rescan_final(final["state"], F.full_listing(final_extra=True)[3])
    return {"week1": week1, "week2": week2, "final": {k: v for k, v in final.items() if k != "state"},
            "ids": final["state"]["ids"], "again": {k: v for k, v in again.items() if k != "state"},
            "ids_again": again["state"]["ids"]}


class TestB16_06(B16Case):
    """B16.06 An HTTP 200 expiry page records an unavailable list; import needs a table, capture time and totals."""

    def test_a_original(self):
        out = run_06()
        nav = out["navigation"]
        self.assertEqual((nav["state"], nav["total"], nav["pages"], nav["captured_at"]), ("listed", 37, 2, T1))
        self.assertEqual(nav["roster"]["Housing Department"], 7)
        self.assertEqual(out["export"]["roster"], nav["roster"])
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(expired_page=2)
        self.assertEqual(out["navigation"], {"state": "unavailable", "reason": "stale_session", "status": 200,
                                             "page": 2, "roster": None, "captured_at": T1})
        self.assertEqual(out["export"], original["export"])
        self.assertEqual(M.read_org_list(F.org_pages(drop_capture=True)["navigation"])["reason"], "no-capture-time")
        self.assertEqual(M.read_org_list(F.org_pages(wrong_total=True)["navigation"])["reason"], "page-total-mismatch")
        partial = F.org_pages()["navigation"][:1]
        self.assertEqual(M.read_org_list(partial)["reason"], "missing-page")
        legacy = [dict(p, route="legacy-session") for p in F.org_pages()["navigation"]]
        self.assertEqual(self.rejected(M.read_org_list, legacy).reason, "route-not-permitted")

    def test_a_replay(self):
        again = self.assert_replay("b16-06", run_06, D06)
        self.assertEqual(again["navigation"]["state"], "listed")


class TestB16_07(B16Case):
    """B16.07 Portal IDs and raw paths are stored; unmatched organisations are queued on both sides."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["mapped"]["MT-ORG-016"], {
            "raw_path": ["Housing Department", "Maharashtra Housing and Area Development Authority",
                         "Mumbai Housing and Area Development Board"],
            "department": 16, "units": ["U-MHADA", "U-MHADB"], "unmatched_levels": []})
        self.assertEqual(sorted(out["mapped"]), ["MT-ORG-007", "MT-ORG-011", "MT-ORG-016", "MT-ORG-017", "MT-ORG-018"])
        self.assertEqual(out["unmatched_portal"], [{"org_id": "MT-ORG-090", "raw_path": ["Maharashtra Synthetic Board"],
                                                    "reason": "no-dated-department"}])
        self.assertEqual(out["units_without_portal"], ["U-NHADB"])
        self.assertEqual(len(out["departments_without_portal"]), 42)
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(extra_branch=True)
        self.assertEqual(out["unmatched_portal"][-1], {"org_id": "MT-ORG-099",
                                                       "raw_path": ["Directorate of Synthetic Schemes", "Nashik Office"],
                                                       "reason": "no-dated-department"})
        self.assertEqual(len(out["unmatched_portal"]), 2)
        self.assertEqual(out["mapped"], original["mapped"])
        self.assertEqual(out["units_without_portal"], original["units_without_portal"])
        self.assertEqual(out["departments_without_portal"], original["departments_without_portal"])

    def test_a_replay(self):
        again = self.assert_replay("b16-07", run_07, D07)
        self.assertEqual(len(again["mapped"]), 5)


class TestB16_08(B16Case):
    """B16.08 ICT Cell/A/E-Tender/08/2026 is verified on MahaTenders independently of the MHADA scan."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual((out["destination"], out["reference"]), ("verified", "ICT Cell/A/E-Tender/08/2026"))
        self.assertEqual(out["log"]["list"]["tender_id"], F.ICT_TENDER)
        self.assertEqual(out["log"]["detail"], {"url": "https://mahatenders.invalid/detail/" + F.ICT_TENDER,
                                                "state": "matched"})
        self.assertEqual((out["log"]["files"], out["log"]["corrections"]), (["tender_document.pdf"], [1]))
        self.assertTrue(out["log"]["issuer_copy"]["matches_reference"])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(drop_detail=True)
        self.assertEqual((out["destination"], out["reason"]), ("unverified", "portal-detail-missing"))
        self.assertEqual(out["log"]["detail"], {"url": None, "state": "missing"})
        self.assertEqual((out["log"]["files"], out["log"]["corrections"]), ([], []))
        self.assertEqual(out["log"]["list"], original["log"]["list"])
        self.assertEqual(out["log"]["issuer_copy"], original["log"]["issuer_copy"])
        other = M.trace_reference("MB / EE / Q-12 / 2026", F.ict_route())
        self.assertEqual((other["log"]["list"]["tender_id"], other["reason"]),
                         ("2026_MHADA_1234570_1", "portal-detail-missing"))

    def test_a_replay(self):
        again = self.assert_replay("b16-08", run_08, D08)
        self.assertEqual(again["destination"], "verified")


class TestB16_09(B16Case):
    """B16.09 IDs, dates and links are compared with a timestamped manual sample per reachable route and stage."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual(out["matched"], 3)
        self.assertEqual(out["routes"]["mahatenders/zp-pune|active"],
                         {"source_id": None, "state": "unreachable", "mismatch": []})
        self.assertEqual(out["routes"]["mahatenders/mhada|amended"]["state"], "match")
        self.assertEqual((out["frozen_at"], out["captured_at"]), (F.SAMPLE_AT, "2026-12-14T11:00"))
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        sample_before = M.freeze_sample(F.manual_sample(), F.SAMPLE_AT)["digest"]
        out = run_09(replaced=True)
        self.assertEqual(out["routes"]["mahatenders/mhada|amended"],
                         {"source_id": "2026_MHADA_1234570_1", "state": "mismatch", "mismatch": ["files"]})
        for key in ("mahatenders/mhada|active", "mahatenders/pwd|closed", "mahatenders/zp-pune|active"):
            self.assertEqual(out["routes"][key], original["routes"][key])
        self.assertEqual(M.freeze_sample(F.manual_sample(), F.SAMPLE_AT)["digest"], sample_before)
        early = dict(F.observed_sample(), captured_at="2026-12-14T09:00")
        self.assertEqual(self.rejected(M.compare_sample, M.freeze_sample(F.manual_sample(), F.SAMPLE_AT),
                                       early).reason, "capture-before-sample")
        self.assertEqual(self.rejected(M.freeze_sample, F.manual_sample(), None).reason, "sample-not-timestamped")

    def test_a_replay(self):
        again = self.assert_replay("b16-09", run_09, D09)
        self.assertEqual(again["matched"], 3)


class TestB16_10(B16Case):
    """B16.10 A timed-out session is not an empty list; the resumed scan restarts at the last confirmed record."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual((out["result"], len(out["ids"]), out["duplicates"]), ("listed", 40, 0))
        self.assertEqual(out["last"], {"id": "2026_MH_500040_1", "page": 4})
        self.assertEqual(out["interruptions"], [])
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        first, resumed = run_interrupted()
        self.assertEqual((first["result"], len(first["ids"])), ("interrupted", 20))
        self.assertEqual(first["interruptions"], [{"page": 3, "reason": "stale_session",
                                                   "resume_after": {"id": "2026_MH_500020_1", "page": 2}}])
        self.assertEqual(resumed["resumes"], [{"from": {"id": "2026_MH_500020_1", "page": 2}, "first_page": 2}])
        self.assertEqual((resumed["result"], resumed["duplicates"]), ("listed", 10))
        self.assertEqual(resumed["ids"], original["ids"])
        self.assertEqual(resumed["edges"], original["edges"])
        cold = M.scan(M.new_scan(), [F.expired_listing_page(1)])
        self.assertEqual((cold["result"], cold["ids"]), ("interrupted", []))
        skipped = M.scan(first, F.full_listing()[3:])
        self.assertEqual((skipped["result"], len(skipped["ids"])), ("interrupted", 20))
        self.assertEqual(skipped["interruptions"][-1], {"page": 4, "reason": "page-gap",
                                                        "resume_after": {"id": "2026_MH_500020_1", "page": 2}})
        holed = M.scan(M.new_scan(), [F.full_listing()[i] for i in (0, 1, 3)])
        self.assertEqual((holed["result"], len(holed["ids"]), holed["interruptions"][-1]["reason"]),
                         ("interrupted", 20, "page-gap"))

    def test_a_replay(self):
        again = self.assert_replay("b16-10", run_10, D10)
        self.assertEqual(len(again["ids"]), 40)


class TestGroupB16_2(B16Case):
    """B16-2 An expired list page keeps the earlier roster with a gap; a changed final page adds its new ID once."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual((out["week1"]["verified_at"], len(out["week1"]["roster"])), (T1, 37))
        self.assertEqual(out["week2"]["verified_at"], T1)
        self.assertEqual(out["week2"]["roster"], out["week1"]["roster"])
        self.assertEqual(out["week2"]["gaps"], [{"at": T2, "reason": "stale_session", "page": 1}])
        self.assertEqual(out["final"], {"changed": True, "reason": None, "new_ids": ["2026_MH_500041_1"],
                                        "dropped": []})
        self.assertEqual(len(out["ids"]), 41)
        self.assertEqual(out["again"], {"changed": False, "reason": None, "new_ids": [], "dropped": []})
        self.assertEqual(out["ids_again"], out["ids"])
        self.assert_replay("b16-g2", run_g2, DG2)
