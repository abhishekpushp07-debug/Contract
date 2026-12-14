"""B25 group 4 (Goa): A, B and A-prime runs on synthetic directories, works notices, orders, channels, corrigenda."""
from v3.b25 import checks as C
from v3.b25 import fixtures as F
from v3.b25 import goa as G
from v3.b25.common import digest
from v3.b25.tests.base import B25Case

D16 = "9b4b01a2c51da10b8ab63596f4b33ca02a594626c23f4981198252495fd37965"
D17 = "5a7df329d656b2b11d7ce997cee15412f00f6434c4b9e013d9ecb683be041695"
D18 = "340f6e089f512a4222288322cb8b4fbc6527f114004e73881a3c7515e4c00192"
D19 = "c46a4a5b7402ceecc64cc9373738048a7ef76e85b028fa4fbe0f4ec6b56979a6"
D20 = "1ee408264524e6e821f9bbcf62a3984cc178041ccaa5311431a8313ccf3508d7"
DG4 = "506e15b404ca334158a9b32465c9dc16a18ac9d226a995abf3604fa22d6aa5b0"


def run_16(port=False):
    return G.department_total(F.ga_directory(port), F.GA_ROSTER)


def run_17(beach="Calangute"):
    return [G.works_division(F.ga_works(beach), F.GA_DIVISIONS, F.GA_PLACES),
            G.works_division(F.GA_WORKS_OTHER, F.GA_DIVISIONS, F.GA_PLACES)]


def run_18(beneficiary="Synthetic Panaji City Corporation"):
    return G.agency_project(F.ga_order(beneficiary), F.GA_ROSTER)


def run_19(drop_south=False):
    return G.district_coverage(F.GA_SAMPLES, F.ga_observations(drop_south), F.GA_CHANNELS)


def run_20(neighbour=False):
    return [G.apply_corrigendum(F.GA_PARENT, F.ga_corrigendum(neighbour), F.GA_DOCS), dict(F.GA_NEIGHBOUR["terms"])]


def run_g4():
    return C.group4()


class TestB25_16(B25Case):
    """B25.16 A national port listed in Goa's directory stays outside the state department total."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual((out["state_departments"], out["state_total"], out["outside_state"], out["held"]),
                         (["GA-PWD", "GA-TOUR", "GA-WRD"], 3, [], []))
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(port=True)
        self.assertEqual((out["state_departments"], out["state_total"]),
                         (original["state_departments"], original["state_total"]))
        self.assertEqual(out["outside_state"], [{"id": "IN-PORT-MRM", "control": "union"}])
        unknown = G.department_total(F.ga_directory() + [{"name": "Synthetic Unlisted Board"}], F.GA_ROSTER)
        self.assertEqual((unknown["held"], unknown["state_total"]),
                         ([{"name": "Synthetic Unlisted Board", "reason": "unregistered-roster-entry"}], 3))

    def test_a_replay(self):
        again = self.assert_replay("b25-16", run_16, D16)
        self.assertEqual(again["state_total"], 3)


class TestB25_17(B25Case):
    """B25.17 A Goa works invitation names its state division independently of the coastal site name."""

    def test_a_original(self):
        out, other = run_17()
        self.assertEqual((out["division"], out["department"]), ("GA-PWD-WD-VI", "GA-PWD"))
        self.assertEqual(out["sites"], [{"name": "Calangute", "place": "GA-PL-CLG", "district": "GA-D-NORTH"}])
        self.assertEqual((other["division"], [s["place"] for s in other["sites"]]), ("GA-PWD-WD-XI", ["GA-PL-CDL"]))
        self.assertEqual(digest(run_17()), D17)

    def test_b_changed(self):
        original = run_17()
        out, other = run_17("Colva")
        self.assertEqual((out["division"], out["department"]), (original[0]["division"], original[0]["department"]))
        self.assertEqual(out["sites"], [{"name": "Colva", "place": "GA-PL-CLV", "district": "GA-D-SOUTH"}])
        self.assertEqual(other, original[1])
        err = self.rejected(G.works_division, dict(F.ga_works(), inviting=""), F.GA_DIVISIONS, F.GA_PLACES)
        self.assertEqual(err.reason, "no-inviting-division")

    def test_a_replay(self):
        again = self.assert_replay("b25-17", run_17, D17)
        self.assertEqual(again[0]["division"], "GA-PWD-WD-VI")


class TestB25_18(B25Case):
    """B25.18 Tourism infrastructure bought by a water agency stays attributed to that contracting agency."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual((out["buyer"], out["buyer_kind"], out["beneficiary"], out["purpose_class"]),
                         ("GA-WRD", "water", "GA-CCP", "tourism-infrastructure"))
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18("Synthetic Goa Tourism Department")
        self.assertEqual((out["buyer"], out["buyer_kind"], out["beneficiary"], out["purpose_class"]),
                         ("GA-WRD", "water", "GA-TOUR", original["purpose_class"]))
        self.assertEqual(run_18(), original)
        err = self.rejected(G.agency_project, dict(F.ga_order(), purchaser=None), F.GA_ROSTER)
        self.assertEqual(err.reason, "no-purchaser")

    def test_a_replay(self):
        again = self.assert_replay("b25-18", run_18, D18)
        self.assertEqual(again["buyer"], "GA-WRD")


