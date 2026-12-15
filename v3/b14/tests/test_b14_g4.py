"""B14 group 4 (changes to terms): A, B and A-prime runs on synthetic MP07, MP05, MP08, MP11 and round events."""
from copy import deepcopy

from v3.b14 import fixtures as F
from v3.b14 import terms as T
from v3.b14.common import canon, digest
from v3.b14.tests.base import B14Case

D16 = "3ce854e4bc77a166eaf0839f044998ab8d2a049abebbbef51a4ec89801159577"
D17 = "db858f45959787499866d1bab51d49235b5d08593aae8d8b299431d5446befcb"
D18 = "3ce11bb919516ce09a5ac6da5767350613fd641db81351c3035d4f3fb987c16a"
D19 = "2e71b408b03082b8039455db5563fdef3402919874d8c3cd4432baf835c5223b"
D20 = "c25c952be8a3f45579389a144f2914fdeaf430a18eb00a9d65c900ebc0243bb1"
DG4 = "772a9d5af253b3e0c454f169b65f159916139d57aed965b89e612c67fbf76aab"
NEW_DEPOSIT = "Earnest money deposit Rs 1,00,000 by demand draft or bank guarantee"
ALT_DEPOSIT = "Security deposit 3 percent of order value by bank guarantee"


def run_16(deposit=NEW_DEPOSIT):
    return T.link_correction(F.EOI, F.correction(deposit))


def run_17(cs_in_corrigendum=False):
    return T.doc_substance(F.mp05_attachments(cs_in_corrigendum))


def run_18(second=False, **kw):
    return T.version_extensions(F.tourism_extensions(second, **kw))


def run_19(drop_cctv_ref=False):
    return T.match_revisions(F.ELECTION_ORIGINALS, F.election_revisions(drop_cctv_ref))


def run_20(reissue_lot=False, extra=()):
    return T.round_history(F.round_events(reissue_lot) + list(extra))


def run_g4(fields=("closing", "19(i)"), register=None):
    start = register or {"terms": {}, "events": []}
    return T.apply_event(start, F.EOI, F.correction(), list(fields), "2026-06-20T11:00")


class TestB14_16(B14Case):
    """B14.16 The 9 Jul deadline and the clause 19(i) change both stay on the 20 May EOI reference."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual(out["revisions"], [
            {"field": "closing", "from": "2026-06-10T15:00", "to": "2026-07-09T15:00", "page": 1},
            {"field": "clause 19(i)", "from": "Earnest money deposit Rs 2,00,000 by demand draft",
             "to": NEW_DEPOSIT, "page": 1}])
        self.assertEqual((out["ref"], out["eoi_date"], out["visual_check"]), (F.EOI_REF, "2026-05-20", "pending"))
        self.assertEqual(out["original"]["closing"], "2026-06-10T15:00")
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        eoi_bytes = canon(F.EOI)
        out = run_16(deposit=ALT_DEPOSIT)
        self.assertEqual(out["current"]["closing"], "2026-07-09T15:00")
        self.assertEqual(out["current"]["clauses"]["19(i)"], ALT_DEPOSIT)
        self.assertEqual(out["revisions"][0], original["revisions"][0])
        self.assertEqual(out["current"]["clauses"]["12"], original["current"]["clauses"]["12"])
        self.assertEqual(out["original"], original["original"])
        self.assertEqual(canon(F.EOI), eoi_bytes)
        err = self.rejected(T.link_correction, F.EOI, F.correction(cited_date="21.05.2026"))
        self.assertEqual(err.reason, "date-mismatch")
        err = self.rejected(T.link_correction, F.EOI, F.correction(cited_ref="SYN-MPPGCL/SGTPS/EOI/2026/06"))
        self.assertEqual(err.reason, "reference-mismatch")

    def test_a_replay(self):
        again = self.assert_replay("b14-16", run_16, D16)
        self.assertEqual(len(again["revisions"]), 2)


class TestB14_17(B14Case):
    """B14.17 T-874 final status, T-938 clarification and T-902 comparative statement are typed by substance."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out["tenders"]["T-874"], [{"file": "T874-status.pdf", "type": "final-status",
                                                    "section": "Latest Updates"}])
        self.assertEqual([d["type"] for d in out["tenders"]["T-938"]], ["clarification", "corrigendum"])
        self.assertEqual(out["tenders"]["T-902"][0]["type"], "comparative-statement")
        self.assertEqual(out["counts"], {"clarification": 1, "comparative-statement": 1, "corrigendum": 1,
                                         "final-status": 1})
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(cs_in_corrigendum=True)
        self.assertEqual(out["tenders"]["T-902"], [{"file": "T902-cs.pdf", "type": "comparative-statement",
                                                    "section": "Latest Corrigendum"}])
        self.assertEqual(out["counts"], original["counts"])
        self.assertEqual(out["tenders"]["T-874"], original["tenders"]["T-874"])
        self.assertEqual(out["tenders"]["T-938"], original["tenders"]["T-938"])

    def test_a_replay(self):
        again = self.assert_replay("b14-17", run_17, D17)
        self.assertEqual(again["tenders"]["T-874"][0]["type"], "final-status")


