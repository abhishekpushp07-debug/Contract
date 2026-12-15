"""B28 group 3 (Nagaland): A, B and A-prime runs on boards, scans, office hierarchy, signatories and corrections."""
from v3.b28 import fixtures as F
from v3.b28 import nagaland as N
from v3.b28.common import diff, digest
from v3.b28.tests.base import B28Case

D11 = "916fb2c8508fe61fea20d0c2d945a121617bca848c248279a155fa83e13b1f16"
D12 = "dbedb7b09daab517fb33440dba4b9bf48e636a0622b598ae11c4af3b79429879"
D13 = "7f5a9f3620ee46f5676a18dbe558e3910031e5ab02dd2fd0539a23c9804621ff"
D14 = "1814063af7458b368cb223d4a715559ed0589d29ba59e5847283a750cf3325b4"
D15 = "6bf73a94d4c790fed67f4dc9c875ac55cecfd256cfa36e37f90b11e9dd8c7284"
DG3 = "682000ea80214ae38103138cff049d45a00f366bd5d32182b6367a1f92951af9"
CORR1 = F.NL_PWD + "/tenders/t-22/corr-1.pdf"
CORR1_REV = F.NL_PWD + "/tenders/t-22/corr-1-rev.pdf"
ELIG = "Class II contractors registered with SYN PWD Nagaland"


def run_11(scans=False):
    return N.inventory_boards(F.nl_boards(scans))


def run_12(obscure=False):
    return N.read_scans(F.nl_scans(obscure))


def run_13(renamed=False):
    return N.resolve_divisions(F.nl_works_notices(renamed), F.nl_hierarchy(renamed))


def run_14(same_title=False):
    return N.count_signatories(F.nl_invitations(same_title), F.NL_DISTRICT_REGISTER, F.NL_URBAN_REGISTER)


def run_15(replaced=False):
    return N.correction_history(F.NL_BID, F.nl_corrections(replaced))


def run_g3(obscure=False):
    return N.group_check(F.nl_group(obscure))