class TestB25_19(B25Case):
    """B25.19 A notice found only in North Goa leaves South Goa district coverage unverified."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual({d: (v["status"], v["observed_on"]) for d, v in out.items()},
                         {"GA-D-NORTH": ("verified", "2026-11-11"), "GA-D-SOUTH": ("verified", "2026-11-12")})
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(drop_south=True)
        self.assertEqual(out["GA-D-SOUTH"], {"channel": "south-goa-collectorate-board",
                                             "samples": ["SYN-SG/COL/2026-27/07"], "found": [],
                                             "found_elsewhere": ["SYN-SG/COL/2026-27/07"], "observed_on": None,
                                             "status": "unverified"})
        self.assertEqual(out["GA-D-NORTH"], original["GA-D-NORTH"])
        undated = [dict(F.ga_observations()[1], observed_on="")]
        err = self.rejected(G.district_coverage, F.GA_SAMPLES, undated, F.GA_CHANNELS)
        self.assertEqual((err.reason, err.detail), ("undated-observation", {"channel": "south-goa-collectorate-board"}))

    def test_a_replay(self):
        again = self.assert_replay("b25-19", run_19, D19)
        self.assertEqual(again["GA-D-SOUTH"]["status"], "verified")


class TestB25_20(B25Case):
    """B25.20 A Goa corrigendum link resolving to a different competition leaves the original terms unchanged."""

    def test_a_original(self):
        fixed, neighbour = run_20()
        self.assertEqual((fixed["applied"], fixed["mismatch"], fixed["terms"]),
                         (True, [], {"closes": "2026-12-07T15:00:00+05:30", "emd": 45000}))
        self.assertEqual(neighbour, {"closes": "2026-12-01T15:00:00+05:30", "emd": 38000})
        self.assertEqual(digest(run_20()), D20)

    def test_b_changed(self):
        original = run_20()
        fixed, neighbour = run_20(neighbour=True)
        self.assertEqual((fixed["applied"], fixed["mismatch"], fixed["target_ref"]),
                         (False, ["ref"], "SYN-GA-PWD/WD-VI/2026-27/34"))
        self.assertEqual(fixed["terms"], F.GA_PARENT["terms"])
        self.assertEqual(neighbour, original[1])
        err = self.rejected(G.apply_corrigendum, F.GA_PARENT, dict(F.ga_corrigendum(), link="DOC-99"), F.GA_DOCS)
        self.assertEqual(err.reason, "dangling-correction-link")

    def test_a_replay(self):
        again = self.assert_replay("b25-20", run_20, D20)
        self.assertTrue(again[0]["applied"])


class TestGroupB25_4(B25Case):
    """B25-4 An invitation from a national port is distinct from a state works invitation."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual((out["state_total"], out["outside_state"]), (3, ["IN-PORT-MRM"]))
        self.assertEqual(out["state_invitation"], ["GA-PWD-WD-VI", "GA-PWD"])
        self.assertEqual(out["port_invitation"], ["IN-PORT-MRM", "union", "unregistered-inviting-division"])
        self.assertEqual(out["shared_site"], ["GA-PL-CLG"])
        self.assertEqual(out["port_correction"], [False, ["issuer"]])
        self.assertEqual(out["state_terms"], F.GA_PARENT["terms"])
        self.assertEqual(out["districts"], {"GA-D-NORTH": "verified", "GA-D-SOUTH": "verified"})
        without = C.group4(port=False)
        self.assertEqual((without["state_total"], without["outside_state"]), (3, []))
        self.assert_group_replay("B25-4", run_g4, DG4)
