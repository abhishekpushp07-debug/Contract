"""R31 group 5 (packet reconciliation): A, B and A-prime runs on synthetic packets and listings."""
import copy
import tempfile
import unittest
from pathlib import Path

from v3.r31 import fixtures as F
from v3.r31 import grants as G
from v3.r31 import reconcile as P
from v3.r31 import retrieval as R
from v3.r31.core import digest, sha

REFERENCES = [{"lot": "L1", "clause": "4.2", "ref": "ANX-B"}, {"lot": "L1", "clause": "6.1", "ref": "DRG-2"},
              {"lot": "L2", "clause": "6.1", "ref": "DRG-2"}]
LISTED = [{"lot": "L1", "ref": "ANX-B"}, {"lot": "L1", "ref": "DRG-2"}, {"lot": "L2", "ref": "DRG-2"},
          {"lot": "L2", "ref": "BOQ-2"}]


class TestR31_21(unittest.TestCase):
    """R31.21 A referenced drawing missing from its lot's listing blocks a complete packet."""

    def test_a_original(self):
        got = P.reconcile(REFERENCES, LISTED)
        self.assertEqual(got["packet"], "complete")
        self.assertEqual({k: v["missing"] for k, v in got["lots"].items()}, {"L1": [], "L2": []})

    def test_b_changed(self):
        base = P.reconcile(REFERENCES, LISTED)
        got = P.reconcile(REFERENCES, [f for f in LISTED if (f["lot"], f["ref"]) != ("L1", "DRG-2")])
        self.assertEqual((got["packet"], got["lots"]["L1"]["status"], got["lots"]["L1"]["missing"]),
                         ("incomplete", "incomplete", ["DRG-2"]))
        self.assertEqual(got["lots"]["L2"], base["lots"]["L2"])

    def test_a_replay(self):
        first = P.reconcile(REFERENCES, LISTED)
        P.reconcile(REFERENCES, LISTED[1:])
        self.assertEqual(digest(P.reconcile(REFERENCES, LISTED)), digest(first))


ISSUER = "Synthetic Works Office"
WITHDRAWN = {"ANX-2": {"issuer": ISSUER, "citation": "Corrigendum 1, para 2 (synthetic)"},
             "ANX-3": {"issuer": ISSUER, "citation": "Corrigendum 1, para 3 (synthetic)"}}


