"""B13 group 1 (UP business allocations): A, B and A-prime runs on synthetic portfolio, filter, grant and logo records."""
from v3.b13 import allocations as A
from v3.b13 import fixtures as F
from v3.b13.common import digest
from v3.b13.tests.base import B13Case

D01 = "bd96ef276f47d4e212b4221d60ed30a5f3a72c49671a81b48325013b0ebcd70d"
D02 = "7fe9c1154bc0dd57b47fbd97756a5b194250714e1facd790a6f646867fee0c9e"
D03 = "88700427445fcff2d239d7b351222f38c4efb450aa5a4379d1c38e33fd3ed9a6"
D04 = "92f496aedb511eb39efedc5702538c1377c5856e655825e71ece18e21e0c58ef"
D05 = "0e6fb007ed4811b043a7c277e3513f1611e204597ca8b9697ae8ed2124e4fecd"
DG1 = "06d9739b14893cf6701cf34000dff8de3f97ee63e6dbc1ea8536c55cb7d08c35"
HOSPITALS = {"value": "1142", "label": "Hospitals"}


def run_01(unavailable=()):
    return A.portfolio_inventory(F.portfolios(unavailable), F.ORDERS, F.DEPARTMENTS, F.AS_OF)


def run_02(same_label=None):
    return A.capture_filters(F.options(same_label))


def run_03(copy_094=False, grants=None):
    return A.grant_crosswalk(grants or F.grants(copy_094), F.grant_mappings(), F.ORDERS, F.AS_OF)


def run_04(greater_noida_text=None):
    return A.trace_logos(F.logos(greater_noida_text), F.MASTHEADS, F.AUTHORITY_DIRECTORY)


def run_05(extra=(), roster_extra=()):
    return A.classify_filters(A.capture_filters(F.options(extra=extra)), F.roster() + list(roster_extra), F.GENERIC)


def run_g1(copy_094=False, same_label=None):
    captured = A.capture_filters(F.options(same_label))
    classes = A.classify_filters(captured, F.roster(), F.GENERIC)
    return A.allocation_links(run_01(), captured, classes, run_03(copy_094), run_04())


class TestB13_01(B13Case):
    """B13.01 All three ministry categories reconcile to effective orders; a failed cabinet link leaves the inventory open."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual((out["inventory"], out["gaps"], out["unassigned"]), ("closed", [], []))
        self.assertEqual({c: len(v["reconciled"]) for c, v in out["categories"].items()},
                         {"cabinet": 5, "independent-charge": 2, "state": 2})
        self.assertEqual((out["departments"]["IIDD"], out["departments"]["RD"]), (["P-C2", "P-S1"], ["P-I2"]))
        held = run_01(("P-C3",))
        self.assertEqual((held["inventory"], held["open_categories"], held["unassigned"]), ("open", ["cabinet"], ["URB"]))
        self.assertEqual(held["gaps"], [{"category": "cabinet", "order_date": "2026-03-25", "order": "SYN-ALLOC-2026-03",
                                         "portfolio": "P-C3", "reason": "link-unavailable:404"}])
        self.assertEqual(held["departments"]["PWD"], ["P-S2"])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(("P-I2",))
        self.assertEqual((out["inventory"], out["open_categories"], out["unassigned"]),
                         ("open", ["independent-charge"], ["RD"]))
        self.assertEqual(out["gaps"], [{"category": "independent-charge", "order_date": "2026-07-10",
                                        "order": "SYN-ALLOC-2026-07", "portfolio": "P-I2",
                                        "reason": "link-unavailable:404"}])
        self.assertEqual(out["categories"]["independent-charge"]["reconciled"], ["P-I1"])
        self.assertEqual(out["categories"]["cabinet"], original["categories"]["cabinet"])
        self.assertEqual(out["categories"]["state"], original["categories"]["state"])
        self.assertEqual({k: v for k, v in out["departments"].items()},
                         {k: v for k, v in original["departments"].items() if k != "RD"})

    def test_a_replay(self):
        again = self.assert_replay("b13-01", run_01, D01)
        self.assertEqual(again["inventory"], "closed")


class TestB13_02(B13Case):
    """B13.02 141 options and 137 labels are kept by ID; four duplicate label pairs are reported, never merged."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual((out["count"], out["labels"], out["blank"]), (141, 137, 1))
        self.assertEqual(out["duplicates"], [{"label": "उत्तर प्रदेश जल निगम", "ids": ["1041", "1139"]},
                                             {"label": "जिला चिकित्सालय", "ids": ["1101", "1141"]},
                                             {"label": "नगर निगम", "ids": ["1071", "1140"]},
                                             {"label": "लोक निर्माण विभाग", "ids": ["1011", "1138"]}])
        self.assertEqual((out["options"]["1071"], out["options"]["1140"]), ("नगर निगम", "नगर निगम "))
        self.assertEqual(self.rejected(A.capture_filters, F.options() + [{"value": "1011", "label": "x"}]).reason,
                         "duplicate-option-id")
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(("1002", "1003"))
        self.assertEqual((out["count"], out["labels"], len(out["duplicates"])), (141, 136, 5))
        self.assertEqual(out["options"]["1002"], out["options"]["1003"])
        self.assertIn({"label": "सिंथेटिक निगम 002", "ids": ["1002", "1003"]}, out["duplicates"])
        for pair in original["duplicates"]:
            self.assertIn(pair, out["duplicates"])
        self.assertEqual({k: v for k, v in out["options"].items() if k != "1003"},
                         {k: v for k, v in original["options"].items() if k != "1003"})

    def test_a_replay(self):
        again = self.assert_replay("b13-02", run_02, D02)
        self.assertEqual((again["count"], again["labels"]), (141, 137))


