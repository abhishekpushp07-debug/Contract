"""B05 group 1 (central directory): A, B and A-prime runs on synthetic directories, annexes, chains and orders."""
from v3.b05 import directory as D
from v3.b05 import fixtures as F
from v3.b05.common import digest
from v3.b05.tests.base import B05Case

D01 = "3048704fc4e07b3b7f90d032ebd1549ac1eff6d05c6bdb38163a5df64d05a944"
D02 = "9d321d1550afa908e947d6dc6e85b2aa7248829033c9ecabaded4abeb57453ed"
D03 = "66c4c152dd3da0870469e5871fe723ee827912b1bab77608af050ecea918ce54"
D04 = "85ce8105b534287c6b9bdb5cea02ec6a361e60c1b64cbf5b1ece5b5c5d76399d"
D05 = "2809e2e616d1969d7d34866ad85976dbb5b320ab0f0d2012fcd4a83a19584243"
DG1 = "6bd0e398f5036f799c6d551e0b8f70816afd884c5adf5ac2a9455a79adbd71d6"
A = "SYN-DIR-A#%d@2026-10-01"


def run_01(portal_on=()):
    return D.enumerate_ministries(F.directories(portal_on), F.PLATFORMS)


def run_02(drop=()):
    return D.identify_offices(F.annex(), F.search_filter(drop))


def run_03(moved=False):
    return D.map_bodies(F.bodies(), F.oversight(moved), F.BODY_NOTICES)


def run_04(transfer=False, extra=()):
    return D.resolve_notices(F.office_links(transfer), F.CHAIN_NOTICES + list(extra), F.LEVELS)


def run_05(extra=()):
    labels, orders = F.buyer_registry()
    return D.resolve_issuers(labels, orders, F.MERGER_NOTICES + list(extra))


def run_g1(links=None):
    directory = D.enumerate_ministries(F.directories((1, 2, 3)), F.PLATFORMS)
    return D.assign_ministries(F.HOSTED_NOTICES, directory, links or F.office_links(), F.LEVELS, F.bodies(),
                               F.oversight(), F.PLATFORMS)


class TestB05_01(B05Case):
    """B05.01 A hosting platform across ministry listings adds no ministry to the directory."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual(sorted(out["ministries"]), ["MIN-EDU", "MIN-HFW", "MIN-HUA", "MIN-RLY", "MIN-RTH"])
        self.assertEqual(out["count"], 5)
        self.assertEqual(out["ministries"]["MIN-HUA"]["citations"],
                         [A % 1, "SYN-DIR-B#1@2026-11-01", "SYN-DIR-B#2@2026-11-01"])
        self.assertEqual(out["platforms"], {"CPPP": [A % 6], "GeM": [A % 5]})
        self.assertEqual(out["ministries"]["MIN-HFW"]["hosted_on"], ["GeM"])
        self.assertEqual(out["unverified"], [{"entry": "SYN-DIR-B#3@2026-11-01", "name": "Department of Sports",
                                              "reason": "no-verified-ministry-id"}])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(portal_on=(1, 2, 3))
        self.assertEqual(out["count"], 5)
        self.assertEqual(sorted(out["ministries"]), sorted(original["ministries"]))
        self.assertEqual(out["platforms"]["CPPP"], [A % 1, A % 2, A % 3, A % 6])
        for mid in ("MIN-HUA", "MIN-RTH", "MIN-RLY"):
            self.assertEqual(out["ministries"][mid]["hosted_on"], ["CPPP"])
            self.assertEqual(out["ministries"][mid]["own_hosts"], original["ministries"][mid]["own_hosts"])
        self.assertEqual(out["unverified"], original["unverified"])
        self.assertEqual(out["ministries"]["MIN-EDU"], original["ministries"]["MIN-EDU"])
        dirs = F.directories()
        dirs[0]["entries"][5]["ministry_id"] = "CPPP"
        err = self.rejected(D.enumerate_ministries, dirs, F.PLATFORMS)
        self.assertEqual((err.reason, err.detail), ("platform-as-ministry", {"entry": A % 6, "id": "CPPP"}))

    def test_a_replay(self):
        again = self.assert_replay("b05-01", run_01, D01)
        self.assertEqual(again["count"], 5)


class TestB05_02(B05Case):
    """B05.02 A subordinate office with its own board stays identified when the ministry filter omits it."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(sorted(out["offices"]), ["OFF-CPWD", "OFF-CPWD-NR", "OFF-CPWD-SR", "OFF-DOE"])
        self.assertTrue(all(o["in_filter"] for o in out["offices"].values()))
        self.assertEqual(out["missing_from_filter"], [])
        self.assertEqual(out["filter_only"], ["Land & Development Office"])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(drop=("CPWD Southern Region",))
        sr = out["offices"]["OFF-CPWD-SR"]
        self.assertEqual((sr["in_filter"], sr["parent"], sr["board"]), (False, "OFF-CPWD", "https://cpwd.gov.invalid/sr"))
        self.assertTrue(sr["parent_citation"].startswith("synthetic MIN-HUA attached-office annex"))
        self.assertEqual(out["missing_from_filter"], ["OFF-CPWD-SR"])
        self.assertEqual(out["offices"]["OFF-CPWD-NR"], original["offices"]["OFF-CPWD-NR"])
        self.assertEqual(out["filter_only"], original["filter_only"])
        annex = F.annex()
        annex["offices"][2]["parent_citation"] = ""
        err = self.rejected(D.identify_offices, annex, F.search_filter())
        self.assertEqual((err.reason, err.detail), ("uncited-parent", {"office": "OFF-CPWD-SR"}))

    def test_a_replay(self):
        self.assert_replay("b05-02", run_02, D02)