class TestB28_11(B28Case):
    """B28.11 A board carrying only dated scans stays inventoried without searchable tender numbers."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual([(b["board"], b["medium"], b["searchable"]) for b in out["boards"]],
                         [("NL-B1", "text-rows", True), ("NL-B2", "text-rows", True), ("NL-B3", "scanned", False)])
        self.assertEqual(out["boards"][0]["tender_numbers"], [F.NL_T22, "SYN-PWD/NL/KOH/T-23/2026-27"])
        self.assertEqual((out["count"], out["scan_only"]), (3, ["NL-B3"]))
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(scans=True)
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["boards"][0], {"board": "NL-B1", "department": "SYN-NL-PWD", "page": F.NL_PWD + "/tenders",
                                            "medium": "scanned", "searchable": False, "items": 2, "tender_numbers": []})
        self.assertEqual(out["boards"][1:], original["boards"][1:])
        self.assertEqual((out["searchable"], out["scan_only"]), (["NL-B2"], ["NL-B1", "NL-B3"]))
        boards = F.nl_boards(scans=True)
        del boards[0]["items"][0]["dated"]
        err = self.rejected(N.inventory_boards, boards)
        self.assertEqual((err.reason, err.detail), ("item-undated", {"board": "NL-B1", "item": 1}))

    def test_a_replay(self):
        again = self.assert_replay("b28-11", run_11, D11, between=lambda: run_11(scans=True))
        self.assertEqual(again["count"], 3)


class TestB28_12(B28Case):
    """B28.12 A reference that fails the printed pattern is queued for a person with its page location."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual([(r["scan"], r["ref"]) for r in out["read"]],
                         [("NL-S1", "SYN-UDD/NL/DMP/NIT-07/2026-27"), ("NL-S2", "SYN-PWD/NL/KOH/T-23/2026-27")])
        self.assertEqual(out["review_queue"], [])
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(obscure=True)
        self.assertEqual(out["review_queue"], [{"scan": "NL-S1", "source_page": F.NL_UDD + "/notices",
                                                "file": F.NL_UDD + "/notices/nit-07.pdf", "page_no": 1, "ref": None,
                                                "transcribed": "SYN-UDD/NL/DMP/NIT-0�/2026-27",
                                                "status": "awaiting-manual-verification"}])
        self.assertEqual(out["read"], [original["read"][1]])
        scans = F.nl_scans()
        scans[1]["permitted"] = False
        err = self.rejected(N.read_scans, scans)
        self.assertEqual((err.reason, err.detail), ("scan-not-permitted", {"scan": "NL-S2"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-12", run_12, D12, between=lambda: run_12(obscure=True))
        self.assertEqual(len(again["read"]), 2)


class TestB28_13(B28Case):
    """B28.13 Office-code parentage, not a shared division name, decides the agency."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual(out["by_agency"], {"SYN-NL-PWD": ["NL-W1"], "SYN-NL-POWER": ["NL-W2"]})
        self.assertEqual(out["shared_names"], [])
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(renamed=True)
        self.assertEqual(out["divisions"][1]["name"], out["divisions"][0]["name"])
        self.assertEqual(out["by_agency"], original["by_agency"])
        self.assertEqual(out["divisions"][0], original["divisions"][0])
        self.assertEqual(out["shared_names"], [{"name": "syn works division, kohima",
                                                "agencies": ["SYN-NL-POWER", "SYN-NL-PWD"]}])
        notices = F.nl_works_notices(True)
        del notices[1]["office_code"]
        err = self.rejected(N.resolve_divisions, notices, F.nl_hierarchy(True))
        self.assertEqual((err.reason, err.detail), ("office-code-unresolved", {"notice": "NL-W2"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-13", run_13, D13, between=lambda: run_13(renamed=True))
        self.assertEqual(again["divisions"][1]["agency"], "SYN-NL-POWER")


class TestB28_14(B28Case):
    """B28.14 A district office and an urban council issuing similar jobs keep separate signatories and buyer counts."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual([(s["tier"], s["buyer_code"], s["signed_as"]) for s in out["signatories"]],
                         [("district", "SYN-NL-DC-DMP", "Deputy Commissioner"),
                          ("urban", "SYN-NL-ULB-DMP", "Administrator")])
        self.assertEqual((out["buyer_counts"], out["same_title"]), ({"district": 1, "urban": 1}, []))
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(same_title=True)
        self.assertEqual(out["same_title"], [["NL-I1", "NL-I2"]])
        self.assertEqual(out["signatories"], original["signatories"])
        self.assertEqual(out["buyer_counts"], {"district": 1, "urban": 1})
        self.assertEqual(list(diff(original, out)), ["same_title"])
        both = dict(F.NL_URBAN_REGISTER, **F.NL_DISTRICT_REGISTER)
        err = self.rejected(N.count_signatories, F.nl_invitations(True), F.NL_DISTRICT_REGISTER, both)
        self.assertEqual((err.reason, err.detail), ("signature-register-ambiguous", {"invitation": "NL-I1"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-14", run_14, D14, between=lambda: run_14(same_title=True))
        self.assertEqual(again["buyer_counts"], {"district": 1, "urban": 1})


class TestB28_15(B28Case):
    """B28.15 A superseding correction is appended beside the old link, never written over it."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out["entries"], [{"correction": "NL-CR-1", "link": CORR1, "issued_on": "2026-11-10",
                                           "changed": {"completion": {"before": "6 (six) months",
                                                                      "after": "8 (eight) months"}},
                                           "replaces": None}])
        self.assertEqual(out["terms"]["eligibility"], ELIG)
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(replaced=True)
        self.assertEqual(out["entries"][0], original["entries"][0])
        self.assertEqual(out["entries"][1], {"correction": "NL-CR-1", "link": CORR1_REV, "issued_on": "2026-11-14",
                                             "changed": {"eligibility": {"before": ELIG, "after": "Class I or " + ELIG}},
                                             "replaces": CORR1})
        self.assertEqual(out["terms"], {"eligibility": "Class I or " + ELIG, "completion": "8 (eight) months"})
        self.assertEqual(out["bid"], original["bid"])
        again = N.correction_history(F.NL_BID, F.nl_corrections(True) + F.nl_corrections(True))
        self.assertEqual(again["entries"], out["entries"])

    def test_a_replay(self):
        again = self.assert_replay("b28-15", run_15, D15, between=lambda: run_15(replaced=True))
        self.assertEqual(len(again["entries"]), 1)


class TestGroupB28_3(B28Case):
    """B28-3 An official scanned invitation may lack a machine-readable reference and still be inventoried and counted."""

    def test_group_check(self):
        original = run_g3()
        self.assertEqual((original["notice_count"], original["awaiting"]), (2, []))
        self.assertEqual(original["scan_only"], ["NL-B1", "NL-B3"])
        changed = run_g3(obscure=True)
        self.assertEqual((changed["notice_count"], changed["awaiting"]), (2, ["NL-S1"]))
        self.assertEqual(changed["notices"][0], {"scan": "NL-S1", "ref": None, "status": "awaiting-manual-verification",
                                                 "agency": "SYN-NL-UDD", "source_page": F.NL_UDD + "/notices"})
        self.assertEqual(changed["notices"][1], original["notices"][1])
        self.assertEqual(changed["boards"], original["boards"])
        self.assertEqual(sorted(diff(original, changed)), ["awaiting", "notices"])
        self.assert_replay("b28-g3", run_g3, DG3, between=lambda: run_g3(obscure=True))
