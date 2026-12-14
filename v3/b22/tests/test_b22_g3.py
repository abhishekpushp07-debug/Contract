"""B22 group 3 (Jammu and Kashmir): A, B and A-prime runs on synthetic routes, listings, civic notices and BOQs."""
from v3.b22 import fixtures as F
from v3.b22 import jk as J
from v3.b22.tests.base import B22Case
from v3.b22.common import digest

R = F.registry()
D11 = "69135b2632674be5e6bfb4de7e3796964862c168bf938ef3ad0b6e208260efbd"
D12 = "c2757c69193369ad55fe334200aa967a49f2082625454d9cd09186e88d659bf5"
D13 = "c8116c9c18ccb440a75cc57f7b8c476c0e6a3b45bb1f0e86463ad4786cb97844"
D14 = "cf38109fbe3550ee5a871883eaba5582b3d1ff8a4c585b75ebb48232a690ae4f"
D15 = "d108812cdb96dbe909f022e907c7bf8f71dfa66a763b9fa6664b5df9a42701e4"
DG3 = "9d102261054c938944f20096d68c312d17231e5d85d1ebe2fad618affe24d11a"


def run_11(archived=False):
    return J.current_hosts(F.jk_routes(archived), F.WINDOW)


def run_12(move_division=False):
    return J.work_districts(F.jk_listings(move_division), F.JK_DISTRICTS)


def run_13(one_heading=False):
    return J.group_civic(F.jk_civic(one_heading), F.registry())


def run_14(shared=False):
    return J.procurement_history(F.jk_projects(shared), F.registry())


def run_15(repeat=False):
    return J.apply_scope_correction(F.jk_boq(repeat), F.JK_CORRECTION)


def run_g3():
    return J.group_check(F.group3_parts(), F.registry(), F.JK_DISTRICTS)


class TestB22_11(B22Case):
    """B22.11 A dated current notice and its matching detail page confirm the host; an archived page does not."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["JK-N1"], {"department": "jk:pwd", "confirmed": True, "host": "jk-tenders.invalid",
                                        "detail_url": "https://jk-tenders.invalid/detail/41", "reasons": [],
                                        "labels_recorded": ["J&K State tenders (legacy footer)"]})
        self.assertTrue(out["JK-N2"]["confirmed"])
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(archived=True)
        self.assertEqual((out["JK-N1"]["confirmed"], out["JK-N1"]["host"]), (False, None))
        self.assertEqual(out["JK-N1"]["reasons"], ["reference-mismatch", "detail-not-dated-in-window"])
        self.assertEqual(out["JK-N2"], original["JK-N2"])
        (notice, page), _ = F.jk_routes()
        relabelled = dict(page, labels=["State of Jammu and Kashmir"])
        self.assertTrue(J.current_host(notice, relabelled, F.WINDOW)["confirmed"])
        self.assertEqual(J.current_host(notice, dict(page, url="https://jk-tenders.invalid/detail/42"),
                                        F.WINDOW)["reasons"], ["not-the-linked-page"])

    def test_a_replay(self):
        again = self.assert_replay("b22-11", run_11, D11, between=lambda: run_11(archived=True))
        self.assertEqual(again["JK-N1"]["host"], "jk-tenders.invalid")


class TestB22_12(B22Case):
    """B22.12 The work district follows the site schedule when the division sits in a neighbouring district."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual(out["JK-L1"], {"work_districts": ["Samba"], "buyer_contact": {
            "office": "jk:pwd-samba", "address": "Office of the Executive Engineer, R&B Division, Samba",
            "district": "Samba"}, "division_outside_work_district": False})
        self.assertEqual(out["JK-L2"]["work_districts"], ["Jammu"])
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(move_division=True)
        self.assertEqual(out["JK-L1"]["work_districts"], ["Samba"])
        self.assertEqual((out["JK-L1"]["buyer_contact"]["office"], out["JK-L1"]["buyer_contact"]["district"]),
                         ("jk:pwd-kathua", "Kathua"))
        self.assertTrue(out["JK-L1"]["division_outside_work_district"])
        self.assertEqual(out["JK-L2"], original["JK-L2"])
        blank = F.jk_listings(move_division=True)[0]
        blank["schedule"][0]["district"] = None
        self.assertEqual(self.rejected(J.work_district, blank, F.JK_DISTRICTS).reason, "no-site-district")
        blank["schedule"][0]["district"] = "Mohali"
        self.assertEqual(self.rejected(J.work_district, blank, F.JK_DISTRICTS).reason, "unknown-district")

    def test_a_replay(self):
        again = self.assert_replay("b22-12", run_12, D12, between=lambda: run_12(move_division=True))
        self.assertEqual(again["JK-L1"]["buyer_contact"]["district"], "Samba")


