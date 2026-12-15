"""B28 group 1 (Manipur): A, B and A-prime runs on route health, works invitations, PHED orders, civic index, extensions."""
from v3.b28 import fixtures as F
from v3.b28 import manipur as M
from v3.b28.common import diff, digest
from v3.b28.tests.base import B28Case

D01 = "600328e69b1af5fd2888365276b970341d574bfc9912cad3531a37f7d9678547"
D02 = "8dc7c995fe5dfb9ff1e92336e1c4bdf03baaf4dbfb745689de6e63b4675105da"
D03 = "abdab8ccbee71b56b80d29e052ffa49d75f71586a345df015d784a4463b4d3c4"
D04 = "1f38ee71831e439844243650da231aa82ef9dc956f65aa767687ca46d9b5a8ed"
D05 = "12f2d69cbe1b88039944a8eeec7e424c3f1e634250c46c7677cdf418ecbdba9f"
DG1 = "d67db49c238b4faf46fe446f62e01f8a575ea895a4a15de9c717607fa782f609"
N31 = "SYN-PWD/MN/BD-II/NIT-31/2026-27"
DIVISION = "SYN Building Division No. II"
MOIRANG = "SYN-MN-ULB-MOIRANG|SYN-MMC/ENG/14/2026-27"
BISHNUPUR = "SYN-MN-ULB-BISHNUPUR|SYN-BMC/ENG/03/2026-27"


def run_01(state="available"):
    return M.department_view(F.mn_routes(state), F.mn_department_records(), F.WINDOW["id"])


def run_02(outage=False):
    return M.read_works_invitation(F.mn_works_invitation(), None if outage else F.mn_state_lookup())


def run_03(clinical=False):
    return M.classify_health(F.mn_health_orders(clinical), F.MN_OFFICES)


def run_04(state_register="ok"):
    return M.civic_index(F.mn_civic_notices(), F.MN_MUNICIPALITIES, F.mn_checks(state_register))


def run_05(local=False):
    return M.apply_local_extensions(F.mn_district_bids(), F.mn_extensions(local), F.mn_state_feed())


def run_g1(state_gap=False):
    return M.group_check(F.mn_group(state_gap))


class TestB28_01(B28Case):
    """B28.01 An unavailable statewide listing leaves verified department records visible with their own evidence."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual([(v["id"], v["evidence_url"]) for v in out["visible"]],
                         [("MN-N1", F.MN_PHED + "/tenders/t-07.pdf"), ("MN-N2", F.MN_PWD + "/notices/nit-31.pdf")])
        self.assertEqual(out["held"], [{"id": "MN-N3", "reason": "not-independently-verified",
                                        "evidence_url": F.MN_STATE + "/active/row-32"}])
        self.assertEqual(out["statewide"], {"MN-STATE": "available"})
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01("unavailable")
        self.assertEqual(out["statewide"], {"MN-STATE": "unavailable"})
        self.assertEqual(out["route_health"]["MN-STATE"]["status"], "unavailable")
        self.assertEqual(out["visible"], original["visible"])
        self.assertEqual(out["held"], original["held"])
        for route in ("MN-PHED", "MN-PWD"):
            self.assertEqual(out["route_health"][route], original["route_health"][route])
        self.assertEqual(list(diff(original, out)), ["route_health", "statewide"])
        records = F.mn_department_records()
        records[0]["evidence"]["route"] = "MN-UNLISTED"
        err = self.rejected(M.department_view, F.mn_routes("unavailable"), records, F.WINDOW["id"])
        self.assertEqual((err.reason, err.detail), ("evidence-route-unknown", {"record": "MN-N1", "route": "MN-UNLISTED"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-01", run_01, D01, between=lambda: run_01("unavailable"))
        self.assertEqual(len(again["visible"]), 2)


class TestB28_02(B28Case):
    """B28.02 A works invitation keeps its issuing division and sites during a statewide outage."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual((out["ref"], out["division"]), (N31, DIVISION))
        self.assertEqual([s["site"] for s in out["sites"]], ["SYN Government Higher Secondary School, Moirang",
                                                             "SYN Primary Health Sub-Centre, Kumbi"])
        self.assertEqual(out["source"], {"url": F.MN_PWD + "/notices/nit-31.pdf", "issued_on": "2026-11-05",
                                         "observed_at": "2026-11-09T10:40"})
        self.assertEqual((out["state_cross_ref"], out["state_lookup"]), ("SYN-2026_MNPWD_31207_1", "matched"))
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(outage=True)
        self.assertEqual((out["state_cross_ref"], out["state_lookup"]), (None, "unavailable"))
        for field in ("ref", "division", "sites", "source"):
            self.assertEqual(out[field], original[field])
        bare = F.mn_works_invitation(header="Office of the SYN Public Works Department, Manipur")
        err = self.rejected(M.read_works_invitation, bare, F.mn_state_lookup())
        self.assertEqual((err.reason, err.detail), ("division-missing", {"ref": N31}))

    def test_a_replay(self):
        again = self.assert_replay("b28-02", run_02, D02, between=lambda: run_02(outage=True))
        self.assertEqual(again["division"], DIVISION)


