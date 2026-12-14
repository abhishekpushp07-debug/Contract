"""B15 group 5 (Delhi omissions): A, B and A-prime runs on synthetic health, education, infrastructure and coverage data."""
from copy import deepcopy

from v3.b15 import directory as D
from v3.b15 import fixtures as F
from v3.b15 import omissions as O
from v3.b15.common import digest
from v3.b15.tests.base import B15Case

D21 = "d61fac3dbaa5ada8b4031f12f3abfba4611b56e1090eedbefca266e87b0c9dea"
D22 = "562b1de9ea8105446b0c2341e642e9ae03b34508a39f94bdd23ca56ed6abfdd0"
D23 = "83b3d1ce64ee847014d87009657791a537e38ae4f531624fa08f640e9d05e41c"
D24 = "3003fb469856df13a135c0ec736eab7cd045b6a185d2f18d357e176619b6fcce"
D25 = "3f02416071f255accb4e553cf57b3f05354fa2a46f3c2e6df6c17ad690395980"
DG5 = "8b2ee25fdad78ce616ae881113fb173197fe51580e45bef004df72ab1c49c6d3"
JURIS = D.jurisdiction(deepcopy(F.BUYERS))


def run_21(drop_dsci=False, links=None):
    return O.health_sample(F.HEALTH_UNITS, F.health_evidence(drop_dsci), F.BOARD_LINKS if links is None else links,
                           F.directory_rows())


def run_22(drop_iti=False, observations=None):
    return O.education_sample(F.EDU_STRATA, observations or F.edu_observations(drop_iti))


def run_23(dtc_uses_transport=False):
    return O.infra_checks(F.INFRA_REQUIRED, F.infra_checks(dtc_uses_transport), F.INFRA_PREFIX)


def run_24(extra=None, as_of=F.AS_OF):
    return O.district_coverage(F.directory_rows(), F.DISTRICT_OFFICES, F.revenue_editions(extra), as_of)


def run_25(dated=True, checks=None, extra=()):
    return O.coverage_report(F.roster(dated, extra), checks or F.route_checks(), JURIS)


def run_g5(omit_hospital=True):
    checks = F.route_checks(drop=("GTBH",) if omit_hospital else (), replace={"HFW": {"rows": 9}})
    report = run_25(checks=checks)
    evidence = F.health_evidence()
    if omit_hospital:
        evidence["GTBH"] = []
    health = O.health_sample(F.HEALTH_UNITS, evidence, F.BOARD_LINKS, F.directory_rows())
    return {"rollup": O.parent_rollup(report), "exhaustive": report["exhaustive"], "blockers": report["blockers"],
            "health_gaps": {u: health["sample"][u].get("reason") for u in health["gaps"]}}


