"""B21 group 1 (Punjab): A, B and A-prime runs on synthetic irrigation, mandi, civic and corrigendum records."""
from v3.b21 import checks as C
from v3.b21 import fixtures as F
from v3.b21 import punjab as B
from v3.b21.common import digest
from v3.b21.tests.base import B21Case

D01 = "81a02384a3bfef91ef8e5582745ad908b73aa2dc3e22fe2b80fd124868667e06"
D02 = "752e3aae10a5fc93558220e1e5d4f66b0b27e31066641d1b65825c6feab579f9"
D03 = "f4b10477571ccaca161a9ac4702f320435aeec52f16e2ff90816c247b5df2569"
D04 = "8b641a180bc05a6436b87808216960aeb128a3b51563b80aa82df9aee3645d9b"
D05 = "692d0d07dac3dce485686de0cdf1c94d7baae14465d11836e3d64d35bd7173a2"
DG1 = "84671749fb5494d8066878365c535f7ab87e07e81c02ac4028bc9b411ee592f3"


def run_01(outside=False):
    return B.service_qualifies(F.PB_REFS, F.pb_results(outside), F.AUDIT_WINDOW)


def run_02(town="Faridkot"):
    return B.irrigation_example(F.irrigation_invitation(town), F.DIVISIONS, F.CANALS, F.PB_PLACES)


def run_03(banner=False):
    return [B.mandi_buyer(F.MANDI_NOTICE, F.mandi_postings(banner), F.REGISTRY, F.HOSTS),
            B.mandi_buyer(F.AGRI_NOTICE, F.AGRI_POSTINGS, F.REGISTRY, F.HOSTS)]


def run_04(repost=False):
    return B.civic_register(F.civic_postings(repost), F.REGISTRY, F.HOSTS)


def run_05(renamed=False):
    return [B.corrigendum_link(c, F.PB_ORIGINALS, F.REGISTRY) for c in F.corrigenda(renamed)]


def run_g1():
    return C.group1()


class TestB21_01(B21Case):
    """B21.01 An independently frozen irrigation reference must match a dated in-window Punjab entry."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual([(r["ref"], r["status"], r["result"]) for r in out["references"]],
                         [("SYN-PB-IRR-R1", "matched-in-window", "SYN-PBEP-2026-118204"),
                          ("SYN-PB-IRR-R2", "matched-in-window", "SYN-PBEP-2026-118377")])
        self.assertTrue(out["qualifies"])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(outside=True)
        first = out["references"][0]
        self.assertEqual((first["status"], first["result"], first["outside"]),
                         ("match-outside-window", None, ["SYN-PBEP-2026-097512@2026-10-02"]))
        self.assertFalse(out["qualifies"])
        self.assertEqual(out["references"][1], original["references"][1])
        late = [dict(F.PB_REFS[0], frozen_at=F.t("11-20")), F.PB_REFS[1]]
        err = self.rejected(B.service_qualifies, late, F.pb_results(), F.AUDIT_WINDOW)
        self.assertEqual((err.reason, err.detail["result"]), ("reference-not-frozen-first", "SYN-PBEP-2026-118204"))
        missing = B.service_qualifies(F.PB_REFS, F.pb_results()[1:], F.AUDIT_WINDOW)
        self.assertEqual((missing["references"][0]["status"], missing["qualifies"]), ("no-match", False))

    def test_a_replay(self):
        run_01(outside=True)
        again = self.assert_replay("b21-01", run_01, D01)
        self.assertTrue(again["qualifies"])


class TestB21_02(B21Case):
    """B21.02 Canal reach and signing division decide the example even when the office sits outside the reach."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual((out["canal"], out["reach"], out["division"]),
                         ("Synthetic Abohar Branch", {"from_rd": 98000, "to_rd": 131500}, "PB-WRD-DIV-SIRHIND"))
        self.assertEqual(out["worksite_districts"], ["PB-D-FDK", "PB-D-MOG"])
        self.assertEqual((out["office_district"], out["office_in_reach"]), ("PB-D-FDK", True))
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(town="Patiala")
        self.assertEqual((out["office_place"], out["office_district"], out["office_in_reach"]),
                         ("Patiala", "PB-D-PTA", False))
        for field in ("canal", "reach", "division", "worksite_districts"):
            self.assertEqual(out[field], original[field])
        wrong = dict(F.irrigation_invitation(), division="Synthetic Bist Doab Canal Division")
        err = self.rejected(B.irrigation_example, wrong, F.DIVISIONS, F.CANALS, F.PB_PLACES)
        self.assertEqual((err.reason, err.detail["signed"]), ("division-mismatch", ["PB-WRD-DIV-SIRHIND"]))

    def test_a_replay(self):
        run_02(town="Patiala")
        again = self.assert_replay("b21-02", run_02, D02)
        self.assertTrue(again["office_in_reach"])


