"""B23 group 4 (DNHDD): A, B and A-prime runs on synthetic hosts, historic spellings, copies and corrections."""
from v3.b23 import checks as C
from v3.b23 import dnhdd as D
from v3.b23 import fixtures as F
from v3.b23.common import digest
from v3.b23.tests.base import B23Case

D16 = "36fa7ce5175e211f168432d2b7c31e19d774701bed5a5b26b55f65cdf83b545b"
D17 = "b0daa5fa9e964d74602d4e1cbadd5835026bf032588b8b617c7c8e2a78c56e56"
D18 = "b9cb59ccb751a23d49d0860820a6b19483614055ef5a7f1abe33d6131ecc3bbc"
D19 = "d2a41bc6108f228f515ca5b7597651ca6c3a526255bb30ec4e5a45369eb4324f"
D20 = "2ddbb37ce2885839fda0747ac149b00f75de626c786b83792226c93e53c579c1"
DG4 = "196dceed879cf63bf426327728533a6356da07ca65d7f19ba0b754e35dc4cfdb"


def run_16(dd_sign_in=False):
    return D.access_outcomes(F.DNH_TARGETS, F.dnh_checks(dd_sign_in))


def run_17(pre_merger=False):
    return D.works_tenders(F.ut_notices(pre_merger), F.ALIASES)


def run_18(admin_heading=False):
    return D.civic_trace(F.SMC_SOURCES, F.ut_copies(admin_heading), F.REGISTRY)


def run_19(diu_gets_daman=False):
    return D.district_split(F.DD_HOST, ["Daman", "Diu"], F.dd_responses(diu_gets_daman))


SLV_CORRECTION = dict(F.LEGACY_CORRECTION, id="SYN-SLV-CORR-5", office="DNHDD-PWD-DIV-SLV")


def run_20(shared=False, correction=None):
    return D.legacy_correction(correction or F.LEGACY_CORRECTION, F.alias_sets(shared), F.procurements())


def run_g4():
    return C.group4()


class TestB23_16(B23Case):
    """B23.16 Board, archive and each old bidding host get their own dated result; one redirect changes one."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual({k: v["outcome"] for k, v in out.items()},
                         {"legacy-dd": "listing", "legacy-dnh": "redirected-to-board.dnhdd.invalid",
                          "ut-archive": "listing", "ut-board": "listing"})
        self.assertEqual(out["legacy-dnh"]["redirects"], ["https://bids.dnh-legacy.invalid/"])
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(dd_sign_in=True)
        self.assertEqual(out["legacy-dd"]["outcome"], "sign-in-required")
        self.assertEqual(out["legacy-dd"]["redirects"], ["https://bids.dd-legacy.invalid/tenders"])
        self.assertEqual(out["legacy-dd"]["final_url"], "https://bids.dd-legacy.invalid/login")
        for target in ("ut-board", "ut-archive", "legacy-dnh"):
            self.assertEqual(out[target], original[target])
        self.assertEqual(len(out), 4)
        err = self.rejected(D.access_outcomes, F.DNH_TARGETS, F.dnh_checks()[:3])
        self.assertEqual((err.reason, err.detail), ("missing-target-check", {"targets": ["legacy-dd"]}))

    def test_a_replay(self):
        again = self.assert_replay("b23-16", run_16, D16,
                                   between=lambda: run_16(dd_sign_in=True))
        self.assertEqual(len(again), 4)


class TestB23_17(B23Case):
    """B23.17 A UT works tender keeps its division and historic spelling without creating another territory."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out["territories"], ["DNHDD"])
        self.assertEqual([(t["division"], t["district"], t["original_spelling"]) for t in out["tenders"]],
                         [("DNHDD-PWD-DIV-SLV", "DNHDD-D-DNH", "Dadra and Nagar Haveli"),
                          ("DNHDD-PWD-DIV-DMN", "DNHDD-D-DMN", "Daman")])
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(pre_merger=True)
        self.assertEqual(out["territories"], ["DNHDD"])
        first = out["tenders"][0]
        self.assertEqual((first["division"], first["district"], first["territory"], first["original_spelling"]),
                         ("DNHDD-PWD-DIV-SLV", "DNHDD-D-DNH", "DNHDD", "U.T. of Dadra & Nagar Haveli"))
        self.assertEqual(out["tenders"][1], original["tenders"][1])
        old = dict(F.ut_notices(True)[0], date="2019-06-01")
        self.assertEqual(D.works_tenders([old], F.ALIASES)["territories"], ["UT-DNH-PRE2020"])
        odd = [dict(F.ut_notices()[0], district_text="Damao")]
        err = self.rejected(D.works_tenders, odd, F.ALIASES)
        self.assertEqual((err.reason, err.detail["text"]), ("unknown-district-alias", "Damao"))
        twice = F.ALIASES + [dict(F.ALIASES[1], district="DNHDD-D-DIU")]
        err = self.rejected(D.works_tenders, F.ut_notices(), twice)
        self.assertEqual((err.reason, err.detail["text"]), ("ambiguous-district-alias", "Daman"))

    def test_a_replay(self):
        again = self.assert_replay("b23-17", run_17, D17,
                                   between=lambda: run_17(pre_merger=True))
        self.assertEqual(again["territories"], ["DNHDD"])