class TestB14_18(B14Case):
    """B14.18 Two digital media extensions under one title are both retained; latest only after signed order agrees."""

    def test_a_original(self):
        out = run_18()
        dm = out[F.DM_TITLE]
        self.assertEqual((dm["retained"], dm["state"], dm["uploads"]), (1, "verified", ["MP08-EXT-01"]))
        self.assertEqual(dm["versions"][dm["latest"]]["sequence"], 1)
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(second=True)
        dm = out[F.DM_TITLE]
        self.assertEqual((dm["retained"], dm["state"]), (2, "verified"))
        self.assertEqual(dm["versions"][dm["latest"]]["upload"], "MP08-EXT-02")
        self.assertEqual(sorted(v["upload"] for v in dm["versions"].values()), ["MP08-EXT-01", "MP08-EXT-02"])
        training = "Extension of date - RFP for training partner"
        self.assertEqual(out[training], original[training])
        unsigned = run_18(second=True, second_signed="Revised schedule (unsigned scan)")[F.DM_TITLE]
        self.assertEqual((unsigned["retained"], unsigned["state"], unsigned["latest"]), (2, "pending-verification", None))
        backwards = run_18(second=True, second_signed="Extension No. 1 dated 19.10.2026 (signed)")[F.DM_TITLE]
        self.assertEqual((backwards["retained"], backwards["latest"]), (2, None))

    def test_a_replay(self):
        again = self.assert_replay("b14-18", run_18, D18)
        self.assertEqual(again[F.DM_TITLE]["retained"], 1)