class TestB21_03(B21Case):
    """B21.03 Agriculture republication or banner never displaces the board named in the clause."""

    def test_a_original(self):
        mandi, agri = run_03()
        self.assertEqual((mandi["buyer"], mandi["buyer_kind"]), ("PB-MANDI-BOARD", "market-board"))
        self.assertEqual((mandi["publishers"], mandi["additional_publishers"], mandi["banner_mentions"]),
                         (["PB-AGRI-DEPT", "PB-MANDI-BOARD"], ["PB-AGRI-DEPT"], []))
        self.assertEqual(agri["buyer"], "PB-AGRI-DEPT")
        self.assertEqual(digest(run_03()), D03)

    def test_b_changed(self):
        original = run_03()
        mandi, agri = run_03(banner=True)
        self.assertEqual(mandi["buyer"], "PB-MANDI-BOARD")
        self.assertEqual(mandi["banner_mentions"], ["PB-AGRI-DEPT"])
        self.assertEqual(mandi["postings"][1]["banner"], ["PB-AGRI-DEPT"])
        self.assertEqual(mandi["publishers"], original[0]["publishers"])
        self.assertEqual(agri, original[1])
        both = dict(F.MANDI_NOTICE, contract_clause=F.MANDI_NOTICE["contract_clause"] + " " + F.AGRI_NOTICE["contract_clause"])
        err = self.rejected(B.mandi_buyer, both, F.mandi_postings(), F.REGISTRY, F.HOSTS)
        self.assertEqual((err.reason, err.detail["found"]), ("contract-clause-buyer-unresolved",
                                                             ["PB-AGRI-DEPT", "PB-MANDI-BOARD"]))

    def test_a_replay(self):
        run_03(banner=True)
        again = self.assert_replay("b21-03", run_03, D03)
        self.assertEqual(again[0]["banner_mentions"], [])


class TestB21_04(B21Case):
    """B21.04 A district civic register counts municipal originals and district copies separately."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["counts"], {"PB-D-LDH": {"original": 3, "copy": 1}, "PB-D-PTA": {"original": 1, "copy": 0}})
        self.assertEqual([(p["posting"], p["tag"]) for p in out["postings"] if p["district"] == "PB-D-LDH"],
                         [("SYN-LDH-P1", "original"), ("SYN-LDH-P2", "original"), ("SYN-LDH-P3", "copy"),
                          ("SYN-LDH-P4", "original")])
        self.assertEqual(out["invitations"], 5)
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(repost=True)
        self.assertEqual(out["counts"]["PB-D-LDH"], {"original": 3, "copy": 2})
        self.assertEqual(out["counts"]["PB-D-PTA"], original["counts"]["PB-D-PTA"])
        self.assertEqual(out["invitations"], 5)
        repost = next(p for p in out["postings"] if p["posting"] == "SYN-LDH-P5")
        self.assertEqual((repost["tag"], repost["signer"], repost["host_owner"], repost["same_as"]),
                         ("copy", "PB-MC-LDH", "PB-DA-LDH", "SYN-LDH-P1"))
        self.assertEqual([p for p in out["postings"] if p["posting"] != "SYN-LDH-P5"], original["postings"])
        unsigned = F.civic_postings() + [dict(F.civic_postings(True)[-1], signed_by="")]
        self.assertEqual(self.rejected(B.civic_register, unsigned, F.REGISTRY, F.HOSTS).reason, "unsigned-posting")

    def test_a_replay(self):
        run_04(repost=True)
        again = self.assert_replay("b21-04", run_04, D04)
        self.assertEqual(again["counts"]["PB-D-LDH"]["copy"], 1)


class TestB21_05(B21Case):
    """B21.05 A corrigendum resolves through its cited NIT, office and year, whatever the file is called."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual([(r["corrigendum"], r["office"], r["year"], r["original"]) for r in out],
                         [("SYN-PB-CORR-01", "PB-WRD-DIV-SIRHIND", 2026, "SYN-PB-COMP-0141"),
                          ("SYN-PB-CORR-02", "PB-WRD-DIV-BIST", 2026, "SYN-PB-COMP-0145")])
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(renamed=True)
        self.assertEqual((out[0]["file"], out[0]["original"], out[0]["status"]),
                         ("scan_000731.pdf", "SYN-PB-COMP-0141", "linked"))
        self.assertNotEqual(out[0]["file"], original[0]["file"])
        self.assertEqual(out[1], original[1])
        older = dict(F.corrigenda()[0], body=F.corrigenda()[0]["body"].replace("12.11.2026", "10.11.2025"))
        self.assertEqual(B.corrigendum_link(older, F.PB_ORIGINALS, F.REGISTRY)["original"], "SYN-PB-COMP-0098")
        bare = dict(F.corrigenda(True)[0], body="Corrigendum: last date extended to 02.12.2026.")
        self.assertEqual(self.rejected(B.corrigendum_link, bare, F.PB_ORIGINALS, F.REGISTRY).reason, "no-cited-nit")

    def test_a_replay(self):
        run_05(renamed=True)
        again = self.assert_replay("b21-05", run_05, D05)
        self.assertEqual(again[0]["file"], "corrigendum-nit-14-scd.pdf")


class TestGroupB21_1(B21Case):
    """B21-1 Banner, district copy and renamed corrigendum all keep the mandi notice with its board."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual(out["buyer"], "PB-MANDI-BOARD")
        self.assertEqual((out["publishers"], out["banner_mentions"]), (["PB-AGRI-DEPT", "PB-MANDI-BOARD"],
                                                                       ["PB-AGRI-DEPT"]))
        self.assertEqual(out["copy"], {"tag": "copy", "signer": "PB-MANDI-BOARD", "same_as": "SYN-MB-P1"})
        self.assertEqual(out["corrigendum"], {"original": "SYN-PB-MB-0031", "office": "PB-MANDI-BOARD"})
        self.assertEqual(out["service"]["SYN-PB-MB-R3"], "matched-in-window")
        self.assertEqual(out["canal_division"], "PB-WRD-DIV-SIRHIND")
        trial = F.AGRI_NOTICE["contract_clause"]
        self.assertEqual(C.group1(trial_clause=trial)["buyer"], "PB-AGRI-DEPT")
        self.assertEqual(C.refused(C.group1, trial_clause="Agreement signed for the works."),
                         "contract-clause-buyer-unresolved")
        self.assert_group_replay("B21-1", run_g1, DG1)