class TestB22_13(B22Case):
    """B22.13 Two civic notices under one district heading stay distinct when different local bodies sign them."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual(out["count"], 2)
        self.assertEqual(out["records"]["gov:MC-ANT|e-NIT 07 of 2026-27"]["postings"], ["JK-C1", "JK-C3"])
        self.assertEqual(out["records"]["gov:MC-BJB|e-NIT 07 of 2026-27"]["headings"], ["Municipal Committee Bijbehara"])
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(one_heading=True)
        self.assertEqual((out["count"], out["conflicts"]), (2, []))
        self.assertEqual(out["records"]["gov:MC-BJB|e-NIT 07 of 2026-27"]["headings"], ["District Anantnag"])
        self.assertEqual(out["records"]["gov:MC-BJB|e-NIT 07 of 2026-27"]["postings"], ["JK-C2"])
        anant = "gov:MC-ANT|e-NIT 07 of 2026-27"
        self.assertEqual(out["records"][anant], original["records"][anant])
        forged = F.jk_civic()
        forged[2]["signed_sha"] = "other (synthetic)"
        self.assertEqual(J.group_civic(forged, R)["conflicts"], [{"key": "gov:MC-ANT|e-NIT 07 of 2026-27",
                                                                  "notices": ["JK-C1", "JK-C3"],
                                                                  "reason": "same-number-different-signed-original"}])

    def test_a_replay(self):
        again = self.assert_replay("b22-13", run_13, D13, between=lambda: run_13(one_heading=True))
        self.assertEqual(again["count"], 2)


class TestB22_14(B22Case):
    """B22.14 A power division keeps its own history when a water project shares its site."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(out["history"], {"jk:pdd|PDD-ED-02": ["PDD/ED-II/2026-27/03", "PDD/ED-II/2026-27/09"],
                                          "jk:jsd|JSD-WD-04": ["JSD/WD-04/2026-27/15"]})
        self.assertEqual(out["shared_sites"], [])
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(shared=True)
        self.assertEqual(out["history"], original["history"])
        self.assertEqual(out["shared_sites"], [{"site": "32.7301,74.8605", "projects": ["JSD-P1", "PDD-P1"],
                                                "divisions": ["jk:jsd|JSD-WD-04", "jk:pdd|PDD-ED-02"]}])

    def test_a_replay(self):
        again = self.assert_replay("b22-14", run_14, D14, between=lambda: run_14(shared=True))
        self.assertEqual(again["shared_sites"], [])


class TestB22_15(B22Case):
    """B22.15 A Schedule A correction changes only Schedule A item 3.2 when Schedule B repeats the item number."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out["correction"], {"schedule": "A", "item": "3.2", "field": "qty", "value": "150 cum"})
        self.assertEqual(out["changed"], {"A/3.2/qty": {"before": "120", "after": "150"}})
        self.assertEqual(out["boq"]["B"], F.jk_boq()["B"])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        out = run_15(repeat=True)
        self.assertEqual(out["changed"], {"A/3.2/qty": {"before": "120", "after": "150"}})
        self.assertEqual(out["boq"]["B"], F.jk_boq(repeat=True)["B"])
        self.assertEqual(out["boq"]["B"][2]["qty"], "60")
        self.assertEqual(out["boq"]["A"][0], F.jk_boq()["A"][0])
        self.assertEqual(self.rejected(J.apply_scope_correction, F.jk_boq(repeat=True),
                                       "Corrigendum No. 2: item 3.2, quantity revised to 150 cum.").reason,
                         "schedule-not-named")
        self.assertEqual(self.rejected(J.apply_scope_correction, F.jk_boq(),
                                       "In Schedule A, item 3.2, quantity revised to 150 sqm.").reason, "unit-mismatch")

    def test_a_replay(self):
        again = self.assert_replay("b22-15", run_15, D15, between=lambda: run_15(repeat=True))
        self.assertEqual(len(again["boq"]["B"]), 2)


class TestGroupB22_3(B22Case):
    """B22-3 The issuing division never assigns the work district, even when the schedule omits it."""

    def test_group_check(self):
        out = self.assert_group("B22-3", run_g3, DG3)
        self.assertTrue(out["division_never_assigns"])
        self.assertEqual(out["placed"]["JK-L3"]["work_districts"], ["Reasi"])
        self.assertEqual(out["placed"]["JK-L3"]["buyer_contact"]["district"], "Jammu")
        self.assertEqual(out["unresolved"], [{"listing": "JK-L4", "reason": "no-site-district"}])
        self.assertEqual(out["history"]["history"]["jk:pdd|PDD-ED-02"], ["PDD/ED-II/2026-27/03", "PDD/ED-II/2026-27/09"])
