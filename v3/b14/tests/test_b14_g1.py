"""B14 group 1 (MP sector map): A, B and A-prime runs on synthetic sector panels, orders, units and local registers."""
from v3.b14 import fixtures as F
from v3.b14 import sectors as S
from v3.b14.common import digest
from v3.b14.tests.base import B14Case

D01 = "ceae4d182c056d8051b68ff24d49e01a7a7f9e5d6542d4ff9d37b24960cd2504"
D02 = "66f6574b7d73667d9e290449dab60cde600660fbf7952b8f8217c593f06c4b7a"
D03 = "c674fa1200ee91988e4e0fab7a32150721b90b04d0389919b325adad64920230"
D04 = "a3ea68d8c2cfa03faa7669e53d0a711bd13cd811eb0c25c704d788b7a84fc1c6"
D05 = "7ce229af3bbe52c00881b2bdccb396bc1d1842e26fe6abe6e02d7fce83a7b4d0"
DG1 = "1579f51e688de8123705c0f5036c2770871809cb2285b901dfd705a9ce715b97"
MPPGCL = "SYN-CIN-MPPGCL-0001"


def run_01(same_label_link=False):
    return S.inventory_departments(F.panels(same_label_link))


def run_02(tribal_title=False, links=None, orders=None, buyers=None):
    return S.assign_remits(links or F.remit_links(tribal_title), orders or F.ALLOCATION_ORDERS,
                           buyers or F.SUBJECT_BUYERS, F.AS_OF)


def run_03(ayush_site=False, orders=None):
    depts, delegations, entities, central = F.health(ayush_site)
    return S.health_hierarchy(depts, delegations, entities, orders or central, F.AS_OF)


def run_04(sarni=False, extra=()):
    return S.energy_units(F.energy(sarni) + list(extra))


def run_05(drop_bda=False):
    return S.local_roster(F.LOCAL_REGISTERS, F.local_orders(drop_bda), F.AS_OF)


def run_g1(tab_label=None):
    return S.sector_buyers(*F.g1(tab_label=tab_label))


