"""B08 group 2 (NHAI invitations): A, B and A-prime runs on synthetic NITs, sections, packages, contracts and RFP clauses."""
from v3.b08 import fixtures as F
from v3.b08 import nhai as N
from v3.b08.common import digest
from v3.b08.tests.base import B08Case

D06 = "b59fa7f220811914110f0b1628811d053c62ced370fa6dfec4876f10948de885"
D07 = "53e197f6280a181379e085e7f41f06b8158d929c22e86f8b7f22f9069412190c"
D08 = "019a6ed798894de2bbc40b1789ed8cec4bd5d401c28a4154f2e68c259cfc9dc0"
D09 = "c5cae4924ad48a454e8e7210b5870de40e6fd0ac2de77f9ef0bb3ffa2521352c"
D10 = "d7a61999b744ff29194a1e5a302c2997de0b589d610070dbd6fd1c511870de0d"
DG2 = "1213893197f55094e3a79f8501eaf37fd4c13c8a29a31edceadc4f42b002f187"


def run_06(prefix=None, signed=True):
    return N.attribute_issuers(F.issuer_nits(prefix, signed), F.EDITION, F.SIGNATURES)


def run_07(start="0+000", end="10+000", length="10.0"):
    return N.read_chainage(F.chainage_text(start, end, length))


def run_08(same=False, notices=None, corridors=None):
    return N.corridor_packages(corridors or F.CORRIDORS, notices or F.corridor_notices(same))


def run_09(add=False):
    return N.classify_contracts(F.road_contracts(add))


def run_10(change=False, rfp=None):
    roles = N.channel_roles(rfp or F.DL05_RFP, F.CLAUSE, F.CHANNELS)
    return {"roles": roles, "checks": N.route_checks(roles, F.dl05_postings(change))}


def run_g2():
    return N.issuer_separation(F.separation_nits(), F.EDITION, F.SIGNATURES, {"NIT-DL05": F.DL05_RFP}, F.CHANNELS,
                               F.dl05_postings(True))


class TestB08_06(B08Case):
    """B08.06 A direct NHAI NIT and an IHMCL package each need their own issuer signature, whatever the portal prefix."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual({k: (v["issuer"], v["office"], v["portal_code"]) for k, v in out["nits"].items()},
                         {"NIT-NHAI-1": ("LEGAL-NHAI", "NHAI-PIU-AGR", "NHAI"),
                          "NIT-IHMCL-1": ("LEGAL-IHMCL", "IHMCL-HO", None)})
        self.assertTrue(out["separately_evidenced"])
        self.assertEqual(out["shared_portal_codes"], {})
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06("2026_NHAI_295749_1", signed=False)
        row = out["nits"]["NIT-IHMCL-1"]
        self.assertEqual((row["portal_code"], row["issuer"], row["status"], row["reason"]),
                         ("NHAI", None, "unresolved", "missing_office"))
        self.assertEqual(out["issuers"], ["LEGAL-NHAI"])
        self.assertFalse(out["separately_evidenced"])
        self.assertEqual(out["shared_portal_codes"], {"NHAI": ["LEGAL-NHAI", "unresolved"]})
        self.assertEqual(out["nits"]["NIT-NHAI-1"], original["nits"]["NIT-NHAI-1"])
        signed = run_06("2026_NHAI_295749_1", signed=True)
        self.assertEqual(signed["nits"]["NIT-IHMCL-1"]["issuer"], "LEGAL-IHMCL")
        self.assertEqual(signed["shared_portal_codes"], {"NHAI": ["LEGAL-IHMCL", "LEGAL-NHAI"]})

    def test_a_replay(self):
        self.assert_replay("b08-06", run_06, D06, changed=lambda: run_06("2026_NHAI_295749_1", signed=False))


class TestB08_07(B08Case):
    """B08.07 A 10 km section starting at km 42 keeps its start chainage; the quoted length is stored beside it."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["Section 1"], {"from_km": "0.000", "to_km": "10.000", "direction": "ascending",
                                            "span_km": "10.000", "quoted_length_km": "10.000",
                                            "length_check": "consistent"})
        self.assertEqual((out["Section 2"]["from_km"], out["Section 2"]["to_km"]), ("52.000", "61.500"))
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07("42+000", "52+000")
        self.assertEqual((out["Section 1"]["from_km"], out["Section 1"]["to_km"], out["Section 1"]["span_km"],
                          out["Section 1"]["quoted_length_km"]), ("42.000", "52.000", "10.000", "10.000"))
        self.assertEqual(out["Section 2"], original["Section 2"])
        odd = run_07("42+000", "52+000", "12.0")
        self.assertEqual((odd["Section 1"]["from_km"], odd["Section 1"]["quoted_length_km"],
                          odd["Section 1"]["length_check"]), ("42.000", "12.000", "differs"))
        self.assertEqual(self.rejected(N.read_chainage, "length 10 km").reason, "no-chainage")

    def test_a_replay(self):
        self.assert_replay("b08-07", run_07, D07, changed=lambda: run_07("42+000", "52+000"))