class TestB15_21(B15Case):
    """B15.21 GTB Hospital and both DSCI labels need their own dated tender evidence or get an explicit gap."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["sample"], {
            "GTBH": {"state": "verified", "route": "own-tender", "ref": "SYN-GTBH/PUR/2026/41", "date": "2026-11-12"},
            "DSCI-E": {"state": "verified", "route": "own-tender", "ref": "SYN-DSCI/E/2026/07", "date": "2026-10-30"},
            "DSCI-W": {"state": "verified", "route": "own-tender", "ref": "SYN-DSCI/W/2026/03", "date": "2026-09-18"}})
        self.assertEqual((out["gaps"], out["shared_domains"]), ([], {"dsci.syn-delhi.invalid": ["DSCI-E", "DSCI-W"]}))
        bare = run_21(drop_dsci=True, links={})
        self.assertEqual(bare["sample"]["DSCI-W"]["reason"], "no-own-tender-evidence")
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(drop_dsci=True)
        for unit in ("DSCI-E", "DSCI-W"):
            self.assertEqual(out["sample"][unit], {"state": "gap", "route": None, "reason": "parent-link-only",
                                                   "parent_link": "https://health.syn-delhi.invalid/tenders/dsci"})
        self.assertEqual(out["gaps"], ["DSCI-E", "DSCI-W"])
        self.assertEqual(out["sample"]["GTBH"], original["sample"]["GTBH"])
        self.assertEqual(out["shared_domains"], original["shared_domains"])

    def test_a_replay(self):
        again = self.assert_replay("b15-21", run_21, D21)
        self.assertEqual(again["gaps"], [])


class TestB15_22(B15Case):
    """B15.22 DIET Keshav Puram, ITI Pusa and the Directorate of Higher Education get their own rows beside schools."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual([(c["stratum"], c["unit"], c["state"]) for c in out["checks"]], [
            ("school", "SYN Sarvodaya Vidyalaya 1", "verified"), ("school", "SYN Sarvodaya Vidyalaya 2", "verified"),
            ("diet", "DIET Keshav Puram", "verified"), ("iti", "ITI Pusa", "verified"),
            ("higher-education", "Directorate of Higher Education", "verified")])
        self.assertTrue(out["complete"])
        borrowed = [dict(o, publisher="Directorate of Education") if o["unit"] == "SYN Sarvodaya Vidyalaya 2" else o
                    for o in F.edu_observations()]
        self.assertEqual(run_22(observations=borrowed)["strata"]["school"], "gap")
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(drop_iti=True)
        self.assertEqual(out["checks"][3], {"stratum": "iti", "unit": "ITI Pusa", "state": "gap", "ref": None,
                                            "date": None})
        self.assertEqual((out["strata"]["iti"], out["complete"]), ("gap", False))
        self.assertEqual(out["checks"][:3] + out["checks"][4:], original["checks"][:3] + original["checks"][4:])
        self.assertEqual({k: v for k, v in out["strata"].items() if k != "iti"},
                         {k: v for k, v in original["strata"].items() if k != "iti"})

    def test_a_replay(self):
        again = self.assert_replay("b15-22", run_22, D22)
        self.assertTrue(again["complete"])


class TestB15_23(B15Case):
    """B15.23 PWD, Irrigation and Flood Control, DJB, Transport and DTC each need their own office-specific notice."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual((out["verified"], out["gaps"]), (["DJB", "DTC", "IFC", "PWD", "TRANSPORT"], []))
        self.assertEqual(out["buyers"]["DTC"], {"state": "verified", "notice": "SYN-DTC/CME/2026/61", "date": "2026-11-24"})
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(dtc_uses_transport=True)
        self.assertEqual(out["buyers"]["DTC"], {"state": "gap", "notice": "SYN-TPT/ADMN/2026/09", "reasons": [
            "issuer-mismatch", "reference-not-office-specific", "evidence-belongs-to:TRANSPORT"]})
        self.assertEqual((out["gaps"], out["verified"]), (["DTC"], ["DJB", "IFC", "PWD", "TRANSPORT"]))
        self.assertEqual({k: v for k, v in out["buyers"].items() if k != "DTC"},
                         {k: v for k, v in original["buyers"].items() if k != "DTC"})

    def test_a_replay(self):
        again = self.assert_replay("b15-23", run_23, D23)
        self.assertEqual(again["gaps"], [])


class TestB15_24(B15Case):
    """B15.24 Central and West match the current Revenue list first; every absent district is listed as unresolved."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual((out["edition"], out["districts"]), ("2026-04-01", 11))
        self.assertEqual(out["priority"], {"Central": {"code": "SYN-D01", "office": "DM-CENTRAL", "state": "matched"},
                                           "West": {"code": "SYN-D11", "office": "DM-WEST", "state": "matched"}})
        self.assertEqual([d["code"] for d in out["absent"]],
                         ["SYN-D02", "SYN-D03", "SYN-D04", "SYN-D05", "SYN-D06", "SYN-D07", "SYN-D09", "SYN-D10"])
        self.assertEqual(({d["coverage"] for d in out["absent"]}, out["unmatched_offices"]), ({"unresolved"}, []))
        older = run_24(as_of="2011-06-01")
        self.assertEqual((older["edition"], older["districts"]), ("2010-01-01", 9))
        self.assertEqual(self.rejected(run_24, as_of="2009-01-01").reason, "no-current-revenue-edition")
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(F.EXTRA_DISTRICT)
        self.assertEqual(out["absent"], original["absent"] + [{"code": "SYN-D12", "name": "Outer North (SYN)",
                                                               "coverage": "unresolved"}])
        self.assertEqual((out["priority"], out["matched"], out["districts"]),
                         (original["priority"], original["matched"], 12))

    def test_a_replay(self):
        again = self.assert_replay("b15-24", run_24, D24)
        self.assertEqual(len(again["absent"]), 8)