class TestB05_03(B05Case):
    """B05.03 A statutory authority keeps its own buyer identity when its supervising ministry changes."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual(out["notices"], {
            "CDA/EE/12/2026-27": {"buyer": "SB-CDA", "ministry": "MIN-HUA"},
            "CDA/EE/31/2026-27": {"buyer": "SB-CDA", "ministry": "MIN-HUA"},
            "NBC/T/04/2026": {"buyer": "SB-NBC", "ministry": "MIN-HUA"}})
        self.assertEqual(out["bodies"]["SB-CDA"]["basis"], {"type": "act", "cite": "synthetic Development Act, s.3"})
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(moved=True)
        self.assertEqual(out["notices"]["CDA/EE/31/2026-27"], {"buyer": "SB-CDA", "ministry": "MIN-RTH"})
        self.assertEqual(out["notices"]["CDA/EE/12/2026-27"], {"buyer": "SB-CDA", "ministry": "MIN-HUA"})
        self.assertEqual([p["ministry"] for p in out["bodies"]["SB-CDA"]["oversight"]], ["MIN-HUA", "MIN-RTH"])
        self.assertEqual(out["notices"]["NBC/T/04/2026"], original["notices"]["NBC/T/04/2026"])
        self.assertEqual(out["bodies"]["SB-NBC"], original["bodies"]["SB-NBC"])
        bodies = F.bodies()
        bodies[1]["basis"] = {}
        err = self.rejected(D.map_bodies, bodies, F.oversight(), F.BODY_NOTICES)
        self.assertEqual((err.reason, err.detail), ("no-constituting-basis", {"body": "SB-NBC"}))

    def test_a_replay(self):
        self.assert_replay("b05-03", run_03, D03)


class TestB05_04(B05Case):
    """B05.04 A local office resolves to its parent through the chain in force on the NIT date."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["41/EE/DIV-EAST/2026-27"]["chain"], ["DIV-EAST", "CIR-3", "ZONE-N", "OFF-CPWD", "MIN-HUA"])
        self.assertEqual(out["18/EE/DIV-WEST/2026-27"]["chain"][1], "CIR-7")
        self.assertEqual(out["02/EE/DIV-ANNEX/2026-27"]["missing_levels"], ["circle"])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(transfer=True, extra=[F.LATER_NOTICE])
        self.assertEqual(out["41/EE/DIV-EAST/2026-27"], original["41/EE/DIV-EAST/2026-27"])
        self.assertEqual(out["57/EE/DIV-EAST/2026-27"]["chain"], ["DIV-EAST", "CIR-9", "ZONE-S", "OFF-CPWD", "MIN-HUA"])
        self.assertEqual(out["18/EE/DIV-WEST/2026-27"], original["18/EE/DIV-WEST/2026-27"])
        err = self.rejected(D.resolve_notices, F.office_links(overlap=True),
                            [{"ref": "52/EE/DIV-EAST/2026-27", "office": "DIV-EAST", "date": "2026-08-20"}], F.LEVELS)
        self.assertEqual((err.reason, err.detail["parents"]), ("overlapping-parent", ["CIR-3", "CIR-9"]))
        cyclic = F.office_links() + [{"child": "MIN-HUA", "parent": "DIV-EAST", "level": "ministry",
                                      "from": "2000-01-01", "to": None}]
        self.assertEqual(self.rejected(D.resolve_chain, cyclic, "DIV-EAST", "2026-07-14", F.LEVELS).reason, "cycle")
        cut = [l for l in F.office_links() if l["child"] != "OFF-CPWD"]
        top = D.resolve_chain(cut, "DIV-EAST", "2026-07-14", F.LEVELS)
        self.assertEqual((top["chain"][-1], top["ministry"], top["missing_levels"]), ("OFF-CPWD", None, ["ministry"]))

    def test_a_replay(self):
        self.assert_replay("b05-04", run_04, D04)


