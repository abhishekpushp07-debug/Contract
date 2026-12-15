"""B27 group 3 (Meghalaya): A, B and A-prime runs on mirrors, hospital supply, councils, registers, corrections."""
from v3.b27 import checks as C
from v3.b27 import fixtures as F
from v3.b27 import meghalaya as M
from v3.b27.common import digest
from v3.b27.tests.base import B27Case

D11 = "b7e6498c02bf030d4fee7114397af913e6a0d665425158c406c997185865828d"
D12 = "cd30d6863fa02880f81a6af38f94555e7ea569a3344e803bfd45e87ff1071ae3"
D13 = "353a10200f77074da6f7a2fb49ab1e1e324e3fce1844874110326625228b350a"
D14 = "40f6bb5c5027b481b96deb4c7cf9f2e40f0286b202bf1dacfa293c6bd174904e"
D15 = "46bafce8b2e04285fac404ed9e1ddd28f5513bd044e924fe96e16f496b7f28e9"
DG3 = "81e774ce35241ee551e956dc9d298ecef232e192535aaddd6b41574d46f4f2f6"


def run_11(mirror=False):
    return M.comparison_set(F.ml_observations(mirror))


def run_12(second=False):
    return [M.supply_parties(F.hospital_tender(second), F.ML_REGISTER),
            M.supply_parties(F.HOSPITAL_SIBLING, F.ML_REGISTER)]


def run_13(swap=False):
    return M.council_evidence(F.ADC_DIRECTORY, F.adc_checks(swap))


def run_14(repost_only=False):
    return M.local_register_coverage("ML-ADC-JH", F.jh_local_register(repost_only), F.ML_STATE_LIST, F.ML_REGISTER)


def run_15(heading="Corrigendum: Improvement of synthetic Jowai bypass road"):
    return [M.link_correction(F.ml_correction(heading), F.ML_INVITATIONS),
            M.link_correction(F.ML_SIBLING_CORRECTION, F.ML_INVITATIONS)]


def run_g3():
    return C.group3()


class TestB27_11(B27Case):
    """B27.11 Department copies traced upstream collapse into their state listing for comparison."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["count"], 2)
        self.assertEqual(out["observations"][0], {"ref": "SYN/ML-PHE/EE-SHG/2026-27/12",
                                                  "source": "https://ml-eproc.invalid/list/0412",
                                                  "mirrors": ["https://ml-phe.invalid/tenders/12"]})
        self.assertEqual((out["independent"], out["held"]), (["SYN/ML-PHE/EE-TURA/2026-27/19"], []))
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(mirror=True)
        self.assertEqual(out["count"], original["count"])
        self.assertEqual(out["observations"][0]["mirrors"], ["https://ml-health.invalid/notices/state-0412",
                                                             "https://ml-phe.invalid/tenders/12"])
        self.assertEqual(out["observations"][1], original["observations"][1])
        self.assertEqual(out["independent"], original["independent"])
        untraced = F.ml_observations() + [{"url": "https://ml-health.invalid/x", "kind": "department-copy",
                                           "ref": "SYN/ML-PHE/EE-SHG/2026-27/12", "upstream": None}]
        self.assertEqual(M.comparison_set(untraced)["held"], [{"url": "https://ml-health.invalid/x",
                                                               "reason": "untraced-copy"}])

    def test_a_replay(self):
        again = self.assert_replay("b27-11", run_11, D11, between=lambda: run_11(mirror=True))
        self.assertEqual(again["count"], 2)


class TestB27_12(B27Case):
    """B27.12 The bid signatory gives the buyer; hospitals are consignee rows however many are added."""

    def test_a_original(self):
        out, sibling = run_12()
        self.assertEqual((out["contracting_office"], out["office_kind"], out["facilities"]),
                         ("ML-PHE-DIV-SHG", "office", ["ML-HOSP-SHG"]))
        self.assertEqual(sibling["facilities"], ["ML-HOSP-TURA"])
        self.assertEqual(digest(run_12()), D12)

    def test_b_changed(self):
        original = run_12()
        out, sibling = run_12(second=True)
        self.assertEqual(out["contracting_office"], "ML-PHE-DIV-SHG")
        self.assertEqual(out["facilities"], ["ML-HOSP-SHG", "ML-HOSP-TURA"])
        self.assertEqual(out["consignees"][0], original[0]["consignees"][0])
        self.assertEqual(sibling, original[1])
        as_buyer = dict(F.hospital_tender(), signature="Medical Superintendent, Synthetic Shillong Civil Hospital")
        err = self.rejected(M.supply_parties, as_buyer, F.ML_REGISTER)
        self.assertEqual((err.reason, err.detail["office"]), ("signature-is-consignee", "ML-HOSP-SHG"))

    def test_a_replay(self):
        again = self.assert_replay("b27-12", run_12, D12, between=lambda: run_12(second=True))
        self.assertEqual(again[0]["facilities"], ["ML-HOSP-SHG"])


class TestB27_13(B27Case):
    """B27.13 A council counts only with a hit on its own board or a logged access failure."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual({c: r["status"] for c, r in out["councils"].items()},
                         {"ML-ADC-GH": "access-gap", "ML-ADC-JH": "evidenced", "ML-ADC-KH": "evidenced"})
        self.assertEqual(out["councils"]["ML-ADC-GH"]["access"], "tls-error")
        self.assertEqual(out["missing"], [])
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(swap=True)
        self.assertEqual(out["councils"]["ML-ADC-JH"], {"status": "missing", "evidence": None, "checked_on": None,
                                                        "access": "link-not-own-board",
                                                        "rejected_links": ["ML-ADC-KH"]})
        self.assertEqual(out["missing"], ["ML-ADC-JH"])
        self.assertEqual(out["councils"]["ML-ADC-KH"], original["councils"]["ML-ADC-KH"])
        self.assertEqual(out["councils"]["ML-ADC-GH"], original["councils"]["ML-ADC-GH"])
        unchecked = M.council_evidence(F.ADC_DIRECTORY, F.adc_checks()[:2])
        self.assertEqual(unchecked["councils"]["ML-ADC-GH"]["access"], "not-checked")

    def test_a_replay(self):
        again = self.assert_replay("b27-13", run_13, D13, between=lambda: run_13(swap=True))
        self.assertEqual(again["missing"], [])


