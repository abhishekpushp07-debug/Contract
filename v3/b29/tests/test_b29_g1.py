"""B29 group 1 (two national frames): A, B and A-prime runs on the bridge, institutions, authorities, demands, rosters."""
from v3.b29 import fixtures as F
from v3.b29 import frames as M
from v3.b29.common import diff, digest
from v3.b29.tests.base import B29Case

D01 = "8adecc1041cc5f56a4abb2d58e7d061f8a811553ae135093e81d8414cbb562e6"
D02 = "4bc37c7df667394d19d9f44826372c8a4cb1c686f9a632924cb81c535768188f"
D03 = "fbf117b72941c53ee4d7e433d2a4f31394d321e236a764bde9f9801c73c8150a"
D04 = "b203afd125567355f7fb070935c17f1beccb3190a4f7d72e42867629c7dfa640"
D05 = "4cad22adb3f4629425407748aa850b8aac418b93f11b76a0eae247e9ea4d5b53"
DG1 = "4dc8156f1c6c8892f207444d897b1b2ddb5bea5dbbcaee57113da1a3023fe4c2"
ECI = "SYN Election Commission of India"
SC = "SYN Supreme Court of India"


def run_01(second_line=False):
    return M.bridge_frames(F.cabinet_scan(), F.budget_demands(), F.bridge_candidates(second_line))


def run_02(beside=False):
    return M.institution_register(F.source_rows(beside))


def run_03(interest=False):
    return M.spending_authorities(F.budget_lines(interest), F.contracting_mandates())


def run_04(shared=False):
    return M.shared_demands(F.state_allocations(), F.treasury_heads(shared), F.publication_tenants())


def run_05(rename=False):
    return M.roster_revision(F.roster_before(), F.roster_after(rename), F.succession_orders(), F.MONITORED)


def run_g1(stress=False):
    return M.group_check(F.group1(stress))


class TestB29_01(B29Case):
    """B29.01 94 Cabinet rows and 102 budget lines reconcile on their own sides through explicit candidate pairs."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual(out["cabinet"], {"rows": 94, "linked": 92, "unlinked": [93, 94], "edition": "2026-01-15"})
        self.assertEqual(out["budget"], {"rows": 102, "linked": 101, "unlinked": [102], "edition": "SYN-EB-2026-27"})
        self.assertEqual(out["links"], 115)
        self.assertEqual(out["one_to_many"][92], [94, 95, 96])
        self.assertEqual(out["many_to_one"][4], [1, 2])
        self.assertEqual((out["status"], out["authority_proven"]), ("candidate-links", False))
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(second_line=True)
        self.assertEqual(out["links"], 116)
        self.assertEqual(out["one_to_many"][33], [35, 102])
        self.assertEqual(out["budget"], {"rows": 102, "linked": 102, "unlinked": [], "edition": "SYN-EB-2026-27"})
        self.assertEqual(out["cabinet"], original["cabinet"])  # entry 33 was already linked: 94 rows, 92 linked
        self.assertNotIn(32, out["one_to_many"])
        self.assertEqual(out["many_to_one"], original["many_to_one"])
        self.assertEqual(sorted(diff(original, out)), ["bridge_digest", "budget", "links", "one_to_many"])
        bad = F.bridge_candidates() + [{"entry": 5, "demand": 5, "basis": "same-number"}]
        err = self.rejected(M.bridge_frames, F.cabinet_scan(), F.budget_demands(), bad)
        self.assertEqual((err.reason, err.detail), ("implicit-pairing", {"entry": 5, "demand": 5, "basis": "same-number"}))
        short = F.budget_demands()
        short["demands"].pop()
        err = self.rejected(M.bridge_frames, F.cabinet_scan(), short, F.bridge_candidates())
        self.assertEqual((err.reason, err.detail), ("budget-numbers", {"count": 101}))

    def test_a_replay(self):
        again = self.assert_replay("b29-01", run_01, D01, between=lambda: run_01(second_line=True))
        self.assertEqual(again["links"], 115)


class TestB29_02(B29Case):
    """B29.02 Courts, commissions and legislatures sit in their own register; proximity never assigns a ministry."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual([(i["name"], i["parent"], i["route"]) for i in out["institutions"]],
                         [(ECI, None, "own-institution"),
                          ("SYN Law Commission", "SYN Ministry of Law and Justice", "documented-parent"),
                          ("SYN Lok Sabha Secretariat", None, "own-institution"),
                          ("SYN Rajya Sabha Secretariat", None, "own-institution"), (SC, None, "own-institution")])
        self.assertEqual(out["proximity_flags"], [{"name": SC, "beside": "SYN Ministry of Home Affairs",
                                                   "action": "ignored-proximity"}])
        self.assertEqual(sorted(out["ministries"]), ["SYN Ministry of Communications", "SYN Ministry of Home Affairs",
                                                     "SYN Ministry of Law and Justice"])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(beside=True)
        self.assertEqual(F.source_rows(True)[1]["ministry"], "SYN Ministry of Law and Justice")
        self.assertEqual(F.source_rows(True)[2]["name"], ECI)
        eci = [i for i in out["institutions"] if i["name"] == ECI][0]
        self.assertEqual((eci["parent"], eci["parent_document"], eci["route"]), (None, None, "own-institution"))
        self.assertIn({"name": ECI, "beside": "SYN Ministry of Law and Justice", "action": "ignored-proximity"},
                      out["proximity_flags"])
        self.assertEqual(out["institutions"], original["institutions"])
        self.assertEqual(out["ministries"], original["ministries"])
        self.assertEqual(list(diff(original, out)), ["proximity_flags"])
        rows = F.source_rows(True)
        rows[2]["parent_link"] = {"parent": "SYN Ministry of Law and Justice", "document": ""}
        err = self.rejected(M.institution_register, rows)
        self.assertEqual((err.reason, err.detail), ("parent-link-undocumented", {"name": ECI}))

    def test_a_replay(self):
        again = self.assert_replay("b29-02", run_02, D02, between=lambda: run_02(beside=True))
        self.assertEqual(len(again["institutions"]), 5)


