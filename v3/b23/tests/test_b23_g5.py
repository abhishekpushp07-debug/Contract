"""B23 group 5 (regional): A, B and A-prime runs on synthetic variants, owners, samples, packages and rosters."""
from v3.b23 import checks as C
from v3.b23 import fixtures as F
from v3.b23 import regional as X
from v3.b23.common import digest
from v3.b23.tests.base import B23Case

D21 = "271dedf43032ee6890ef9d48874617560f0c30afdaab91f784446ab0bb281e23"
D22 = "1e9ae6d5e7dfde780d1fc7cedba7d7741d229ee602c28f892b003821a209480b"
D23 = "af8d5b57aa01d6363fb0ad65a3240b886dda52cb352401e9c66b73868f3e9d11"
D24 = "149074ff3db84dfc13451ec520729adc3bbd68d20efe6cfd2acb1c2494a6d9a2"
D25 = "622401474d0f054ef00b8d0ce7a98d773d49d955400b96a5c3ed0bd6e81de02c"
DG5 = "670f637eb242ec58f4eb44f0da4f0a338ceec9e3f348535cc81a7479cbc6e9b4"
ON = "2026-11-15"


def run_21(gujarati_package="૩"):
    return X.reference_variants(F.variants(gujarati_package))


def run_22(state_emblem=False):
    return [X.contracting_buyer(F.purchase_terms(state_emblem), F.REGISTRY),
            X.contracting_buyer(F.MH_TERMS, F.REGISTRY)]


def run_23(drop_ut=False, gaps=None):
    return X.local_samples(F.samples(drop_ut), F.gaps(drop_ut) if gaps is None else gaps, F.JURIS_ALIASES)


def run_24(shift_end=False):
    return X.package_overlaps(F.packages(shift_end))


def run_25(both_names=False, listed=None):
    return X.missing_authorities(F.ROSTERS, F.PAST_NAMES, F.VERIFIED, listed or F.listed_missing(both_names), ON)


def run_g5():
    return C.group5()


class TestB23_21(B23Case):
    """B23.21 Gujarati and Marathi variants keep original digits and link only on issuer, reference and package."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual([(link["ref"], link["package"], link["ids"]) for link in out["links"]],
                         [("GMDC/MIN/12/2026", "3", ["GU-POST-1", "MR-POST-1"]),
                          ("GMDC/MIN/13/2026", "1", ["GU-POST-2", "MR-POST-2"])])
        self.assertEqual(out["held"], [])
        first = out["variants"][0]
        self.assertEqual((first["raw_ref"], first["ref_key"], first["raw_package"]),
                         ("GMDC/MIN/૧૨/૨૦૨૬", "GMDC/MIN/12/2026", "પેકેજ ૩"))
        self.assertEqual(out["variants"][1]["raw_ref"], "GMDC/MIN/१२/२०२६")
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(gujarati_package="૪")
        self.assertEqual(out["links"], original["links"][1:])
        self.assertEqual(out["held"], [{"buyer": "GJ-GMDC", "ref": "GMDC/MIN/12/2026", "reason": "package-differs",
                                        "ids": ["GU-POST-1", "MR-POST-1"]}])
        first = out["variants"][0]
        self.assertEqual((first["raw_ref"], first["raw_package"], first["package_key"]),
                         ("GMDC/MIN/૧૨/૨૦૨૬", "પેકેજ ૪", "4"))
        self.assertEqual(out["variants"][1:], original["variants"][1:])
        other = F.variants()
        other[3] = dict(other[3], buyer="GJ-GIDC")
        self.assertEqual([link["ref"] for link in X.reference_variants(other)["links"]], ["GMDC/MIN/12/2026"])

    def test_a_replay(self):
        again = self.assert_replay("b23-21", run_21, D21,
                                   between=lambda: run_21(gujarati_package="૪"))
        self.assertEqual(len(again["links"]), 2)


class TestB23_22(B23Case):
    """B23.22 A state parent link never displaces the corporation that signed the terms as buyer."""

    def test_a_original(self):
        gidc, msrdc = run_22()
        self.assertEqual((gidc["buyer"], gidc["buyer_kind"], gidc["owners"], gidc["letterhead_mentions"]),
                         ("GJ-GIDC", "corporation", ["ST-GJ"], []))
        self.assertEqual((msrdc["buyer"], msrdc["owners"]), ("MH-MSRDC", ["ST-MH"]))
        self.assertEqual(digest(run_22()), D22)

    def test_b_changed(self):
        original = run_22()
        gidc, msrdc = run_22(state_emblem=True)
        self.assertEqual((gidc["buyer"], gidc["owners"]), ("GJ-GIDC", ["ST-GJ"]))
        self.assertEqual(gidc["letterhead_mentions"], ["ST-GJ"])
        self.assertEqual(msrdc, original[1])
        err = self.rejected(X.contracting_buyer, dict(F.purchase_terms(), purchase_terms=""), F.REGISTRY)
        self.assertEqual((err.reason, err.detail["field"]), ("no-binding-clause", "purchase_terms"))

    def test_a_replay(self):
        again = self.assert_replay("b23-22", run_22, D22,
                                   between=lambda: run_22(state_emblem=True))
        self.assertEqual(again[0]["buyer"], "GJ-GIDC")


class TestB23_23(B23Case):
    """B23.23 Every area needs a dated local-body sample or a coded, evidenced reason why none exists."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual((out["count"], out["complete"], out["violations"]), (4, True, []))
        self.assertEqual(out["jurisdictions"]["DNHDD"]["samples"],
                         ["SYN-DNHDD-DMC-S1@2026-11-12", "SYN-DNHDD-SMC-S1@2026-11-12"])
        self.assertEqual({k: v["status"] for k, v in out["jurisdictions"].items()},
                         {"RJ": "sampled", "GJ": "sampled", "MH": "sampled", "DNHDD": "sampled"})
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(drop_ut=True)
        self.assertEqual((out["complete"], out["violations"]), (False, ["DNHDD"]))
        self.assertEqual(out["jurisdictions"]["DNHDD"], {"samples": [], "gap": {"reason": None, "evidence": None},
                                                         "status": "absent-without-reason"})
        for code in ("RJ", "GJ", "MH"):
            self.assertEqual(out["jurisdictions"][code], original["jurisdictions"][code])
        coded = run_23(drop_ut=True, gaps=[{"jurisdiction": "Daman and Diu", "reason": "host-unreachable-in-window",
                                            "evidence": "SYN-GAP-LOG-7@2026-11-12"}])
        self.assertEqual((coded["complete"], coded["jurisdictions"]["DNHDD"]["status"]), (True, "explained-absence"))
        bad = F.samples() + [{"jurisdiction": "Goa", "sample_id": "SYN-GOA-S1", "dated": "2026-11-12"}]
        err = self.rejected(X.local_samples, bad, [], F.JURIS_ALIASES)
        self.assertEqual((err.reason, err.detail), ("unknown-jurisdiction", {"name": "Goa"}))

    def test_a_replay(self):
        again = self.assert_replay("b23-23", run_23, D23,
                                   between=lambda: run_23(drop_ut=True))
        self.assertTrue(again["complete"])