class TestB13_03(B13Case):
    """B13.03 Grants keep three-character codes; 096 copying 094's wording stays a separate pending code."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual(out["verified"], ["011", "047", "058", "062", "071", "094"])
        self.assertEqual((out["pending"], out["shared_descriptions"]), (["096"], []))
        self.assertEqual(out["grants"]["094"]["dept"], "IRR")
        self.assertEqual(out["grants"]["094"]["order"], "SYN-ALLOC-2026-03")
        self.assertEqual((out["grants"]["096"]["dept"], out["grants"]["096"]["claimed_dept"]), (None, "IRR"))
        for bad in (94, "94", "0940"):
            self.assertEqual(self.rejected(run_03, grants=[{"code": bad, "description": "x"}]).reason,
                             "grant-code-not-3-char")
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(copy_094=True)
        self.assertEqual(out["shared_descriptions"], [{"codes": ["094", "096"], "description": F.GRANT_TEXT["094"],
                                                       "resolution": "pending-documentary"}])
        self.assertEqual(sorted(out["grants"]), ["011", "047", "058", "062", "071", "094", "096"])
        self.assertEqual((out["grants"]["096"]["status"], out["grants"]["096"]["dept"]), ("pending-documentary", None))
        self.assertEqual(out["grants"]["094"], original["grants"]["094"])
        self.assertEqual((out["verified"], out["pending"]), (original["verified"], ["096"]))
        for code in ("011", "047", "058", "062", "071"):
            self.assertEqual(out["grants"][code], original["grants"][code])

    def test_a_replay(self):
        again = self.assert_replay("b13-03", run_03, D03)
        self.assertEqual(again["pending"], ["096"])


class TestB13_04(B13Case):
    """B13.04 Six logos trace by link to legal mastheads; Noida and Greater Noida stay distinct whatever the logo text."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual((out["traced"], out["collisions"], out["similar_text"]), (6, [], []))
        self.assertEqual(out["authorities"], ["GIDA", "GNIDA", "NOIDA", "UPEIDA", "UPSIDA", "YEIDA"])
        self.assertEqual((out["logos"]["L1"]["authority"], out["logos"]["L2"]["authority"]), ("NOIDA", "GNIDA"))
        self.assertEqual(out["logos"]["L2"]["citation"], {"edition": "SYN-IIDD-DIRECTORY", "date": "2026-11-02"})
        self.assertEqual({r["parent"] for r in out["logos"].values()}, {"IIDD"})
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04("NOIDA  Authority.")
        self.assertEqual(out["similar_text"], [["L1", "L2"]])
        self.assertEqual((out["logos"]["L1"]["authority"], out["logos"]["L2"]["authority"]), ("NOIDA", "GNIDA"))
        self.assertEqual(out["logos"]["L2"]["legal_name"], "SYN Greater Noida Industrial Development Authority")
        self.assertEqual((out["traced"], out["authorities"], out["collisions"]), (6, original["authorities"], []))
        for lid in ("L1", "L3", "L4", "L5", "L6"):
            self.assertEqual(out["logos"][lid], original["logos"][lid])

    def test_a_replay(self):
        again = self.assert_replay("b13-04", run_04, D04)
        self.assertEqual(again["traced"], 6)