class TestB29_03(B29Case):
    """B29.03 Only spending lines with a documented contracting mandate add a buyer; transfers and interest never do."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual(out["denominator"], 3)
        self.assertEqual(sorted(out["authorities"]), ["SYN-AUT-IMS", "SYN-PSU-RCE", "SYN-TAX-CIB"])
        self.assertEqual(out["authorities"]["SYN-PSU-RCE"]["lines"], ["SYN-DG-087/5002-03", "SYN-DG-087/5002-04"])
        self.assertEqual([(x["line"], x["reason"]) for x in out["excluded"]],
                         [("SYN-DG-019/3601-11", "transfer-not-spending"), ("SYN-DG-062/3601-02", "transfer-not-spending")])
        self.assertEqual(out["review"], [{"line": "SYN-DG-033/2408-01", "authority": "SYN-BRD-TEA",
                                          "reason": "mandate-unproven"}])
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(interest=True)
        self.assertEqual(out["denominator"], 3)
        self.assertIn({"line": "SYN-DG-088/6858-90", "authority": "SYN-PSU-SBE", "reason": "interest-not-spending"},
                      out["excluded"])
        self.assertNotIn("SYN-PSU-SBE", out["authorities"])
        self.assertEqual(out["authorities"], original["authorities"])
        self.assertEqual(out["review"], original["review"])
        self.assertEqual(list(diff(original, out)), ["excluded"])

    def test_a_replay(self):
        again = self.assert_replay("b29-03", run_03, D03, between=lambda: run_03(interest=True))
        self.assertEqual(again["denominator"], 3)


class TestB29_04(B29Case):
    """B29.04 Allocation, treasury and tenant dates intersect; one head over two departments at once opens a split."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["heads"]["TD-12"], [
            {"dept": "SYN-RDD", "tenant": "syn-rdd", "from": "2025-04-01", "to": "2026-04-01"},
            {"dept": "SYN-PWD", "tenant": "syn-pwd", "from": "2026-04-01", "to": None}])
        self.assertEqual(out["heads"]["TD-20"], [{"dept": "SYN-WRD", "tenant": "syn-wrd", "from": "2025-10-01",
                                                  "to": None}])
        self.assertEqual((out["splits"], out["unpublished"]), ([], []))
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(shared=True)
        self.assertEqual(out["splits"], [{"demand": "TD-12", "departments": ["SYN-PWD", "SYN-RDD"], "from": "2026-04-01",
                                          "status": "review-split"}])
        self.assertEqual(len(out["heads"]["TD-12"]), 3)
        self.assertEqual(out["heads"]["TD-20"], original["heads"]["TD-20"])
        self.assertEqual(out["unpublished"], [])

    def test_a_replay(self):
        again = self.assert_replay("b29-04", run_04, D04, between=lambda: run_04(shared=True))
        self.assertEqual(again["splits"], [])


