"""B23 group 3 (Maharashtra): A, B and A-prime runs on synthetic MahaTenders samples, numbers and references."""
from v3.b23 import checks as C
from v3.b23 import fixtures as F
from v3.b23 import maharashtra as M
from v3.b23.common import digest
from v3.b23.tests.base import B23Case

D11 = "94b9e5075f0900e64f0a5e40878123c1bf941aa27d166a6f489c68bc4cdd75d6"
D12 = "85ada7caebcaf012c662913fbca5a8c005e2336c06064a0128c2dce225450c2a"
D13 = "57667ef4627e83beb7d9d2edc38d2643e97d086bb078356cf4e12935f3647758"
D14 = "91b71b1ea8acf0acd54358dea5390de3a7daaef98330b02e1b059e4cafc77bdb"
D15 = "1353e5a14b394d334d1f26c012bed09f9e3736b73e07828d037ff013b5a13ff9"
DG3 = "de1aa961d510ec028ddeb0b395e05142281adcb72c5bc6d6908e1b720cfc5fb8"
PMC_LIGHTING = {"id": "PMC/LGT/2026/02", "title": "Ward 9 street lights",
                "award_authority": "Work order issued by Synthetic Pune Municipal Corporation",
                "roles": [{"role": "power-supply", "text": "Synthetic Maharashtra Power Distribution Company"}],
                "logos": ["Synthetic Pune Municipal Corporation"]}


def run_11(drop=()):
    return M.city_coverage(F.MH_FROZEN, F.mh_results(drop))


def run_12(new_portal_id=False):
    return M.bid_identifiers(F.mh_observations(new_portal_id))


def run_13(copied_title=False):
    return M.authority_contracts(F.mh_tenders(copied_title), F.REGISTRY)


def run_14(energy_logo=False):
    return [M.lighting_purchaser(F.lighting_contract(energy_logo), F.REGISTRY),
            M.lighting_purchaser(PMC_LIGHTING, F.REGISTRY)]


def run_15(year="२०२६-२७"):
    return [M.marathi_reference(c, F.MH_REFERENCES) for c in F.marathi_corrigenda(year)]


def run_g3():
    return C.group3()


class TestB23_11(B23Case):
    """B23.11 One frozen sample ID absent from the portal results cuts only its own city's ratio."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["cities"]["Pune"], {"sample": 4, "matched": 4, "coverage": "4/4", "missing": []})
        self.assertEqual(out["cities"]["Nagpur"]["coverage"], "2/3")
        self.assertEqual(out["outside_sample"], 1)
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(drop=("PMC/2026-27/318",))
        self.assertEqual(out["cities"]["Pune"], {"sample": 4, "matched": 3, "coverage": "3/4",
                                                 "missing": ["PMC/2026-27/318"]})
        self.assertEqual(out["cities"]["Nagpur"], original["cities"]["Nagpur"])
        self.assertEqual(out["outside_sample"], original["outside_sample"])
        late = dict(F.MH_FROZEN, frozen_at="2026-11-11T10:00:00+05:30")
        err = self.rejected(M.city_coverage, late, F.mh_results())
        self.assertEqual(err.reason, "sample-not-frozen-first")

    def test_a_replay(self):
        again = self.assert_replay("b23-11", run_11, D11,
                                   between=lambda: run_11(drop=("PMC/2026-27/318",)))
        self.assertEqual(again["cities"]["Pune"]["coverage"], "4/4")


class TestB23_12(B23Case):
    """B23.12 A new portal record ID is appended to the same bid while the issuer's own tender number is kept."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual(out["count"], 2)
        rows = sorted(out["bids"].values(), key=lambda r: r["issuer"])
        self.assertEqual([(r["issuer"], r["local_no"], r["portal_ids"]) for r in rows],
                         [("MH-PMC", "PMC/RD/44/2026-27", ["2026_PMC_118310_1"]),
                          ("MH-PMRDA", "PMRDA/ENG/12/2026-27", ["2026_PMRDA_118204_1"])])
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(new_portal_id=True)
        self.assertEqual(sorted(out["bids"]), sorted(original["bids"]))
        key = next(k for k, r in out["bids"].items() if r["issuer"] == "MH-PMRDA")
        self.assertEqual(out["bids"][key], {"issuer": "MH-PMRDA", "local_no": "PMRDA/ENG/12/2026-27",
                                            "portal_ids": ["2026_PMRDA_118204_1", "2026_PMRDA_119002_1"],
                                            "portal_current": "2026_PMRDA_119002_1"})
        pmc = next(k for k, r in out["bids"].items() if r["issuer"] == "MH-PMC")
        self.assertEqual(out["bids"][pmc], original["bids"][pmc])
        err = self.rejected(M.bid_identifiers, [dict(F.mh_observations()[0], local_no="")])
        self.assertEqual((err.reason, err.detail), ("no-local-number", {"portal_id": "2026_PMRDA_118204_1"}))
        clash = F.mh_observations() + [dict(F.mh_observations()[1], portal_id="2026_PMRDA_118204_1")]
        self.assertEqual(self.rejected(M.bid_identifiers, clash).reason, "portal-id-conflict")

    def test_a_replay(self):
        again = self.assert_replay("b23-12", run_12, D12,
                                   between=lambda: run_12(new_portal_id=True))
        self.assertEqual(again["count"], 2)


