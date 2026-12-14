"""B22 group 2 (Chandigarh): A, B and A-prime runs on synthetic UT search results, signatures and extensions."""
from v3.b22 import chandigarh as C
from v3.b22 import fixtures as F
from v3.b22.tests.base import B22Case
from v3.b22.common import digest

R = F.registry()
D06 = "499e6dbf8b97db6ca8423475cff99a6ba6d1cf30b33df0a3a3d63e48d611b269"
D07 = "34f47d2843f3ee8a7345ef8a129f3f02c1e22b2d5790afb9cb0d173b056bc845"
D08 = "f7405eb4664042d0f33edaa13e78d832e532b6f8fcbc58408e32ccd0becc7f64"
D09 = "e14405548c26783352f41109b963af56ab0bdf3dba0fc3cf0058c0add9733d64"
D10 = "d6081ec8847b7c212ab8662ef9ed4ef6375578cc260d830c9db7181dddaa2041"
DG2 = "ffad054051727ca2fcdad66e7be05df2eca6cc0705171742888329363a0b514d"


def run_06(add_punjab=False):
    results, matches = F.ut_search(add_punjab)
    return C.ut_route_coverage(results, matches, F.UT_REGISTER, F.registry(), F.WINDOW)


def run_07(drop_department=False):
    return C.ut_contracting_offices(F.ut_invitations(drop_department), F.UT_OFFICES, F.registry())


def run_08(move=False):
    return C.municipal_sample(F.municipal_items(move), F.registry())


def run_09(headline_only=False):
    return C.hospital_projects(F.hospital_invitations(headline_only), F.registry())


def run_10(copy_serial=False):
    return C.apply_extensions(F.issuer_tenders(), F.punjab_extension(copy_serial), F.registry())


def run_g2():
    return C.group_check(F.group2_parts(), F.UT_OFFICES, F.UT_REGISTER, F.registry(), F.WINDOW)


class TestB22_06(B22Case):
    """B22.06 A Punjab office result in the UT search adds nothing to UT administration coverage."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual(out["by_parent"], {"gov:CH": ["CH-R1", "CH-R2", "CH-R3"], "gov:IN": ["CH-R4"]})
        self.assertEqual((out["covered"], out["coverage"]), (["ch:edu", "ch:eng-cd1"], "2/4"))
        self.assertEqual(out["unusable_matches"], [{"result": "CH-R3", "reason": "undated-match"}])
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(add_punjab=True)
        self.assertEqual(out["by_parent"]["gov:PB"], ["CH-R5"])
        self.assertIn({"result": "CH-R5", "government": "gov:PB", "reason": "parent-not-ut"}, out["excluded"])
        self.assertIn({"result": "CH-R5", "reason": "parent-not-ut"}, out["unusable_matches"])
        self.assertEqual((out["covered"], out["coverage"]), (original["covered"], "2/4"))
        self.assertEqual(out["by_parent"]["gov:CH"], original["by_parent"]["gov:CH"])
        results, matches = F.ut_search()
        late = [dict(m, observed_on="2026-11-20") if m["result"] == "CH-R1" else m for m in matches]
        late_out = C.ut_route_coverage(results, late, F.UT_REGISTER, R, F.WINDOW)
        self.assertEqual(late_out["coverage"], "1/4")
        self.assertIn({"result": "CH-R1", "reason": "outside-window"}, late_out["unusable_matches"])

    def test_a_replay(self):
        again = self.assert_replay("b22-06", run_06, D06, between=lambda: run_06(add_punjab=True))
        self.assertEqual(again["coverage"], "2/4")


class TestB22_07(B22Case):
    """B22.07 The signed officer and department name the UT office; a Chandigarh address alone names nothing."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["CH-T1"], {"office": "ch:eng-cd1", "government": "gov:CH", "officer": "Executive Engineer",
                                        "department": "Engineering Department Chandigarh Administration",
                                        "status": "resolved",
                                        "address": "Construction Division No. 1, Sector 9, Chandigarh 160009"})
        self.assertEqual(out["CH-T2"]["office"], "ch:edu")
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(drop_department=True)
        self.assertEqual(out["CH-T1"], {"status": "rejected", "reason": "no-signing-department",
                                        "address": "Construction Division No. 1, Sector 9, Chandigarh 160009"})
        self.assertEqual(out["CH-T2"], original["CH-T2"])
        stranger = {"id": "CH-T9", "address": "Sector 9, Chandigarh 160009",
                    "signature": {"officer": "Executive Engineer", "department": "Public Works Department B&R Punjab"}}
        self.assertEqual(self.rejected(C.ut_contracting_office, stranger, F.UT_OFFICES, R).reason,
                         "pair-not-in-ut-register")

    def test_a_replay(self):
        again = self.assert_replay("b22-07", run_07, D07, between=lambda: run_07(drop_department=True))
        self.assertEqual(again["CH-T1"]["status"], "resolved")