class TestB27_14(B27Case):
    """B27.14 Only an unmatched council-signed notice, never a state repost, proves local coverage."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(out["rows"], [{"id": "JH-L1", "class": "state-repost"},
                                       {"id": "JH-L2", "class": "council-original"}])
        self.assertEqual((out["coverage"], out["originals"]), ("established", ["JH-L2"]))
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(repost_only=True)
        self.assertEqual((out["coverage"], out["reason"], out["originals"]),
                         ("not-established", "state-reposts-only", []))
        self.assertEqual(out["rows"][0], original["rows"][0])
        unsigned = [F.jh_local_register()[0], {"id": "JH-L3", "ref": "SYN/JHADC/EE/2026-27/09", "signature": None}]
        held = M.local_register_coverage("ML-ADC-JH", unsigned, F.ML_STATE_LIST, F.ML_REGISTER)
        self.assertEqual((held["coverage"], held["reason"], held["rows"][1]),
                         ("not-established", "no-council-original",
                          {"id": "JH-L3", "class": "held", "reason": "no-signature"}))

    def test_a_replay(self):
        again = self.assert_replay("b27-14", run_14, D14, between=lambda: run_14(repost_only=True))
        self.assertEqual(again["coverage"], "established")


class TestB27_15(B27Case):
    """B27.15 The NIT number quoted in the body, scoped to the office, links a correction whatever its heading."""

    def test_a_original(self):
        out, sibling = run_15()
        self.assertEqual((out["status"], out["quoted"], out["parent"], out["title_changed"]),
                         ("linked", "07/2026-27", "ML-INV-JWI-07", False))
        self.assertEqual(sibling["parent"], "ML-INV-TURA-07")
        self.assertEqual(digest(run_15()), D15)

    def test_b_changed(self):
        original = run_15()
        out, sibling = run_15("Corrigendum: Construction of synthetic Jowai ring road")
        self.assertEqual((out["status"], out["parent"], out["title_changed"]), ("linked", "ML-INV-JWI-07", True))
        self.assertEqual(out["titles"], {"correction": "Corrigendum: Construction of synthetic Jowai ring road",
                                         "invitation": "Improvement of synthetic Jowai bypass road"})
        self.assertEqual(sibling, original[1])
        bare = dict(F.ml_correction(), body="The bid due date is revised.")
        self.assertEqual((M.link_correction(bare, F.ML_INVITATIONS)["status"],
                          M.link_correction(bare, F.ML_INVITATIONS)["reason"]), ("unresolved", "no-quoted-invitation"))

    def test_a_replay(self):
        again = self.assert_replay("b27-15", run_15, D15,
                                   between=lambda: run_15("Corrigendum: Construction of synthetic Jowai ring road"))
        self.assertEqual(again[0]["parent"], "ML-INV-JWI-07")


class TestGroupB27_3(B27Case):
    """B27-3 Mirrored state listings never stand in for checks on each council's own board."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual(out["observation_count"], 2)
        self.assertEqual(out["mirrors"], {"SYN/ML-PHE/EE-SHG/2026-27/12": 2, "SYN/ML-PWD/EE-JWI/2026-27/07": 0})
        self.assertEqual(out["councils"], {"ML-ADC-GH": "access-gap", "ML-ADC-JH": "missing", "ML-ADC-KH": "evidenced"})
        self.assertEqual(out["jh_local"], ["not-established", "state-reposts-only"])
        self.assertEqual((out["supply_office"], out["correction_parent"]), ("ML-PHE-DIV-SHG", "ML-INV-JWI-07"))
        own = C.group3(mirror=False)
        self.assertEqual((own["councils"]["ML-ADC-JH"], own["jh_local"]), ("evidenced", ["established", None]))
        self.assertEqual(own["observation_count"], out["observation_count"])
        self.assert_group_replay("B27-3", run_g3, DG3, between=lambda: C.group3(mirror=False))