class TestB14_01(B14Case):
    """B14.01 Nine Hindi sector tabs yield 47 department links; tab anchors are never counted."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual((out["sectors"], out["count"], out["skipped"]), (9, 47, 18))
        self.assertEqual(out["tabs"]["S4"], "ऊर्जा")
        self.assertEqual(sorted(out["departments"]), sorted(F.DEPT_CODES))
        self.assertEqual(out["departments"]["energy"], {"label": "ऊर्जा विभाग", "tabs": ["S4"],
                                                        "href": "https://mp-portal.invalid/dept/energy",
                                                        "shares_tab_label": False})
        self.assertEqual(out["review"], [])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(same_label_link=True)
        self.assertEqual((out["sectors"], out["count"], out["skipped"]), (9, 48, 18))
        self.assertEqual(out["departments"]["urja-mission"]["tabs"], ["S4"])
        self.assertTrue(out["departments"]["urja-mission"]["shares_tab_label"])
        self.assertEqual(out["review"], ["urja-mission"])
        self.assertEqual({k: v for k, v in out["departments"].items() if k != "urja-mission"}, original["departments"])
        bad = F.panels()
        bad[0]["items"].append({"label": "गृह", "href": F.dept_url("home")})
        err = self.rejected(S.inventory_departments, bad)
        self.assertEqual((err.reason, err.detail["code"]), ("department-label-conflict", "home"))
        self.assertEqual(self.rejected(S.inventory_departments, F.panels()[:8]).detail, {"expected": 9, "found": 8})

    def test_a_replay(self):
        again = self.assert_replay("b14-01", run_01, D01)
        self.assertEqual(again["count"], 47)


class TestB14_02(B14Case):
    """B14.02 The operative clause resolves the SC label and wider SC/ST link before any tribal buyer is assigned."""

    def test_a_original(self):
        out = run_02()
        scw = out["remits"]["scw"]
        self.assertEqual((scw["remit"], scw["order"]), (["sc"], "SYN-AO-2024-04"))
        self.assertEqual(scw["claims"], {"label": ["sc"], "slug": ["sc", "st"], "title": ["sc"]})
        self.assertEqual(scw["unsupported"], {"slug": ["st"]})
        self.assertEqual(scw["history"], {"2019-07-01": {"order": "SYN-AO-2019-07", "remit": ["sc", "st"]},
                                          "2024-04-01": {"order": "SYN-AO-2024-04", "remit": ["sc"]}})
        self.assertEqual(out["buyers"]["BUY-ST-HOSTELS"]["department"], "tribal")
        self.assertEqual(out["buyers"]["BUY-ST-2020"], {"department": "scw", "order": "SYN-AO-2019-07",
                                                        "as_of": "2020-01-15"})
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(tribal_title=True)
        self.assertEqual(out["remits"]["scw"]["claims"]["title"], ["sc", "st"])
        self.assertEqual(out["remits"]["scw"]["unsupported"], {"slug": ["st"], "title": ["st"]})
        self.assertEqual(out["remits"]["scw"]["remit"], ["sc"])
        self.assertEqual(out["buyers"], original["buyers"])
        self.assertEqual(out["buyers"]["BUY-ST-HOSTELS"]["department"], "tribal")
        self.assertEqual(out["remits"]["tribal"], original["remits"]["tribal"])
        self.assertEqual(out["remits"]["obc"], original["remits"]["obc"])
        no_order = [{"id": o["id"], "effective": o["effective"],
                     "clauses": {k: v for k, v in o["clauses"].items() if k != "scw"}} for o in F.ALLOCATION_ORDERS]
        err = self.rejected(run_02, tribal_title=True, orders=no_order)
        self.assertEqual((err.reason, err.detail), ("unresolved-remit", {"department": "scw"}))
        both = F.ALLOCATION_ORDERS + [{"id": "SYN-AO-2026-09", "effective": "2026-09-01",
                                       "clauses": {"scw": ["sc", "st"]}}]
        err = self.rejected(run_02, orders=both)
        self.assertEqual((err.reason, err.detail), ("ambiguous-remit", {"buyer": "BUY-ST-HOSTELS",
                                                                         "departments": ["scw", "tribal"]}))

    def test_a_replay(self):
        again = self.assert_replay("b14-02", run_02, D02)
        self.assertEqual(again["buyers"]["BUY-ST-HOSTELS"]["department"], "tribal")


class TestB14_03(B14Case):
    """B14.03 Medical education, health and AYUSH keep separate agencies; hospitals stay recipients."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual({k: v["agencies"] for k, v in out["departments"].items()},
                         {"ayush": ["DIR-AYUSH"], "dme": ["MPPHSCL"], "phfw": ["MPPHSCL"]})
        self.assertEqual(out["departments"]["dme"]["hospitals"], ["H-MCH-01"])
        self.assertEqual(out["roles"]["H-AY-01"], "recipient-hospital")
        self.assertEqual(out["buyers"], ["DIR-AYUSH", "MPPHSCL"])
        self.assertEqual(out["orders"]["SYN-MPPHSCL-RC-0457"]["recipients"], {"H-DH-BPL": "phfw"})
        self.assertEqual(out["orders"]["SYN-MPPHSCL-RC-0457"]["outside_delegation"], [])
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(ayush_site=True)
        rc = out["orders"]["SYN-MPPHSCL-RC-0457"]
        self.assertEqual(rc["recipients"], {"H-AY-01": "ayush", "H-DH-BPL": "phfw"})
        self.assertEqual((rc["buyer"], rc["for"], rc["outside_delegation"]), ("MPPHSCL", "phfw", ["H-AY-01"]))
        self.assertEqual(out["departments"], original["departments"])
        self.assertEqual(out["roles"], original["roles"])
        self.assertEqual(out["buyers"], ["DIR-AYUSH", "MPPHSCL"])
        self.assertEqual(out["orders"]["SYN-MPPHSCL-PO-0512"], original["orders"]["SYN-MPPHSCL-PO-0512"])
        rogue = F.central_orders() + [{"id": "SYN-MPPHSCL-PO-0600", "issuer": "MPPHSCL", "for": "ayush",
                                       "scope": "drugs", "date": "2026-11-20", "delivery": ["H-AY-01"]}]
        err = self.rejected(run_03, orders=rogue)
        self.assertEqual((err.reason, err.detail["order"]), ("no-delegation", "SYN-MPPHSCL-PO-0600"))

    def test_a_replay(self):
        again = self.assert_replay("b14-03", run_03, D03)
        self.assertEqual(again["departments"]["ayush"]["agencies"], ["DIR-AYUSH"])


