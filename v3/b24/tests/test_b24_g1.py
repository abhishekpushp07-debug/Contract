"""B24 group 1 (Jharkhand): A, B and A-prime runs on synthetic queries, invitations, rosters, registers and changes."""
from v3.b24 import fixtures as F
from v3.b24 import jharkhand as J
from v3.b24.common import diff, digest
from v3.b24.tests.base import B24Case

D01 = "8273f7d51f17696e9db339372aaa7f5a1b30ba8dd891e4183b212129f33c06fa"
D02 = "fb93a1eb2060012129de276cbe7a28ed892bdd381dba209141c2092a30b6c56e"
D03 = "0110e452f054307b394f5a5372b7572ac057a05d657ca7e50fd55fb0fae74d03"
D04 = "d940f42103de73b860a062a706e5a015a1263d9b1e866a1020dc8fa75ed36498"
D05 = "a26afcfc35b9d99e0e9f4affc0440bb463b46c0583a1936059cb169c7388a5f7"
DG1 = "93c171c693808b83119cb3979942e420db401229e3a3bdf6a94b982e92501183"
COAL = "SYN-COALSUB-RANCHI-AREA"


def receipts():
    return [J.record_query(q) for q in F.jh_queries()[:2]]


def run_01(extend=False):
    rs = receipts()
    return {"receipts": [r["key"] for r in rs], "claims": [J.verify_claim(rs, c) for c in F.jh_claims(extend)]}


def run_02(postal="Ranchi", drop=False):
    return J.read_construction(F.jh_construction(postal, drop))


def run_03(coal=False):
    return J.build_roster(F.jh_candidates(coal), F.JH_PARENTS)


def run_04(archive_find=False):
    return J.sample_register(F.jh_register(archive_find))


def run_05(returns_original=False):
    checks = [J.list_check(F.jh_listing(), c["original"]) for c in F.JH_CHANGES]
    responses = F.jh_change_responses(returns_original)
    traces = [J.trace_amendment(c, responses[c["id"]]) for c in F.JH_CHANGES]
    return {"availability": J.amendment_availability(checks, traces), "traces": traces}


def run_g1(coal=True, parents=None):
    return J.group_check(F.jh_queries()[:2], F.jh_candidates(coal), parents or F.JH_PARENTS, F.jh_group_notices(coal))


class TestB24_01(B24Case):
    """B24.01 A department notice is verified only for the listing period and office a query inspected."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual([c["status"] for c in out["claims"]], ["verified", "verified"])
        self.assertEqual(out["claims"][0]["verified"], [["2026-11-01", "2026-11-30"]])
        self.assertEqual(out["claims"][0]["unverified"], [])
        self.assertEqual(out["claims"][1]["verified"], [["2026-11-01", "2026-11-15"]])
        self.assertEqual(len(out["receipts"]), 2)
        self.assertTrue(all(k.startswith("B24-JHQ-") for k in out["receipts"]))
        err = self.rejected(J.record_query, F.jh_queries()[2])
        self.assertEqual((err.reason, err.detail),
                         ("query-not-successful", {"office": "SYN-JH-BCD-DUMKA", "outcome": "access-error"}))
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(extend=True)
        rcd = out["claims"][0]
        self.assertEqual(rcd["claimed"], ["2026-11-01", "2026-12-31"])
        self.assertEqual(rcd["status"], "partial")
        self.assertEqual(rcd["verified"], [["2026-11-01", "2026-11-30"]])
        self.assertEqual(rcd["unverified"], [["2026-12-01", "2026-12-31"]])
        self.assertEqual(rcd["receipts"], original["claims"][0]["receipts"])
        self.assertEqual(out["claims"][1], original["claims"][1])
        self.assertEqual(out["receipts"], original["receipts"])
        other_office = J.verify_claim(receipts(), {"office_id": F.DWSD, "ref": F.NIT12, "start": "2026-11-01",
                                                   "end": "2026-11-30"})
        self.assertEqual((other_office["status"], other_office["receipts"], other_office["verified"]),
                         ("unverified", [], []))

    def test_a_replay(self):
        again = self.assert_replay("b24-01", run_01, D01, between=lambda: run_01(extend=True))
        self.assertEqual(again["claims"][0]["status"], "verified")


class TestB24_02(B24Case):
    """B24.02 The contracting division's postal address stays apart from the scheduled works districts."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(out["sites"], ["Gumla", "Khunti"])
        self.assertEqual([(r["row"], r["district"], r["block"]) for r in out["schedule"]],
                         [(1, "Khunti", "Murhu"), (2, "Gumla", "Basia")])
        self.assertEqual(out["contracting_division"], {"name": "SYN Road Division, Ranchi",
                                                       "postal_address": "SYN Works Bhawan, Ranchi 834001",
                                                       "postal_district": "Ranchi"})
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(postal="Hazaribagh")
        self.assertEqual(out["contracting_division"]["postal_district"], "Hazaribagh")
        self.assertEqual(out["contracting_division"]["postal_address"], "SYN Works Bhawan, Hazaribagh 834001")
        self.assertEqual(out["sites"], ["Gumla", "Khunti"])
        self.assertEqual(out["schedule"], original["schedule"])
        self.assertEqual(out["schedule_digest"], original["schedule_digest"])
        self.assertNotIn("Hazaribagh", out["sites"])
        err = self.rejected(run_02, "Hazaribagh", True)
        self.assertEqual((err.reason, err.detail), ("site-district-missing", {"ref": F.NIT12, "row": 2}))

    def test_a_replay(self):
        again = self.assert_replay("b24-02", run_02, D02, between=lambda: run_02(postal="Hazaribagh"))
        self.assertEqual(again["sites"], ["Gumla", "Khunti"])