class TestB23_13(B23Case):
    """B23.13 A regional authority and a municipal corporation keep separate contracts for similar works."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual([(c["authority"], c["tender"]) for c in out["contracts"]],
                         [("MH-PMC", "PMC/RD/44/2026-27"), ("MH-PMRDA", "PMRDA/ENG/12/2026-27")])
        self.assertEqual(out["similar_titles_other_signer"], [])
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(copied_title=True)
        self.assertEqual(len(out["contracts"]), 2)
        self.assertEqual([c["authority"] for c in out["contracts"]], ["MH-PMC", "MH-PMRDA"])
        self.assertEqual(out["contracts"][1], original["contracts"][1])
        self.assertEqual(out["similar_titles_other_signer"], [["PMC/RD/44/2026-27", "PMRDA/ENG/12/2026-27"]])
        forged = F.mh_tenders()
        forged[1] = dict(forged[1], signature="MH-PMRDA")
        err = self.rejected(M.authority_contracts, forged, F.REGISTRY)
        self.assertEqual((err.reason, err.detail["named"], err.detail["signed"]),
                         ("signature-name-mismatch", ["MH-PMC"], "MH-PMRDA"))

    def test_a_replay(self):
        again = self.assert_replay("b23-13", run_13, D13,
                                   between=lambda: run_13(copied_title=True))
        self.assertEqual(len(again["contracts"]), 2)


class TestB23_14(B23Case):
    """B23.14 Street-light works stay bought by the roads body; a power utility logo is only a mention."""

    def test_a_original(self):
        road, city = run_14()
        self.assertEqual((road["purchaser"], road["suppliers"], road["logo_mentions"]),
                         ("MH-MSRDC", ["MH-POWER"], []))
        self.assertEqual(city["purchaser"], "MH-PMC")
        self.assertEqual(digest(run_14()), D14)

    def test_b_changed(self):
        original = run_14()
        road, city = run_14(energy_logo=True)
        self.assertEqual((road["purchaser"], road["suppliers"]), ("MH-MSRDC", ["MH-POWER"]))
        self.assertEqual(road["logo_mentions"], ["MH-POWER"])
        self.assertEqual(city, original[1])
        bad = dict(F.lighting_contract(), award_authority="Award by the competent authority")
        err = self.rejected(M.lighting_purchaser, bad, F.REGISTRY)
        self.assertEqual((err.reason, err.detail["found"]), ("binding-clause-not-unique", []))

    def test_a_replay(self):
        again = self.assert_replay("b23-14", run_14, D14,
                                   between=lambda: run_14(energy_logo=True))
        self.assertEqual(again[0]["purchaser"], "MH-MSRDC")


class TestB23_15(B23Case):
    """B23.15 Devanagari numerals are folded and matched with the year part still required."""

    def test_a_original(self):
        first, second = run_15()
        self.assertEqual((first["serial"], first["year"], first["target"], first["status"]),
                         ("45", "2026-27", "MH-PWD-PUNE-E2/NIT/45/2026-27", "resolved"))
        self.assertIn("४५/२०२६-२७", first["raw"])
        self.assertIn("45/2026-27", first["folded"])
        self.assertEqual(second["target"], "MH-PWD-PUNE-E2/NIT/46/2026-27")
        self.assertEqual(digest(run_15()), D15)

    def test_b_changed(self):
        original = run_15()
        first, second = run_15(year="२०२५-२६")
        self.assertEqual((first["serial"], first["year"], first["target"], first["reason"]),
                         ("45", "2025-26", None, "no-reference-for-serial-and-year"))
        self.assertEqual(second, original[1])
        bare = {"id": "SYN-MH-CORR-9", "office": "MH-PWD-PUNE-E2", "cited": "शुद्धिपत्रक (synthetic)"}
        self.assertEqual(self.rejected(M.marathi_reference, bare, F.MH_REFERENCES).reason, "no-cited-reference")

    def test_a_replay(self):
        again = self.assert_replay("b23-15", run_15, D15,
                                   between=lambda: run_15(year="२०२५-२६"))
        self.assertEqual(again[0]["status"], "resolved")


class TestGroupB23_3(B23Case):
    """B23-3 An independent urban authority's own tender number keys its bid apart from the corporation's."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual(out["bids"], [["MH-PMC", "ENG/12/2026-27", "2026_PMC_118311_1"],
                                       ["MH-PMRDA", "ENG/12/2026-27", "2026_PMRDA_118204_1"]])
        self.assertEqual(out["bid_count"], 2)
        self.assertEqual(out["contracts"], ["MH-PMC", "MH-PMRDA"])
        self.assertEqual((out["pune"], out["purchaser"]), ("4/4", "MH-MSRDC"))
        self.assertEqual(out["references"], ["MH-PWD-PUNE-E2/NIT/45/2026-27", "MH-PWD-PUNE-E2/NIT/46/2026-27"])
        self.assert_group_replay("B23-3", run_g3, DG3)