class TestB15_25(B15Case):
    """B15.25 Live, verified-empty, inaccessible and unmapped stay distinct; no dated roster blocks an exhaustive claim."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["counts"], {"live": 7, "verified-empty": 1, "inaccessible": 0, "unmapped": 0})
        self.assertEqual((out["exhaustive"], out["blockers"], out["roster_date"]), (True, [], "2026-11-30"))
        self.assertEqual(sorted(out["groups"]), ["gnctd", "municipal", "union"])
        self.assertEqual(sorted(out["groups"]["gnctd"]), ["DJB", "DOE", "GTBH", "HFW", "PWD"])
        self.assertEqual(out["groups"]["gnctd"]["HFW"][0]["state"], "verified-empty")
        mixed = run_25(checks=F.route_checks(replace={"HFW": {"empty_notice": None}}, extra=[
            {"buyer": "DOE", "route": "doe-board", "checked": "2026-12-08", "status": 503, "rows": 0}]),
            extra=[{"id": "DTC", "parent": None}])
        self.assertEqual(mixed["counts"], {"live": 7, "verified-empty": 0, "inaccessible": 2, "unmapped": 1})
        self.assertEqual([(r["route"], r["state"], r["reason"]) for r in mixed["groups"]["gnctd"]["DOE"]],
                         [("delhi-eproc", "live", None), ("doe-board", "inaccessible", "http-503")])
        self.assertEqual(mixed["groups"]["gnctd"]["HFW"][0]["reason"], "unconfirmed-empty")
        self.assertEqual(mixed["groups"]["unresolved"]["DTC"][0]["state"], "unmapped")
        self.assertEqual(mixed["blockers"], ["inaccessible-sources", "unmapped-buyers"])
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(dated=False)
        self.assertEqual((out["exhaustive"], out["blockers"], out["roster_date"]),
                         (False, ["no-dated-portal-roster"], None))
        self.assertEqual((out["groups"], out["counts"]), (original["groups"], original["counts"]))

    def test_a_replay(self):
        again = self.assert_replay("b15-25", run_25, D25)
        self.assertTrue(again["exhaustive"])


class TestGroupB15_5(B15Case):
    """B15-5 A live health department route cannot hide GTB Hospital's missing route or evidence."""

    def test_group(self):
        out = run_g5()
        self.assertEqual(out["rollup"]["HFW"], {"own": ["live"], "children": {"GTBH": ["unmapped"]},
                                                "omissions": ["GTBH"], "state": "partial"})
        self.assertEqual((out["exhaustive"], out["blockers"]), (False, ["unmapped-buyers"]))
        self.assertEqual(out["health_gaps"], {"GTBH": "parent-link-only"})
        self.assertEqual({k: v["state"] for k, v in out["rollup"].items() if k != "HFW"},
                         {"DJB": "covered", "DOE": "covered", "MCD": "covered", "NDMC-C": "covered",
                          "POLICE": "covered", "PWD": "covered"})
        whole = run_g5(omit_hospital=False)
        self.assertEqual((whole["rollup"]["HFW"]["state"], whole["exhaustive"]), ("covered", True))
        self.assertEqual(digest(out), DG5)
        self.assert_replay("b15-g5", run_g5, DG5)