class TestB08_08(B08Case):
    """B08.08 Delhi-Dehradun keeps its cited spans; JK-01 and JK-02 stay separate with one title and opening date."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual([s["id"] for s in out["spans"]["DDE"]], ["DDE-S1", "DDE-S2", "DDE-S3"])
        self.assertEqual(out["by_corridor"], {"DDE": ["DDE-01", "DDE-02"], "JK": ["JK-01", "JK-02"]})
        self.assertEqual(out["packages"]["DDE-02"]["spans"], ["DDE-S2"])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(same=True)
        self.assertEqual(out["by_corridor"]["JK"], ["JK-01", "JK-02"])
        self.assertEqual((out["packages"]["JK-01"]["notices"], out["packages"]["JK-02"]["notices"]),
                         (["JK-N1"], ["JK-N2"]))
        self.assertEqual(out["packages"]["JK-01"]["titles"], out["packages"]["JK-02"]["titles"])
        self.assertEqual(out["packages"]["JK-02"]["openings"], ["2026-12-20"])
        self.assertEqual(out["spans"], original["spans"])
        self.assertEqual((out["packages"]["DDE-01"], out["packages"]["DDE-02"]),
                         (original["packages"]["DDE-01"], original["packages"]["DDE-02"]))
        bare = F.corridor_notices(True)
        bare[3] = dict(bare[3], package="JK")
        self.assertEqual(self.rejected(run_08, notices=bare).reason, "package-suffix-missing")
        uncited = {"DDE": {"name": "x", "spans": [dict(F.DDE_SPANS[0], citation=None)]}, "JK": F.CORRIDORS["JK"]}
        self.assertEqual(self.rejected(run_08, corridors=uncited).reason, "uncited-span")

    def test_a_replay(self):
        self.assert_replay("b08-08", run_08, D08, changed=lambda: run_08(same=True))


class TestB08_09(B08Case):
    """B08.09 An operations-only call on a road built under HAM is classified from its own clauses."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual({k: v["current_model"] for k, v in out.items()}, {"C-R1-2019": "HAM", "C-R2-2021": "EPC"})
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(add=True)
        self.assertEqual(out["C-R1-2026"]["current_model"], "O&M")
        self.assertEqual(out["C-R1-2026"]["project_history"], [{"contract": "C-R1-2019", "model": "HAM"}])
        self.assertEqual((out["C-R1-2019"], out["C-R2-2021"]), (original["C-R1-2019"], original["C-R2-2021"]))

    def test_a_replay(self):
        self.assert_replay("b08-09", run_09, D09, changed=lambda: run_09(add=True))


class TestB08_10(B08Case):
    """B08.10 Clause 6.7(b) of DL-05 sends amendment checks to IHMCL while submissions stay on eTenders."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual((out["roles"]["amendment"]["host"], out["roles"]["submission"]["host"]),
                         ("ihmcl.invalid", "etenders.invalid"))
        self.assertEqual(out["checks"]["amendment_check"], {"host": "ihmcl.invalid", "found": [],
                                                            "status": "no-amendment"})
        self.assertEqual(out["checks"]["submission_check"]["listing"], ["listing-dl05-v1"])
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(change=True)
        self.assertEqual(out["checks"]["amendment_check"], {"host": "ihmcl.invalid", "found": ["ADD-1"],
                                                            "status": "amended"})
        self.assertEqual(out["checks"]["submission_check"], original["checks"]["submission_check"])
        self.assertEqual(out["roles"], original["roles"])
        portal_only = dict(out["roles"], amendment=out["roles"]["submission"])
        self.assertEqual(N.route_checks(portal_only, F.dl05_postings(True))["amendment_check"]["found"], [])
        bare = dict(F.DL05_RFP, clauses={"6.8": F.DL05_RFP["clauses"]["6.8"]})
        self.assertEqual(self.rejected(run_10, rfp=bare).reason, "clause-missing")

    def test_a_replay(self):
        self.assert_replay("b08-10", run_10, D10, changed=lambda: run_10(change=True))


class TestGroupB08_2(B08Case):
    """B08-2 Two records with agency code NHAI keep separate NHAI and IHMCL issuers, routes and contract models."""

    def test_group_scenario(self):
        out = run_g2()
        recs = out["records"]
        self.assertEqual({k: (v["portal_code"], v["issuer"]) for k, v in recs.items()},
                         {"2026_NHAI_900301_1": ("NHAI", "LEGAL-NHAI"), "2026_NHAI_900411_1": ("NHAI", "LEGAL-IHMCL")})
        self.assertEqual(out["shared_portal_codes"], {"NHAI": ["LEGAL-IHMCL", "LEGAL-NHAI"]})
        self.assertNotEqual(out["keys"]["2026_NHAI_900301_1"], out["keys"]["2026_NHAI_900411_1"])
        self.assertEqual((recs["2026_NHAI_900411_1"]["amendment_host"], recs["2026_NHAI_900411_1"]["amendments"]),
                         ("ihmcl.invalid", ["ADD-1"]))
        self.assertEqual(recs["2026_NHAI_900301_1"]["amendments"], [])
        self.assertTrue(out["separately_evidenced"])
        toll = F.road_contracts() + [{"id": "C-R1-IHMCL", "road": "R1", "year": 2026, "payment": "monthly fee",
                                      "responsibility": "user fee collection at the plaza"}]
        model = N.classify_contracts(toll)["C-R1-IHMCL"]
        self.assertEqual((model["current_model"], model["project_history"]),
                         ("fee-collection", [{"contract": "C-R1-2019", "model": "HAM"}]))
        self.assertEqual(N.read_chainage(F.chainage_text())["Section 1"]["from_km"], "0.000")
        self.assertEqual(N.corridor_packages(F.CORRIDORS, F.corridor_notices(True))["by_corridor"]["JK"],
                         ["JK-01", "JK-02"])
        self.assert_replay("b08-g2", run_g2, DG2)