class TestR31_22(unittest.TestCase):
    """R31.22 A cited withdrawal stays separate from unexplained omissions."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def run_log(self, name, withdrawals):
        log = P.AbsenceLog(Path(self.tmp.name) / name)
        for item in ("ANX-2", "ANX-3", "ANX-5"):
            log.observe_absent(item, "2026-12-14T10:00:00Z", withdrawals.get(item))
        return log

    def test_a_original(self):
        log = self.run_log("a.jsonl", WITHDRAWN)
        self.assertEqual(log.summary(), {"withdrawn": {"ANX-2": "Corrigendum 1, para 2 (synthetic)",
                                                       "ANX-3": "Corrigendum 1, para 3 (synthetic)"},
                                         "missing": ["ANX-5"]})

    def test_b_changed(self):
        base = self.run_log("a.jsonl", WITHDRAWN).events()
        uncited = copy.deepcopy(WITHDRAWN)
        del uncited["ANX-2"]["citation"]
        log = self.run_log("b.jsonl", uncited)
        self.assertEqual(log.summary(), {"withdrawn": {"ANX-3": "Corrigendum 1, para 3 (synthetic)"},
                                         "missing": ["ANX-2", "ANX-5"]})
        anx2 = log.events()[0]
        self.assertEqual((anx2["event"], anx2["status"], anx2["uncited_withdrawal_claim"]),
                         ("missing", "pending_evidence", True))
        self.assertEqual(log.events()[1], base[1])

    def test_a_replay(self):
        first = self.run_log("a.jsonl", WITHDRAWN)
        self.run_log("b.jsonl", {})
        again = self.run_log("a.jsonl", WITHDRAWN)
        self.assertEqual(len(again.events()), 3)
        self.assertEqual(digest(again.summary()), digest(first.summary()))


class TestR31_23(unittest.TestCase):
    """R31.23 Byte-identical files under two names keep both references and create no revision."""

    SITE, CULVERT, CULVERT2 = F.drawing("Site plan"), F.drawing("Culvert section"), F.drawing("Culvert section r2")
    DOC_OF = {"site-plan.pdf": "DRG-1", "site-plan-copy.pdf": "DRG-1", "culvert.pdf": "DRG-2",
              "culvert-r2.pdf": "DRG-2"}

    def members(self, copy_too=False):
        items = [("site-plan.pdf", self.SITE), ("culvert.pdf", self.CULVERT), ("culvert-r2.pdf", self.CULVERT2)]
        if copy_too:
            items.append(("site-plan-copy.pdf", self.SITE))
        return P.document_history(F.packet_zip(items), self.DOC_OF)

    def test_a_original(self):
        got = self.members()
        self.assertEqual(got["history"]["DRG-1"], [{"revision": 1, "sha256": sha(self.SITE),
                                                    "aliases": ["site-plan.pdf"]}])
        self.assertEqual([r["aliases"] for r in got["history"]["DRG-2"]], [["culvert.pdf"], ["culvert-r2.pdf"]])

    def test_b_changed(self):
        base = self.members()
        got = self.members(copy_too=True)
        self.assertEqual(got["history"]["DRG-1"], [{"revision": 1, "sha256": sha(self.SITE),
                                                    "aliases": ["site-plan.pdf", "site-plan-copy.pdf"]}])
        self.assertEqual([r["name"] for r in got["references"] if r["doc"] == "DRG-1"],
                         ["site-plan.pdf", "site-plan-copy.pdf"])
        self.assertEqual(got["history"]["DRG-2"], base["history"]["DRG-2"])

    def test_a_replay(self):
        first = self.members()
        self.members(copy_too=True)
        again = self.members()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["references"]), 3)


class TestR31_24(unittest.TestCase):
    """R31.24 A policy-restricted drawing and an interrupted spreadsheet report distinct stage and reason."""

    FILES = ["DRG-3", "BOQ-1", "NIT-1"]
    PATHS = {"DRG-3": "/docs/n1/l1/drg-03.pdf", "BOQ-1": "/docs/n1/l1/boq.xlsx", "NIT-1": "/docs/n1/l1/nit.pdf"}
    BODIES = {"BOQ-1": F.rate_schedule(), "NIT-1": F.nit_combined()}

    def decisions(self):
        rules = [G.rule("drg3-hold", "retrieve", self.PATHS["DRG-3"], "deny"),
                 G.rule("boq1", "retrieve", self.PATHS["BOQ-1"]), G.rule("nit1", "retrieve", self.PATHS["NIT-1"])]
        return G.decide(rules, [G.resource(f, p) for f, p in self.PATHS.items()],
                        [(f, "retrieve") for f in self.FILES])

    def run_packet(self, interrupt=None):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "s").mkdir()
            Path(root, "t").mkdir()
            transfers = {}
            for fid, body in self.BODIES.items():
                response = {"status": 200, "headers": {"content-length": str(len(body))},
                            "chunks": [body[:300]] if fid == interrupt else [body[:300], body[300:]],
                            "closed": "reset" if fid == interrupt else "clean"}
                transfers[fid] = R.stage_and_store(fid, response, Path(root, "s"), Path(root, "t"))
            return P.packet_outcomes(self.FILES, self.decisions(), transfers)

    def test_a_original(self):
        got = self.run_packet()
        self.assertEqual(P.render(got), ["DRG-3: failed at policy (policy_prohibited)", "BOQ-1: stored",
                                         "NIT-1: stored"])

    def test_b_changed(self):
        base = self.run_packet()
        got = self.run_packet(interrupt="BOQ-1")
        self.assertEqual(got[1], {"file": "BOQ-1", "stage": "transfer", "reason": "transfer_stream_interrupted"})
        self.assertEqual(got[0], base[0])
        self.assertEqual(got[2], base[2])
        self.assertNotEqual(got[0]["reason"], got[1]["reason"])
        self.assertEqual(P.render(got)[:2], ["DRG-3: failed at policy (policy_prohibited)",
                                             "BOQ-1: failed at transfer (transfer_stream_interrupted)"])

    def test_a_replay(self):
        first = self.run_packet()
        self.run_packet(interrupt="BOQ-1")
        again = self.run_packet()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again), 3)


class TestR31_25(unittest.TestCase):
    """R31.25 Three verified of five declared leave two outstanding however rows repeat."""

    DECLARED = ["NIT-1", "BOQ-1", "DRG-1", "ANX-1", "ANX-2"]
    ROWS = [{"id": "NIT-1", "verified": True}, {"id": "BOQ-1", "verified": True}, {"id": "DRG-1", "verified": True},
            {"id": "ANX-1", "verified": False}, {"id": "XTRA-9", "verified": True}]

    def test_a_original(self):
        got = P.availability(self.DECLARED, self.ROWS)
        self.assertEqual((got["declared"], got["available"], got["outstanding"], got["complete"]),
                         (5, 3, ["ANX-1", "ANX-2"], False))

    def test_b_changed(self):
        base = P.availability(self.DECLARED, self.ROWS)
        got = P.availability(self.DECLARED, self.ROWS + [{"id": "DRG-1", "verified": True}])
        self.assertEqual((got["available"], got["outstanding"], got["complete"]), (3, ["ANX-1", "ANX-2"], False))
        self.assertEqual(got["available_ids"], base["available_ids"])

    def test_a_replay(self):
        first = P.availability(self.DECLARED, self.ROWS)
        P.availability(self.DECLARED, self.ROWS * 2)
        self.assertEqual(digest(P.availability(self.DECLARED, self.ROWS)), digest(first))


class TestGroupR31_5(unittest.TestCase):
    """R31-5 A referenced annexure absent from the listing prevents a complete-pack label."""

    REFS = [{"lot": "L1", "clause": "4.2", "ref": "ANX-B"}, {"lot": "L1", "clause": "9", "ref": "ANX-4"}]
    LISTED = [{"lot": "L1", "ref": "ANX-B"}, {"lot": "L1", "ref": "NIT-1"}]
    ROWS = [{"id": "ANX-B", "verified": True}, {"id": "NIT-1", "verified": True}]

    def scenario(self, listed, rows):
        reconciled = P.reconcile(self.REFS, listed)
        return P.pack_label(reconciled, P.availability([f["ref"] for f in listed], rows))

    def test_group(self):
        got = self.scenario(self.LISTED, self.ROWS)
        self.assertEqual(got, {"label": "incomplete", "missing_references": [["L1", "ANX-4"]], "outstanding": []})
        whole = self.scenario(self.LISTED + [{"lot": "L1", "ref": "ANX-4"}], self.ROWS + [{"id": "ANX-4", "verified": True}])
        self.assertEqual(whole["label"], "complete")
        self.assertEqual(digest(self.scenario(self.LISTED, self.ROWS)), digest(got))


if __name__ == "__main__":
    unittest.main()