class TestB23_24(B23Case):
    """B23.24 Overlapping road sections with different package boundaries remain separate procurements."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual((out["count"], out["overlaps"]), (3, []))
        self.assertEqual(out["duplicates"], [{"package": "SH-SYN-12/PKG-A", "sources": ["gj-portal", "mr-repost"]}])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(shift_end=True)
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["overlaps"], [{"road": "SH-SYN-12", "packages": ["SH-SYN-12/PKG-A", "SH-SYN-12/PKG-B"],
                                            "from_km": "40", "to_km": "41", "km": "1"}])
        self.assertEqual(out["procurements"][1]["to_km"], "41")
        self.assertEqual(out["procurements"][2], original["procurements"][2])
        self.assertEqual(out["duplicates"], original["duplicates"])
        clash = F.packages() + [dict(F.packages()[0], source="other", end_km=81)]
        err = self.rejected(X.package_overlaps, clash)
        self.assertEqual((err.reason, err.detail["package"]), ("package-boundary-conflict", "SH-SYN-12/PKG-A"))

    def test_a_replay(self):
        again = self.assert_replay("b23-24", run_24, D24,
                                   between=lambda: run_24(shift_end=True))
        self.assertEqual(again["count"], 3)


class TestB23_25(B23Case):
    """B23.25 An authority listed under old and new names counts once, so each roster's gap list balances."""

    def test_a_original(self):
        out = run_25()
        self.assertTrue(all(v["reconciled"] for v in out.values()))
        self.assertEqual({k: v["missing"] for k, v in out.items()},
                         {"RJ": ["RJ-RHB"], "GJ": ["GJ-WSB"], "MH": ["MH-MMRDA", "MH-NMC"], "DNHDD": ["DNHDD-DIU-MC"]})
        self.assertEqual(out["MH"]["collapsed"], {})
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(both_names=True)
        self.assertEqual((out["MH"]["listed"], out["MH"]["missing"], out["MH"]["reconciled"]),
                         (["MH-MMRDA", "MH-NMC"], ["MH-MMRDA", "MH-NMC"], True))
        self.assertEqual(out["MH"]["collapsed"], {"MH-MMRDA": [
            "Synthetic Bombay Metropolitan Region Development Authority",
            "Synthetic Mumbai Metropolitan Region Development Authority"]})
        for code in ("RJ", "GJ", "DNHDD"):
            self.assertEqual(out[code], original[code])
        wrong = F.listed_missing() + [{"jurisdiction": "MH", "name": "Synthetic Gujarat Water Supply Board"}]
        mixed = run_25(listed=wrong)
        self.assertEqual((mixed["MH"]["unresolved_names"], mixed["MH"]["reconciled"]),
                         (["Synthetic Gujarat Water Supply Board"], False))

    def test_a_replay(self):
        again = self.assert_replay("b23-25", run_25, D25,
                                   between=lambda: run_25(both_names=True))
        self.assertTrue(again["MH"]["reconciled"])


class TestGroupB23_5(B23Case):
    """B23-5 A Gujarati or Marathi repost links to its tender and never adds a duplicate procurement."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual((out["posts"], out["tenders"], out["held"]), (4, 2, []))
        self.assertEqual((out["package_rows"], out["procurements"]), (4, 3))
        self.assertEqual(out["duplicates"], [{"package": "SH-SYN-12/PKG-A", "sources": ["gj-portal", "mr-repost"]}])
        self.assertEqual(out["buyer"], "GJ-GIDC")
        self.assertTrue(out["samples_complete"] and out["missing_reconciled"])
        self.assert_group_replay("B23-5", run_g5, DG5)