class TestB29_05(B29Case):
    """B29.05 Both roster denominators are frozen; a rename without an order keeps the old office in review."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual((out["before"]["count"], out["after"]["count"], out["carried_count"]), (6, 5, 5))
        self.assertEqual(out["succeeded"]["O3"], {"successors": ["O7"], "order": "SYN merger order SER/2026/2",
                                                  "effective": "2026-09-01"})
        self.assertEqual((out["review"], out["new_unexplained"]), ([], []))
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(rename=True)
        self.assertEqual(out["review"], [{"key": "O6", "name": "SYN Block Office Rampur", "monitored": False,
                                          "reason": "unresolved-predecessor"}])
        self.assertEqual(out["new_unexplained"], ["O8"])
        self.assertEqual((out["after"]["count"], out["carried_count"]), (5, 6))
        self.assertIn("O6", out["carried_forward"])
        self.assertEqual(out["before"], original["before"])
        self.assertEqual(out["succeeded"], original["succeeded"])
        orders = F.succession_orders() + [{"order": "SYN bad order", "from": ["O6"], "to": ["O9"], "effective": "2026-11-01"}]
        err = self.rejected(M.roster_revision, F.roster_before(), F.roster_after(True), orders, F.MONITORED)
        self.assertEqual((err.reason, err.detail), ("successor-not-in-roster", {"order": "SYN bad order"}))

    def test_a_replay(self):
        again = self.assert_replay("b29-05", run_05, D05, between=lambda: run_05(rename=True))
        self.assertEqual(again["carried_count"], 5)


class TestGroupB29_1(B29Case):
    """B29-1 Institutions and fiscal lines stay out of the ministry frame under all five changed facts together."""

    def test_group_check(self):
        original = run_g1()
        self.assertEqual(original["ministry_frame"]["cabinet_rows"], 94)
        self.assertEqual((original["fiscal_frame"]["budget_lines"], original["fiscal_frame"]["links"]), (102, 115))
        self.assertEqual(original["institutions_leaked_to_ministries"], [])
        self.assertEqual(original["buyer_denominator"], 3)
        stressed = run_g1(stress=True)
        self.assertEqual(stressed["ministry_frame"], original["ministry_frame"])
        self.assertEqual(stressed["institutions"], original["institutions"])
        self.assertEqual(stressed["institutions_leaked_to_ministries"], [])
        self.assertEqual(stressed["buyer_denominator"], 3)
        self.assertEqual(stressed["fiscal_frame"]["excluded_lines"],
                         ["SYN-DG-019/3601-11", "SYN-DG-062/3601-02", "SYN-DG-088/6858-90"])
        self.assertEqual([s["demand"] for s in stressed["splits"]], ["TD-12"])
        self.assertEqual((stressed["roster_review"], stressed["carried_count"]), (["O6"], 6))
        self.assertEqual(sorted(diff(original, stressed)), ["carried_count", "fiscal_frame", "roster_review", "splits"])
        self.assertIn("unproven", stressed["proof_status"])
        self.assert_replay("b29-g1", run_g1, DG1, between=lambda: run_g1(stress=True))