class TestB13_05(B13Case):
    """B13.05 Every advertising filter gets a verified parent, a generic class or an unresolved status."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["counts"], {"verified": 114, "generic": 7, "unresolved": 20})
        self.assertEqual(len(out["rows"]), 141)
        self.assertEqual((out["rows"]["1011"]["status"], out["rows"]["1011"]["parent"]), ("verified", "PWD"))
        self.assertEqual((out["rows"]["1138"]["status"], out["rows"]["1138"]["parent"]), ("verified", "PWD"))
        self.assertEqual((out["rows"]["1071"]["status"], out["rows"]["1071"]["class"]),
                         ("generic", "municipal-corporation"))
        self.assertEqual((out["rows"]["1115"]["status"], out["rows"]["1115"]["reason"]),
                         ("unresolved", "no-roster-match"))
        self.assertEqual({r["status"] for r in out["rows"].values()}, {"verified", "generic", "unresolved"})
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(extra=[HOSPITALS])
        self.assertEqual(out["counts"], {"verified": 114, "generic": 8, "unresolved": 20})
        self.assertEqual(out["rows"]["1142"], {"label": "Hospitals", "status": "generic", "parent": None, "tier": None,
                                               "office_id": None, "class": "hospital"})
        self.assertEqual({k: v for k, v in out["rows"].items() if k != "1142"}, original["rows"])
        twin = {"office_id": "SYN-OFF-001-B", "name": "सिंथेटिक  निदेशालय ००१", "tier": "directorate",
                "parent": "SEC-EDU", "verified": True}  # folds to the 1001 label: two verified parents, none chosen
        ambiguous = run_05(roster_extra=[twin])
        self.assertEqual(ambiguous["rows"]["1001"], {"label": "सिंथेटिक निदेशालय 001", "status": "unresolved",
                                                     "parent": None, "tier": None, "office_id": None, "class": None,
                                                     "reason": "ambiguous-roster-name"})
        self.assertEqual(ambiguous["counts"], {"verified": 113, "generic": 7, "unresolved": 21})
        self.assertEqual({k: v for k, v in ambiguous["rows"].items() if k != "1001"},
                         {k: v for k, v in original["rows"].items() if k != "1001"})

    def test_a_replay(self):
        again = self.assert_replay("b13-05", run_05, D05)
        self.assertEqual(sum(again["counts"].values()), 141)


class TestGroupB13_1(B13Case):
    """B13-1 Repeated ad labels link by ID to their departments while grants 094 and 096 stay separate."""

    def test_group(self):
        out = run_g1()
        self.assertEqual(out["departments"]["PWD"]["ad_filters"][:2], ["1011", "1138"])
        self.assertIn({"label": "लोक निर्माण विभाग", "ids": ["1011", "1138"], "parents": ["PWD", "PWD"]},
                      out["repeated_labels"])
        self.assertIn({"label": "नगर निगम", "ids": ["1071", "1140"], "parents": ["generic", "generic"]},
                      out["repeated_labels"])
        self.assertEqual((out["departments"]["IRR"]["grants"], out["unlinked"]["grants"]), (["094"], ["096"]))
        self.assertEqual(out["departments"]["IIDD"]["authorities"],
                         ["NOIDA", "GNIDA", "YEIDA", "UPSIDA", "UPEIDA", "GIDA"])
        self.assertEqual(len(out["unlinked"]["ad_filters"]), 27)

        changed = run_g1(copy_094=True, same_label=("1002", "1003"))
        self.assertEqual((changed["departments"]["IRR"]["grants"], changed["unlinked"]["grants"]), (["094"], ["096"]))
        self.assertEqual(changed["shared_grants"][0]["codes"], ["094", "096"])
        self.assertIn({"label": "सिंथेटिक निगम 002", "ids": ["1002", "1003"], "parents": ["IIDD", "IIDD"]},
                      changed["repeated_labels"])
        self.assertEqual(changed["departments"]["PWD"], out["departments"]["PWD"])

        self.assert_replay("b13-g1", run_g1, DG1)