class TestB14_19(B14Case):
    """B14.19 CCTV and flex revisions match July originals by printed reference and service, else stay provisional."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["MP11-SYN-2023-08-CCTV"], {"state": "matched", "original": "MP11-SYN-2023-07-CCTV",
                                                        "basis": "printed-ref+service"})
        self.assertEqual(out["MP11-SYN-2023-08-FLEX"]["original"], "MP11-SYN-2023-07-FLEX")
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(drop_cctv_ref=True)
        self.assertEqual(out["MP11-SYN-2023-08-CCTV"], {"state": "provisional", "original": None,
                                                        "reason": "no-printed-ref",
                                                        "candidates": ["MP11-SYN-2023-07-CCTV"]})
        self.assertEqual(out["MP11-SYN-2023-08-FLEX"], original["MP11-SYN-2023-08-FLEX"])
        crossed = F.election_revisions()
        crossed[1]["printed_ref"] = "ELEC/BPL/2023/118"
        flex = T.match_revisions(F.ELECTION_ORIGINALS, crossed)["MP11-SYN-2023-08-FLEX"]
        self.assertEqual((flex["state"], flex["reason"]), ("provisional", "service-mismatch"))

    def test_a_replay(self):
        again = self.assert_replay("b14-19", run_19, D19)
        self.assertEqual(again["MP11-SYN-2023-08-CCTV"]["state"], "matched")


class TestB14_20(B14Case):
    """B14.20 A cancellation closes the old call or lot; the reissue is linked and separately searchable."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual(out["calls"]["T-801/1"]["lots"], {"1": "awarded", "2": "cancelled"})
        self.assertEqual(out["calls"]["T-801/1"]["state"], "partly-cancelled")
        self.assertEqual(out["calls"]["T-810/1"]["state"], "closed-cancelled")
        self.assertEqual(out["links"], {"T-845/1": "T-810/1"})
        self.assertEqual(list(out["search"]), ["T-801", "T-810", "T-845"])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(reissue_lot=True)
        self.assertEqual(out["links"], {"T-845/1": "T-810/1", "T-866/1": "T-801/1/lot-2"})
        self.assertEqual(out["search"]["T-866"], ["T-866/1"])
        self.assertEqual(out["calls"]["T-866/1"]["state"], "open")
        for key in ("T-801/1", "T-810/1", "T-845/1"):
            self.assertEqual(out["calls"][key], original["calls"][key])
        late = {"id": "EV8", "date": "2026-10-05", "tender": "T-801", "call": 1, "lot": 2, "kind": "result",
                "outcome": "awarded"}
        self.assertEqual(self.rejected(run_20, extra=[late]).reason, "call-closed")
        open_lot = {"id": "EV9", "date": "2026-10-02", "tender": "T-867", "call": 1, "kind": "publish", "lots": [1],
                    "cites": {"tender": "T-845", "call": 1}}
        self.assertEqual(self.rejected(run_20, extra=[open_lot]).reason, "predecessor-open")

    def test_a_replay(self):
        again = self.assert_replay("b14-20", run_20, D20)
        self.assertEqual(again["links"], {"T-845/1": "T-810/1"})


class TestGroupB14_4(B14Case):
    """B14-4 The Birsinghpur correction updates closing and clause 19(i) in one event or not at all."""

    def test_group_scenario(self):
        out = run_g4()
        self.assertEqual(out["terms"][F.EOI_REF]["closing"], "2026-07-09T15:00")
        self.assertEqual(out["terms"][F.EOI_REF]["clauses"]["19(i)"], NEW_DEPOSIT)
        self.assertEqual(out["events"], [{"correction": "MP07-SYN-P1", "fields": ["closing", "clause 19(i)"]}])
        self.assertEqual(out["probe"], {"at": "2026-06-20T11:00", "open": True, "security": NEW_DEPOSIT})
        empty = {"terms": {}, "events": []}
        before = canon(empty)
        err = self.rejected(T.apply_event, empty, F.EOI, F.correction(), ["closing"], "2026-06-20T11:00")
        self.assertEqual((err.reason, err.detail["missing"]), ("partial-event", ["19(i)"]))
        self.assertEqual(canon(empty), before)
        self.assertEqual(run_g4(register=deepcopy(out)), out)
        sibling = {"closing": "2026-08-01T15:00", "clauses": {"19(i)": "SYN other deposit"}}
        seeded = {"terms": {"SYN/OTHER/REF": deepcopy(sibling)}, "events": []}
        first = run_g4(register=seeded)
        self.assertEqual(canon(first["terms"]["SYN/OTHER/REF"]), canon(sibling))
        self.assertEqual(first["terms"][F.EOI_REF], out["terms"][F.EOI_REF])
        again = run_g4(register=deepcopy(first))
        self.assertEqual(canon(again["terms"]["SYN/OTHER/REF"]), canon(sibling))
        self.assertEqual(again, first)
        self.assert_replay("b14-g4", run_g4, DG4)