class TestB28_03(B28Case):
    """B28.03 A water supply contract stays apart from a clinical order that shares a public-health heading."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual(out["groups"], {"water": ["MN-O1", "MN-O2"], "clinical": [], "review": []})
        self.assertEqual([(r["dept_code"], r["category"]) for r in out["rows"]], [("PHED", "water"), ("PHED", "water")])
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(clinical=True)
        self.assertIn("Public Health", F.mn_health_orders(True)[2]["heading"])
        self.assertEqual(out["groups"], {"water": ["MN-O1", "MN-O2"], "clinical": ["MN-O3"], "review": []})
        self.assertEqual(out["rows"][2], {"id": "MN-O3", "ref": "SYN-DHS/MN/PUR/22/2026-27", "office": "SYN-MN-HFW-DHS",
                                          "dept_code": "HFW", "category": "clinical", "group": "clinical"})
        self.assertEqual(out["rows"][:2], original["rows"])
        orders = F.mn_health_orders(True)
        orders[0]["service"] = "Supply of diagnostic reagents"
        mixed = M.classify_health(orders, F.MN_OFFICES)
        self.assertEqual(mixed["groups"]["review"], ["MN-O1"])

    def test_a_replay(self):
        again = self.assert_replay("b28-03", run_03, D03, between=lambda: run_03(clinical=True))
        self.assertEqual(again["groups"]["clinical"], [])


class TestB28_04(B28Case):
    """B28.04 District-board civic index entries ignore the state register check result."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(sorted(out["index"]), [BISHNUPUR, MOIRANG])
        self.assertEqual((out["index"][MOIRANG]["hosted_on"], out["index"][MOIRANG]["availability"]),
                         ("district:Bishnupur", "available"))
        self.assertEqual(out["unresolved"], [{"id": "MN-C3", "reason": "signatory-not-in-municipal-register",
                                              "signed_by": "SYN Kumbi Nagar Panchayat"}])
        self.assertEqual(out["checks"], {"district_board:Bishnupur": "ok", "state_register": "ok"})
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04("interrupted")
        self.assertEqual(out["checks"], {"district_board:Bishnupur": "ok", "state_register": "interrupted"})
        self.assertEqual(out["index"], original["index"])
        self.assertEqual(out["unresolved"], original["unresolved"])
        self.assertEqual(list(diff(original, out)), ["checks"])

    def test_a_replay(self):
        again = self.assert_replay("b28-04", run_04, D04, between=lambda: run_04("interrupted"))
        self.assertEqual(again["index"][MOIRANG]["availability"], "available")


class TestB28_05(B28Case):
    """B28.05 A local extension updates the matching district bid while statewide amendment coverage stays unresolved."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual([(b["district"], b["deadline"]) for b in out["bids"]],
                         [("Bishnupur", "2026-11-20T15:00"), ("Thoubal", "2026-11-21T15:00")])
        self.assertEqual((out["amendment_log"], out["review"]), ([], []))
        self.assertEqual(out["statewide_amendment_coverage"], {"route": "MN-STATE-AMEND", "status": "unresolved"})
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(local=True)
        bishnupur, thoubal = out["bids"]
        self.assertEqual((bishnupur["deadline"], bishnupur["history"]),
                         ("2026-11-27T15:00", [{"from": "2026-11-20T15:00", "to": "2026-11-27T15:00", "by": "MN-EXT-1"}]))
        self.assertEqual(thoubal, original["bids"][1])
        self.assertEqual(thoubal["bid_no"], bishnupur["bid_no"])
        self.assertEqual(out["amendment_log"], [{"extension": "MN-EXT-1", "bid_no": "SYN-MC/ENG/14/2026-27",
                                                 "district": "Bishnupur", "channel_observed": "district-board",
                                                 "url": F.MN_DISTRICT + "/bishnupur/civic/14-ext-1",
                                                 "issued_on": "2026-11-18"}])
        self.assertEqual(out["statewide_amendment_coverage"]["status"], "unresolved")
        stray = F.mn_extensions(local=True)
        stray[0]["district"] = "Imphal East"
        miss = M.apply_local_extensions(F.mn_district_bids(), stray, F.mn_state_feed())
        self.assertEqual((miss["bids"], miss["review"]),
                         (original["bids"], [{"id": "MN-EXT-1", "reason": "no-matching-district-bid"}]))

    def test_a_replay(self):
        again = self.assert_replay("b28-05", run_05, D05, between=lambda: run_05(local=True))
        self.assertEqual(again["amendment_log"], [])


class TestGroupB28_1(B28Case):
    """B28-1 A state-level gap does not suppress an available district or department notice."""

    def test_group_check(self):
        original = run_g1()
        self.assertEqual(original["available"], ["MN-C1", "MN-C2", "MN-N1", "MN-N2"])
        self.assertEqual((original["state_gaps"], original["amendment_coverage"]), ([], "checked"))
        gap = run_g1(state_gap=True)
        self.assertEqual(gap["state_gaps"], ["MN-STATE", "MN-STATE-AMEND", "state_register"])
        self.assertEqual(gap["available"], original["available"])
        self.assertEqual(gap["works"], {"division": DIVISION, "sites": 2})
        self.assertEqual(gap["district_deadlines"], {"Bishnupur": "2026-11-27T15:00", "Thoubal": "2026-11-21T15:00"})
        private_diff = diff(original, gap)
        self.assertEqual(sorted(private_diff), ["amendment_coverage", "state_gaps", "state_lookup", "state_register",
                                                "statewide"])
        self.assert_replay("b28-g1", run_g1, DG1, between=lambda: run_g1(state_gap=True))
