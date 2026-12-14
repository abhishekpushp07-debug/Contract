"""B14 group 2 (MP Tenders): A, B and A-prime runs on synthetic organisation pages, views, traces and listings."""
from v3.b14 import fixtures as F
from v3.b14 import mptenders as M
from v3.b14.common import digest
from v3.b14.tests.base import B14Case

D06 = "9d13f156e2d1d38a240b12f82ad07230f6ce26258008292d861556be7ccd0b06"
D07 = "1bf7eadba3a637fef293e9e6cb0e9e5374aaa1d051ab2c31e2c4035dc222381f"
D08 = "559b6c04b2538a1a6744398c95731fdf487a0570b1a65834111f387454d6fbe1"
D09 = "5619eca0998448e0acf862f6c5cd68e95d69677772e8286ceeca70db6d5ba544"
D10 = "29caa6b2ad2117777dcbe49baf410c986a89d773f360012d16c56c8b6d5d5aa3"
DG2 = "2d0eed1ffd77ea8fd99bd3451b5897d33a9a0cd546fd95a6ed66a0dd2b5859f4"
T1, T2 = "2026-12-14T10:00", "2026-12-21T10:00"


def run_06(expired=False):
    return M.read_routes(F.org_pages(expired))


def run_07(other_district=False, loc_filters=None):
    return M.join_views(F.org_view(), F.loc_view(other_district, loc_filters))


def run_08(session_link=False, drop_finance=False):
    return M.trace_rfp(F.rfp_notices(session_link), F.rfp_listing(drop_finance))


def run_09(other_utility=False):
    return M.attribute_enquiries(F.enquiry_links(other_utility), F.LANDINGS, F.MPPGCL_VERIFIED)


def run_10(union_site_in_mp=False):
    return M.mp_buyers(F.central_notices(union_site_in_mp), F.MP_OFFICES)


def run_g2(expired_at_t2=True):
    empty = {"organisations": {}, "verified_at": None, "gaps": []}
    first = M.refresh_roster(empty, M.read_org_table(F.org_pages()["view"]), T1)
    week1 = M.period_view(first, F.org_view(), F.loc_view(), "2026-12-14")
    second = M.refresh_roster(first, M.read_org_table(F.org_pages(expired_at_t2)["view"]), T2)
    week2_filters = dict(F.FILTERS, **{"from": "2026-12-15", "to": "2026-12-21"})
    week2 = M.period_view(second, F.org_view(week2_filters), F.loc_view(filters=week2_filters), "2026-12-21")
    return {"t1": first, "week1": week1, "t2": second, "week2": week2}


class TestB14_06(B14Case):
    """B14.06 A legacy HTTP 200 session-expired page is rejected as a roster and its restriction is recorded."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual(out["view"]["state"], "listed")
        self.assertEqual(out["view"]["roster"]["Public Works Department"], 14)
        self.assertEqual(len(out["view"]["roster"]), 4)
        self.assertIsNone(out["view"]["restriction"])
        self.assertEqual(out["export"], out["view"])
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(expired=True)
        self.assertEqual(out["view"], {"state": "stale-session", "status": 200, "roster": None,
                                       "restriction": {"kind": "stale-session", "status": 200,
                                                       "url": "https://mptenders.invalid/org-view"}})
        self.assertEqual(out["export"], original["export"])
        captcha = dict(F.org_pages()["view"], text="Enter the verification code to continue")
        self.assertEqual(M.read_org_table(captcha)["restriction"]["kind"], "access-limited")
        legacy = dict(F.org_pages()["view"], route="legacy-session")
        self.assertEqual(self.rejected(M.read_org_table, legacy).reason, "route-not-permitted")

    def test_a_replay(self):
        again = self.assert_replay("b14-06", run_06, D06)
        self.assertEqual(again["view"]["state"], "listed")


class TestB14_07(B14Case):
    """B14.07 Same-filter views join on tender ID and keep both the buying office and the delivery district."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["joined"]["2026_UAD_400202_1"], {
            "organisation": "Urban Administration and Development||BMC Bhopal", "office_district": "Bhopal",
            "delivery_districts": ["Bhopal"], "differs": False})
        self.assertEqual((out["only_org"], out["only_location"]), (["2026_PHED_400404_1"], ["2026_FIN_412345_1"]))
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(other_district=True)
        self.assertEqual(out["joined"]["2026_UAD_400202_1"], {
            "organisation": "Urban Administration and Development||BMC Bhopal", "office_district": "Bhopal",
            "delivery_districts": ["Raisen"], "differs": True})
        for tid in ("2026_PWD_400101_1", "2026_WRD_400303_1"):
            self.assertEqual(out["joined"][tid], original["joined"][tid])
        self.assertEqual(out["only_org"], original["only_org"])
        err = self.rejected(run_07, loc_filters=dict(F.FILTERS, stage="all"))
        self.assertEqual(err.reason, "filter-mismatch")

    def test_a_replay(self):
        again = self.assert_replay("b14-07", run_07, D07)
        self.assertFalse(again["joined"]["2026_UAD_400202_1"]["differs"])