class TestB22_08(B22Case):
    """B22.08 A corporation tender filed under UT works stays in the municipal comparison sample."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["municipal"]["MCC/ENG/2026-27/44"]["copies"], ["MC-1", "UT-C1"])
        self.assertEqual((out["municipal_count"], out["ut_works"], out["other"]), (2, ["UT-W1", "UT-W2"], []))
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(move=True)
        row = out["municipal"]["MCC/ENG/2026-27/44"]
        self.assertEqual((row["copies"], row["categories"]["UT-C1"]), (["MC-1", "UT-C1"], "UT works"))
        self.assertEqual(out["municipal_count"], 2)
        self.assertEqual(out["ut_works"], original["ut_works"])
        self.assertEqual(out["municipal"]["MCC/ENG/2026-27/51"], original["municipal"]["MCC/ENG/2026-27/51"])

    def test_a_replay(self):
        again = self.assert_replay("b22-08", run_08, D08, between=lambda: run_08(move=True))
        self.assertEqual(again["municipal_count"], 2)


class TestB22_09(B22Case):
    """B22.09 Engineering stays the purchaser and the hospital the cited beneficiary under a hospital-only headline."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual({k: v for k, v in out["CH-H1"].items() if k != "headline"},
                         {"purchaser": "ch:eng-cd1", "purchaser_government": "gov:CH", "beneficiary": "ch:gmsh",
                          "beneficiary_pages": [2]})
        self.assertEqual((out["CH-H2"]["purchaser"], out["CH-H2"]["beneficiary"]), ("ch:eng-cd1", None))
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(headline_only=True)
        self.assertEqual(out["CH-H1"]["headline"], "Government Multi Specialty Hospital Sector 16")
        self.assertEqual((out["CH-H1"]["purchaser"], out["CH-H1"]["beneficiary"], out["CH-H1"]["beneficiary_pages"]),
                         ("ch:eng-cd1", "ch:gmsh", [2]))
        self.assertEqual(out["CH-H2"], original["CH-H2"])
        no_page = F.hospital_invitations(headline_only=True)[0]
        no_page["pages"] = no_page["pages"][:1]
        self.assertEqual(self.rejected(C.hospital_project, no_page, R).reason, "beneficiary-without-page")
        hospital_signs = dict(F.hospital_invitations()[0], signature="Government Multi Specialty Hospital Sector 16")
        self.assertEqual(self.rejected(C.hospital_project, hospital_signs, R).reason, "facility-not-purchaser")

    def test_a_replay(self):
        again = self.assert_replay("b22-09", run_09, D09, between=lambda: run_09(headline_only=True))
        self.assertEqual(again["CH-H1"]["beneficiary"], "ch:gmsh")


class TestB22_10(B22Case):
    """B22.10 A Punjab extension carrying a Chandigarh serial leaves the Chandigarh tender untouched."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["tenders"]["PB-14"]["closing"], "2026-12-23T15:00")
        self.assertEqual(out["tenders"]["CH-27"], {"key": ["gov:CH", "ch:eng-cd1", "2026-27", "27"],
                                                   "closing": "2026-12-16T15:00", "applied": []})
        self.assertEqual(out["unmatched"], [])
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(copy_serial=True)
        self.assertEqual(out["tenders"]["CH-27"], original["tenders"]["CH-27"])
        self.assertEqual(out["tenders"]["CH-31"], original["tenders"]["CH-31"])
        self.assertEqual(out["unmatched"], [{"extension": "EXT-PB", "reason": "no-exact-issuer-match",
                                             "key": ["gov:PB", "pb:pwd-chd", "2026-27", "27"],
                                             "same_serial_other_issuer": ["CH-27"]}])
        self.assertEqual(out["tenders"]["PB-14"]["closing"], "2026-12-17T15:00")

    def test_a_replay(self):
        again = self.assert_replay("b22-10", run_10, D10, between=lambda: run_10(copy_serial=True))
        self.assertEqual(again["tenders"]["PB-14"]["applied"], ["EXT-PB"])


class TestGroupB22_2(B22Case):
    """B22-2 A Punjab office at a UT address stays outside UT coverage, signatures and extensions."""

    def test_group_check(self):
        out = self.assert_group("B22-2", run_g2, DG2)
        self.assertTrue(out["punjab_distinct"])
        self.assertEqual(out["coverage"]["coverage"], "2/4")
        self.assertEqual(out["signed"]["PB-T1"], {"status": "rejected", "reason": "pair-not-in-ut-register",
                                                  "address": "Sector 9, Chandigarh 160009"})
        self.assertEqual(out["signed"]["CH-T2"]["address"], out["signed"]["PB-T1"]["address"])
        self.assertEqual(out["extensions"]["tenders"]["CH-27"]["closing"], "2026-12-16T15:00")