class TestB23_18(B23Case):
    """B23.18 A territory register copy of a Silvassa notice stays traced to the signed council original."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual([(r["status"], r["buyer"], r["heading_mentions"]) for r in out],
                         [("traced", "DNHDD-SMC", []), ("traced", "DNHDD-DMC", [])])
        self.assertEqual([e["kind"] for e in out[0]["events"]], ["municipal-source", "ut-copy"])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(admin_heading=True)
        self.assertEqual((out[0]["status"], out[0]["buyer"]), ("traced", "DNHDD-SMC"))
        self.assertEqual(out[0]["heading_mentions"], ["DNHDD-ADMIN"])
        self.assertEqual(out[0]["events"], original[0]["events"])
        self.assertEqual(out[1], original[1])
        orphan = [dict(F.ut_copies(True)[0], ref="SMC/ENG/2026-27/99")]
        row = D.civic_trace(F.SMC_SOURCES, orphan, F.REGISTRY)[0]
        self.assertEqual((row["status"], row["buyer"], len(row["events"])), ("untraced", None, 1))

    def test_a_replay(self):
        again = self.assert_replay("b23-18", run_18, D18,
                                   between=lambda: run_18(admin_heading=True))
        self.assertEqual(again[0]["buyer"], "DNHDD-SMC")


class TestB23_19(B23Case):
    """B23.19 Daman and Diu each need their own district outcome on the shared bidding host."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual({k: (v["outcome"], len(v["verified"])) for k, v in out.items()},
                         {"Daman": ("verified", 2), "Diu": ("verified", 1)})
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(diu_gets_daman=True)
        self.assertEqual((out["Diu"]["outcome"], out["Diu"]["verified"]), ("wrong-district", []))
        self.assertEqual(out["Diu"]["foreign"], ["SYN-DD-DMN-2026-031", "SYN-DD-DMN-2026-033"])
        self.assertEqual(out["Daman"], original["Daman"])
        empty = D.district_split(F.DD_HOST, ["Diu"], {})
        self.assertEqual(empty["Diu"]["outcome"], "empty")

    def test_a_replay(self):
        again = self.assert_replay("b23-19", run_19, D19,
                                   between=lambda: run_19(diu_gets_daman=True))
        self.assertEqual(again["Diu"]["outcome"], "verified")


class TestB23_20(B23Case):
    """B23.20 An old-number correction lands only inside the office that issued it, never on a namesake elsewhere."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual(out["changed"], ["PROC-DMN-0014"])
        self.assertEqual(out["procurements"]["PROC-DMN-0014"]["fields"]["bid_due"], "2026-12-02T15:00:00+05:30")
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        before = F.procurements()
        out = run_20(shared=True)
        self.assertEqual(out["changed"], ["PROC-DMN-0014"])
        self.assertEqual(out["procurements"]["PROC-SLV-0014"], before["PROC-SLV-0014"])
        self.assertEqual(out["procurements"]["PROC-SLV-0009"], before["PROC-SLV-0009"])
        slv = run_20(shared=True, correction=SLV_CORRECTION)
        self.assertEqual(slv["changed"], ["PROC-SLV-0014"])
        self.assertEqual(slv["procurements"]["PROC-DMN-0014"], before["PROC-DMN-0014"])
        sets = F.alias_sets(True)
        sets["DNHDD-PWD-DIV-DMN"].append(dict(sets["DNHDD-PWD-DIV-DMN"][0], target="PROC-DMN-0099"))
        err = self.rejected(D.legacy_correction, F.LEGACY_CORRECTION, sets, F.procurements())
        self.assertEqual(err.reason, "ambiguous-legacy-reference")

    def test_a_replay(self):
        again = self.assert_replay("b23-20", run_20, D20,
                                   between=lambda: run_20(shared=True, correction=SLV_CORRECTION))
        self.assertEqual(again["changed"], ["PROC-DMN-0014"])


class TestGroupB23_4(B23Case):
    """B23-4 Historic district names across all five controls never become additional union territories."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual(out["territories"], ["DNHDD"])
        self.assertEqual(out["districts"], ["DNHDD-D-DIU", "DNHDD-D-DMN", "DNHDD-D-DNH"])
        self.assertEqual(out["spellings"], ["U.T. of Dadra & Nagar Haveli", "Daman", "Diu", "Silvassa",
                                            "DADRA AND NAGAR HAVELI"])
        self.assertEqual((out["access"], out["civic_buyers"], out["changed"]),
                         (4, ["DNHDD-SMC", "DNHDD-DMC"], ["PROC-DMN-0014"]))
        self.assertEqual(out["jurisdictions"], ["DNHDD", "GJ", "MH", "RJ"])
        self.assertEqual(len(out["ut_samples"]), 2)
        err = self.rejected(C.group4, extra=[("SYN-DNHDD-N6", "U.T. of Daman & Diu", "DNHDD-PWD-DIV-DMN")])
        self.assertEqual((err.reason, err.detail["text"]), ("unknown-district-alias", "U.T. of Daman & Diu"))
        self.assert_group_replay("B23-4", run_g4, DG4)