class TestB05_05(B05Case):
    """B05.05 A pre-merger reference keeps its original issuer after the successor starts buying."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual({k: v["issuer"] for k, v in out.items()}, {
            "UDA/T/14/2023-24": "BUY-UDA", "UIA/T/03/2026-27": "BUY-UDA", "HB/EE/09/2026-27": "BUY-HB",
            "HDC/EE/02/2026-27": "BUY-HDC"})
        self.assertTrue(all(v["flag"] is None for v in out.values()))
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(extra=[F.OLD_LABEL_NOTICE])
        self.assertEqual(out["HB/EE/15/2026-27"], {"issuer": "BUY-HDC", "flag": "old-label-after-merger"})
        self.assertEqual(out["HB/EE/09/2026-27"], {"issuer": "BUY-HB", "flag": None})
        self.assertEqual({k: out[k] for k in original}, original)
        labels, orders = F.buyer_registry()
        early = {"ref": "HDC/EE/01/2026-27", "label": "Housing Development Corporation", "date": "2026-05-20"}
        err = self.rejected(D.resolve_issuers, labels, orders, [early])
        self.assertEqual((err.reason, err.detail["order"]), ("successor-before-merger", "SYN-GO-2026-05"))

    def test_a_replay(self):
        self.assert_replay("b05-05", run_05, D05)


class TestGroupB05_1(B05Case):
    """B05-1 A CPPP-hosted notice gets its issuer's ministry or none; the portal never fills that slot."""

    def test_group(self):
        out = run_g1()
        self.assertEqual(out["41/EE/DIV-EAST/2026-27"], {"ministry": "MIN-HUA", "hosted_on": "CPPP", "status": "assigned"})
        self.assertEqual(out["CDA/EE/12/2026-27"], {"ministry": "MIN-HUA", "hosted_on": "CPPP", "status": "assigned"})
        self.assertEqual(out["PORTAL/NOTICE/7"], {"ministry": None, "hosted_on": "CPPP", "status": "unresolved-issuer"})
        self.assertNotIn("CPPP", {v["ministry"] for v in out.values()})
        directory = D.enumerate_ministries(F.directories((1, 2, 3)), F.PLATFORMS)
        under_div = F.office_links() + [{"child": "DIV-X", "parent": "CPPP", "level": "division", "from": "2000-01-01",
                                         "to": None}]
        notices = F.HOSTED_NOTICES + [{"ref": "9/EE/DIV-X/2026-27", "office": "DIV-X", "date": "2026-07-14",
                                       "url": F.CPPP + "/app/tender/9"}]
        out = D.assign_ministries(notices, directory, under_div, F.LEVELS, F.bodies(), F.oversight(), F.PLATFORMS)
        self.assertEqual(out["9/EE/DIV-X/2026-27"], {"ministry": None, "hosted_on": "CPPP", "status": "unresolved-issuer"})
        as_ministry = F.office_links() + [{"child": "OFF-X", "parent": "CPPP", "level": "department",
                                           "from": "2000-01-01", "to": None}]
        notices = F.HOSTED_NOTICES + [{"ref": "9/EE/OFF-X/2026-27", "office": "OFF-X", "date": "2026-07-14",
                                       "url": F.CPPP + "/app/tender/9"}]
        err = self.rejected(D.assign_ministries, notices, directory, as_ministry, F.LEVELS, F.bodies(), F.oversight(),
                            F.PLATFORMS)
        self.assertEqual((err.reason, err.detail), ("ministry-not-in-directory",
                                                    {"ref": "9/EE/OFF-X/2026-27", "ministry": "CPPP"}))
        self.assert_replay("b05-g1", run_g1, DG1)