class TestB14_08(B14Case):
    """B14.08 The Finance IFMIS RFP keeps a durable MP Tenders ID; a session link alone stays unresolved."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["MP09-SYN-01"], {"department": "Finance", "project_ref": "IFMIS-NG/SI/2026/01",
                                              "tender_id": "2026_FIN_412345_1", "id_source": "listing",
                                              "link_durable": True, "state": "traced", "reason": None})
        self.assertEqual((out["MP09-SYN-02"]["state"], out["MP09-SYN-02"]["reason"]),
                         ("unresolved", "session-link-only"))
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(session_link=True)
        fin = out["MP09-SYN-01"]
        self.assertEqual((fin["tender_id"], fin["id_source"], fin["link_durable"]),
                         ("2026_FIN_412345_1", "listing", False))
        self.assertEqual(out["MP09-SYN-02"], original["MP09-SYN-02"])
        alone = run_08(session_link=True, drop_finance=True)["MP09-SYN-01"]
        self.assertEqual((alone["tender_id"], alone["state"], alone["reason"]), (None, "unresolved", "session-link-only"))
        durable_only = run_08(drop_finance=True)["MP09-SYN-01"]
        self.assertEqual((durable_only["tender_id"], durable_only["id_source"]), ("2026_FIN_412345_1", "durable-link"))

    def test_a_replay(self):
        again = self.assert_replay("b14-08", run_08, D08)
        self.assertEqual(again["MP09-SYN-01"]["state"], "traced")


class TestB14_09(B14Case):
    """B14.09 An enquiry listing is attributed to MPPGCL only after its displayed organisation is confirmed."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual(out["ENQ-SGTPS"], {"state": "attributed", "buyer": "SYN-CIN-MPPGCL-0001",
                                            "displayed": "Madhya Pradesh Power Generating Company Limited",
                                            "notices": ["SYN-ENQ-2026-101", "SYN-ENQ-2026-102"]})
        self.assertEqual(out["ENQ-SSTPP"]["state"], "attributed")
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(other_utility=True)
        self.assertEqual(out["ENQ-SGTPS"], {"state": "held", "buyer": None,
                                            "displayed": "Madhya Pradesh Power Transmission Company Limited",
                                            "reason": "organisation-mismatch", "notices": []})
        self.assertEqual(out["ENQ-SSTPP"], original["ENQ-SSTPP"])
        unread = M.attribute_enquiries(F.enquiry_links(), {}, F.MPPGCL_VERIFIED)
        self.assertEqual(unread["ENQ-SGTPS"]["reason"], "landing-unread")

    def test_a_replay(self):
        again = self.assert_replay("b14-09", run_09, D09)
        self.assertEqual(again["ENQ-SGTPS"]["buyer"], "SYN-CIN-MPPGCL-0001")


class TestB14_10(B14Case):
    """B14.10 GeM and central notices need MP issuer-and-unit evidence; an MP project address alone fails."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["mp_buyer_count"], 2)
        self.assertEqual(out["notices"]["GEM/2026/B/6100001"]["office"], "OFF-SGTPS")
        self.assertEqual(out["notices"]["SYN-CPPP-2026-0042"]["verdict"], "not-mp")
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(union_site_in_mp=True)
        self.assertEqual(out["notices"]["SYN-CPPP-2026-0042"], {"source": "central", "office": None,
                                                                "delivery_in_mp": True,
                                                                "verdict": "mp-delivery-only"})
        self.assertEqual(out["mp_buyer_count"], 2)
        for nid in ("GEM/2026/B/6100001", "GEM/2026/B/6100002", "GEM/2026/B/6100003"):
            self.assertEqual(out["notices"][nid], original["notices"][nid])

    def test_a_replay(self):
        again = self.assert_replay("b14-10", run_10, D10)
        self.assertEqual(again["mp_buyer_count"], 2)


class TestGroupB14_2(B14Case):
    """B14-2 A 200 session-expired screen keeps the old roster date, logs a gap and blocks the next period's join."""

    def test_group_scenario(self):
        out = run_g2()
        self.assertEqual(out["t1"]["verified_at"], T1)
        self.assertEqual(out["week1"]["join"]["joined"]["2026_PWD_400101_1"]["office_district"], "Bhopal")
        self.assertEqual(out["t2"]["verified_at"], T1)
        self.assertEqual(out["t2"]["organisations"], out["t1"]["organisations"])
        self.assertEqual(out["t2"]["gaps"], [{"at": T2, "reason": "stale-session", "status": 200}])
        self.assertEqual(out["week2"], {"join": None, "reason": "stale-roster", "verified_at": T1})
        clean = run_g2(expired_at_t2=False)
        self.assertEqual((clean["t2"]["verified_at"], clean["t2"]["gaps"]), (T2, []))
        self.assertIsNotNone(clean["week2"]["join"])
        self.assert_replay("b14-g2", run_g2, DG2)