class TestB14_04(B14Case):
    """B14.04 Birsinghpur, Khandwa and Sarni resolve to distinct units under one corporate parent."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["parents"], 2)
        self.assertEqual(out["companies"][MPPGCL]["units"], ["SGTPS", "SSTPP"])
        self.assertEqual(len(out["companies"][MPPGCL]["names"]), 2)
        self.assertEqual(out["units"]["SGTPS"]["site"], "Birsinghpur, Umaria")
        self.assertEqual(out["unresolved"], ["HYD-UNK"])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(sarni=True)
        self.assertEqual(out["parents"], 2)
        self.assertEqual(out["companies"][MPPGCL]["units"], ["SGTPS", "SSTPP", "STPS"])
        self.assertEqual(out["units"]["STPS"], {"station": "Sarni thermal power station", "site": "Sarni, Betul",
                                                "company": MPPGCL, "record": "SYN-UR-05"})
        self.assertEqual({k: v for k, v in out["units"].items() if k != "STPS"}, original["units"])
        self.assertEqual(out["companies"]["SYN-CIN-MPPTCL-0002"], original["companies"]["SYN-CIN-MPPTCL-0002"])
        clash = dict(F.energy()[0], site="Sarni, Betul", record="SYN-UR-09")
        err = self.rejected(run_04, extra=[clash])
        self.assertEqual((err.reason, err.detail["unit"]), ("unit-conflict", "SGTPS"))

    def test_a_replay(self):
        again = self.assert_replay("b14-04", run_04, D04)
        self.assertEqual(again["parents"], 2)


class TestB14_05(B14Case):
    """B14.05 Local registers join dated parent orders by code and jurisdiction; misses stay in view."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(sorted(out), ["development-authority", "district-office", "municipal", "panchayat"])
        self.assertEqual(out["development-authority"]["entries"]["DA-BDA"]["order"], "SYN-UDH-2020-03")
        self.assertEqual(out["panchayat"]["missing"], [{"code": "JP-BRS", "reason": "jurisdiction-mismatch"}])
        self.assertEqual(out["district-office"]["missing"], [{"code": "COL-NEW", "reason": "order-not-yet-effective"}])
        self.assertEqual(out["development-authority"]["missing"], [])
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(drop_bda=True)
        bda = out["development-authority"]
        self.assertEqual(bda["entries"]["DA-BDA"], {"name": "Bhopal Development Authority", "jurisdiction": "Bhopal",
                                                    "parent": None, "order": None})
        self.assertEqual(bda["missing"], [{"code": "DA-BDA", "reason": "no-parent-order"}])
        self.assertEqual(bda["entries"]["DA-IDA"], original["development-authority"]["entries"]["DA-IDA"])
        for kind in ("municipal", "panchayat", "district-office"):
            self.assertEqual(out[kind], original[kind])

    def test_a_replay(self):
        again = self.assert_replay("b14-05", run_05, D05)
        self.assertEqual(len(again["development-authority"]["entries"]), 2)


class TestGroupB14_1(B14Case):
    """B14-1 A sector tab renamed to a department's own name adds no buyer to the MP roster."""

    def test_group_scenario(self):
        original = run_g1()
        self.assertEqual((original["count"], original["tabs"], original["review"]), (60, 9, []))
        self.assertEqual(sum(1 for k in original["roster"] if k.startswith("dept:")), 47)
        self.assertNotIn("agency:H-AY-01", original["roster"])
        self.assertEqual(original["remit_of"]["BUY-ST-HOSTELS"], "tribal")
        clash = run_g1(tab_label=("S4", "ऊर्जा विभाग"))
        self.assertEqual(clash["roster"], original["roster"])
        self.assertEqual((clash["count"], clash["tabs"], clash["review"]), (60, 9, ["energy"]))
        self.assertEqual(digest(original), DG1)
        self.assert_replay("b14-g1", run_g1, DG1)