class TestB24_03(B24Case):
    """B24.03 A central coal subsidiary with a local address stays outside the state mineral and rural roster."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual([b["id"] for b in out["roster"]], ["SYN-JH-DMF-RANCHI", "SYN-JH-MINCORP", "SYN-JH-RURAL-SOC"])
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["excluded"], [])
        self.assertEqual(out["unverified"], [{"id": "SYN-JH-NEWBODY", "reason": "parent-record-missing"}])
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(coal=True)
        self.assertEqual(out["roster"], original["roster"])
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["excluded"], [{"id": COAL, "controller": "central:coal-ministry", "address_state": "JH",
                                            "reason": "not-state-controlled"}])
        self.assertEqual(out["unverified"], original["unverified"])
        self.assertNotIn(COAL, [b["id"] for b in out["roster"]])

    def test_a_replay(self):
        again = self.assert_replay("b24-03", run_03, D03, between=lambda: run_03(coal=True))
        self.assertEqual(again["count"], 3)


class TestB24_04(B24Case):
    """B24.04 A district notice found only in the archive counts against its original publication quarter."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["periods"], {
            "FY2026-27-Q2": {"count": 1, "refs": ["SYN-DC-DHN/11/2026"]},
            "FY2026-27-Q3": {"count": 3, "refs": ["SYN-DC-RNC/45/2026", "SYN-DC-RNC/51/2026", "SYN-DC-DHN/19/2026"]}})
        self.assertEqual(out["late_found"], [])
        self.assertEqual(out["total"], 4)
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(archive_find=True)
        self.assertEqual(out["periods"]["FY2026-27-Q2"],
                         {"count": 2, "refs": ["SYN-DC-DHN/11/2026", "SYN-DC-PLM/08/2026"]})
        self.assertEqual(out["periods"]["FY2026-27-Q3"], original["periods"]["FY2026-27-Q3"])
        self.assertEqual(out["late_found"], [{"ref": "SYN-DC-PLM/08/2026", "district": "Palamu",
                                              "published_in": "FY2026-27-Q2", "found_in": "FY2026-27-Q3"}])
        self.assertEqual(out["total"], 5)
        rows = F.jh_register(archive_find=True)
        rows[-1]["published_on"] = ""
        err = self.rejected(J.sample_register, rows)
        self.assertEqual((err.reason, err.detail), ("publication-date-missing", {"ref": "SYN-DC-PLM/08/2026"}))

    def test_a_replay(self):
        again = self.assert_replay("b24-04", run_04, D04, between=lambda: run_04(archive_find=True))
        self.assertEqual(again["total"], 4)


class TestB24_05(B24Case):
    """B24.05 A working invitation link leaves amendment availability unresolved until a change is traced."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["availability"]["invitation_links"], {F.NIT12: "listed", F.DW07: "listed"})
        self.assertEqual(out["availability"]["amendments"], {F.NIT12: "available", F.DW07: "available"})
        self.assertEqual([(t["status"], t["change_no"], t["issued_on"]) for t in out["traces"]],
                         [("traced", 1, "2026-11-18"), ("traced", 1, "2026-11-09")])
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(returns_original=True)
        self.assertEqual(out["availability"]["amendments"], {F.NIT12: "unresolved", F.DW07: "available"})
        self.assertEqual((out["traces"][0]["status"], out["traces"][0]["reason"]),
                         ("unresolved", "change-link-returned-invitation"))
        self.assertEqual(out["availability"]["invitation_links"], original["availability"]["invitation_links"])
        self.assertEqual(out["availability"]["evidence"]["list"], original["availability"]["evidence"]["list"])
        self.assertEqual(out["traces"][1], original["traces"][1])

    def test_a_replay(self):
        again = self.assert_replay("b24-05", run_05, D05, between=lambda: run_05(returns_original=True))
        self.assertEqual(again["availability"]["amendments"][F.NIT12], "available")


class TestGroupB24_1(B24Case):
    """B24-1 A coal subsidiary does not become a state agency because of its Jharkhand address."""

    def test_group_check(self):
        without = run_g1(coal=False)
        out = run_g1()
        coal_ref = "SYN-COALSUB/RNC-AREA/31/2026-27"
        self.assertEqual(out["levels"][coal_ref], {"buyer": COAL, "level": "outside-state-roster",
                                                   "division_district": "Ranchi", "sites": ["Ramgarh"]})
        self.assertEqual(out["levels"]["SYN-JSMC/RNC/04/2026-27"]["level"], "state")
        self.assertEqual(out["roster"], without["roster"])
        self.assertEqual(out["state_sample"], without["state_sample"])
        self.assertEqual(out["state_sample"], {"FY2026-27-Q3": {"count": 1, "refs": ["SYN-JSMC/RNC/04/2026-27"]}})
        self.assertEqual(sorted(diff(without, out)), ["excluded", "levels"])
        parents = dict(F.JH_PARENTS)
        del parents["SYN-COALSUB"]
        orphan = run_g1(parents=parents)
        self.assertEqual(orphan["levels"][coal_ref]["level"], "unverified")
        self.assertEqual(orphan["state_sample"], without["state_sample"])
        again = self.assert_replay("b24-g1", run_g1, DG1, between=lambda: run_g1(coal=False))
        self.assertEqual(again["excluded"], [COAL])
