"""R36 group 4 (revision order): A, B and A-prime runs on synthetic issuer-numbered amendments."""
import random
import tempfile
import unittest

from v3.r36 import fixtures as F
from v3.r36 import order as O
from v3.r36.core import PrivateRecord, Queue, Rejected, digest

SEED = 6  # fixed shuffle; with this order a naive input-order fold gives a different snapshot


def cor(cid, seq, issued, tender="TND-1"):
    return {"id": cid, "tender": tender, "seq": seq, "issued": issued}


class TestR36_16(unittest.TestCase):
    """R36.16 A correction observed two days after issue keeps both dates separately."""

    def run_ingest(self, observed):
        records = [O.ingest(cor("AM-1", 1, "10 December 2026"), observed, F.RULES),
                   O.ingest(cor("AM-2", 2, "12 December 2026 11:00"), "2026-12-12T09:00:00Z", F.RULES)]
        return records, O.ordered(records)

    def test_a_original(self):
        (first, second), order = self.run_ingest("2026-12-10T12:00:00Z")
        self.assertEqual(first["issued"], {"value": "2026-12-10", "precision": "day", "raw": "10 December 2026"})
        self.assertEqual((first["observed_at"], first["lag_days"]), ("2026-12-10T12:00:00Z", 0))
        self.assertEqual(second["issued"]["precision"], "minute")
        self.assertEqual(order, ["AM-1", "AM-2"])

    def test_b_changed(self):
        base, _ = self.run_ingest("2026-12-10T12:00:00Z")
        (first, second), order = self.run_ingest("2026-12-12T12:00:00Z")
        self.assertEqual(first["issued"], base[0]["issued"])
        self.assertEqual((first["observed_at"], first["lag_days"]), ("2026-12-12T12:00:00Z", 2))
        self.assertEqual(order, ["AM-1", "AM-2"])
        self.assertEqual(second, base[1])
        with self.assertRaises(Rejected) as refused:
            O.ingest(cor("AM-1", 1, "10 December 2026"), "2026-12-09T12:00:00Z", F.RULES)
        self.assertEqual(refused.exception.reason, "observed_before_issue")

    def test_a_replay(self):
        first = self.run_ingest("2026-12-10T12:00:00Z")
        self.run_ingest("2026-12-12T12:00:00Z")
        again = self.run_ingest("2026-12-10T12:00:00Z")
        self.assertEqual(digest(again), digest(first))


class TestR36_17(unittest.TestCase):
    """R36.17 The publisher's second amendment follows the first despite arriving in reverse order."""

    def run_arrivals(self, order):
        seq = O.Sequencer()
        items = {"AM-1": cor("AM-1", 1, "10 December 2026"), "AM-2": cor("AM-2", 2, "12 December 2026"),
                 "WR-1": cor("WR-1", 1, "11 December 2026", "TND-2")}
        releases = [(name, seq.receive(items[name]), seq.gaps("TND-1")) for name in order]
        return releases, seq

    def test_a_original(self):
        releases, seq = self.run_arrivals(["AM-1", "WR-1", "AM-2"])
        self.assertEqual(releases, [("AM-1", ["AM-1"], []), ("WR-1", ["WR-1"], []), ("AM-2", ["AM-2"], [])])
        self.assertEqual(seq.applied, {"TND-1": ["AM-1", "AM-2"], "TND-2": ["WR-1"]})

    def test_b_changed(self):
        releases, seq = self.run_arrivals(["AM-2", "WR-1", "AM-1"])
        self.assertEqual(releases, [("AM-2", [], [1]), ("WR-1", ["WR-1"], [1]), ("AM-1", ["AM-1", "AM-2"], [])])
        self.assertEqual(seq.applied["TND-1"], ["AM-1", "AM-2"])
        self.assertEqual(seq.applied["TND-2"], ["WR-1"])
        self.assertEqual(seq.receive(cor("AM-2", 2, "12 December 2026")), [])

    def test_a_replay(self):
        first = self.run_arrivals(["AM-1", "WR-1", "AM-2"])
        self.run_arrivals(["AM-2", "WR-1", "AM-1"])
        again = self.run_arrivals(["AM-1", "WR-1", "AM-2"])
        self.assertEqual(digest([again[0], again[1].applied]), digest([first[0], first[1].applied]))
        self.assertEqual(again[1].receive(cor("AM-1", 1, "10 December 2026")), [])


EXTENSIONS = {"EXT-1": {"id": "EXT-1", "tender": "TND-1", "clause": "Closing 15 December 2026 15:00"},
              "EXT-9": {"id": "EXT-9", "tender": "TND-2", "clause": "Closing 18 December 2026 17:00"}}


class TestR36_18(unittest.TestCase):
    """R36.18 A correction to an extension keeps a link to the superseded extension and both clause versions."""

    COR = {"id": "COR-2", "tender": "TND-1", "supersedes": "EXT-1", "clause": "Closing 21 December 2026 15:00"}

    def run_graph(self, correction):
        graph = [{"from": "COR-W", "to": "EXT-9", "tender": "TND-2", "superseded_clause": "x", "current_clause": "y"}]
        return O.supersede(correction, EXTENSIONS, graph), graph

    def test_a_original(self):
        edge, graph = self.run_graph(self.COR)
        self.assertEqual(edge, {"from": "COR-2", "to": "EXT-1", "tender": "TND-1",
                                "superseded_clause": "Closing 15 December 2026 15:00",
                                "current_clause": "Closing 21 December 2026 15:00"})
        self.assertEqual(len(graph), 2)

    def test_b_changed(self):
        graph = [{"from": "COR-W", "to": "EXT-9", "tender": "TND-2", "superseded_clause": "x", "current_clause": "y"}]
        before = digest([graph, EXTENSIONS])
        with self.assertRaises(Rejected) as refused:
            O.supersede(dict(self.COR, supersedes="EXT-9"), EXTENSIONS, graph)
        self.assertEqual((refused.exception.reason, refused.exception.detail["target"]),
                         ("supersedes_other_tender", "EXT-9"))
        self.assertEqual(digest([graph, EXTENSIONS]), before)

    def test_a_replay(self):
        first = self.run_graph(self.COR)
        with self.assertRaises(Rejected):
            self.run_graph(dict(self.COR, supersedes="EXT-9"))
        edge, graph = self.run_graph(self.COR)
        self.assertEqual(digest([edge, graph]), digest(first))
        O.supersede(self.COR, EXTENSIONS, graph)
        self.assertEqual(len(graph), 2)


class TestR36_19(unittest.TestCase):
    """R36.19 Contradictory official numbering and dates prevent automatic selection of the latest revision."""

    def run_orders(self, second_date):
        queue = Queue()
        mine = O.latest([cor("ORD-1", 1, "05 December 2026"), cor("ORD-2", 2, second_date)], F.RULES, queue)
        other = O.latest([cor("WR-1", 1, "01 December 2026", "TND-2"), cor("WR-2", 2, "03 December 2026", "TND-2")],
                         F.RULES, queue)
        return mine, other, queue

    def test_a_original(self):
        mine, other, queue = self.run_orders("08 December 2026")
        self.assertEqual((mine["latest"], mine["conflicts"], other["latest"]), ("ORD-2", [], "WR-2"))
        self.assertEqual(queue.items, [])

    def test_b_changed(self):
        mine, other, queue = self.run_orders("04 December 2026")
        self.assertEqual((mine["latest"], mine["conflicts"]), (None, [["ORD-1", "ORD-2"]]))
        self.assertEqual([(i["kind"], i["pair"], i["status"]) for i in queue.items],
                         [("order_conflict", ["ORD-1", "ORD-2"], "manual_review")])
        self.assertEqual(other, {"tender": "TND-2", "latest": "WR-2", "conflicts": []})

    def test_a_replay(self):
        first = self.run_orders("08 December 2026")
        self.run_orders("04 December 2026")
        again = self.run_orders("08 December 2026")
        self.assertEqual(digest([again[0], again[1], again[2].items]), digest([first[0], first[1], first[2].items]))


class TestR36_20(unittest.TestCase):
    """R36.20 Replaying retained issuer evidence reconstructs the same sequence of effective clauses."""

    def test_a_original(self):
        chain = O.effective_chain(F.amendments())
        self.assertEqual([c["id"] for c in chain], ["AM-1", "AM-2", "AM-3"])
        self.assertEqual(chain[-1]["effective"], {"closing": "21 December 2026 15:00", "security": "300000"})

    def test_b_changed(self):
        base = O.effective_chain(F.amendments())
        records = F.amendments()
        random.Random(SEED).shuffle(records)
        kept = digest(records)
        self.assertEqual([r["id"] for r in records], ["AM-X", "AM-3", "AM-2", "AM-1"])
        naive = {}
        for r in records:
            if r["verified"]:
                naive.update(r["patch"])
        self.assertNotEqual(naive, base[-1]["effective"])
        self.assertEqual(digest(O.effective_chain(records)), digest(base))
        self.assertEqual(digest(records), kept)
        broken = [dict(r, supersedes="AM-3") if r["id"] == "AM-1" else r for r in F.amendments()]
        with self.assertRaises(Rejected) as refused:
            O.effective_chain(broken)
        self.assertEqual(refused.exception.reason, "supersession_against_sequence")

    def test_a_replay(self):
        first = O.effective_chain(F.amendments())
        shuffled = F.amendments()
        random.Random(SEED).shuffle(shuffled)
        O.effective_chain(shuffled)
        again = O.effective_chain(F.amendments())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again), 3)


class TestGroupR36_4(unittest.TestCase):
    """R36-4 A late-arriving first amendment cannot undo a later revision."""

    def scenario(self, root, seq):
        records = F.amendments()[:2]
        arrivals = [("AM-2", "2026-12-12T10:00:00Z"), ("AM-1", "2026-12-14T10:00:00Z")]
        by_id = {r["id"]: r for r in records}
        released = [seq.receive(by_id[rid]) for rid, _ in arrivals]
        ingested = [O.ingest(by_id[rid], at, F.RULES) for rid, at in arrivals]
        chain = O.effective_chain([by_id[rid] for rid, _ in arrivals])
        pick = O.latest(records, F.RULES)
        record = PrivateRecord(root)
        wrote = [record.write("diff-r36-4", {"chain": chain, "latest": pick}),
                 record.write("review-r36-4", {"ingested": ingested, "synthetic": True})]
        return released, ingested, chain, pick, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            seq = O.Sequencer()
            released, ingested, chain, pick, wrote = self.scenario(root, seq)
            self.assertEqual(released, [[], ["AM-1", "AM-2"]])
            self.assertEqual(chain[-1]["effective"]["closing"], "21 December 2026 15:00")
            self.assertEqual(pick["latest"], "AM-2")
            self.assertEqual([(r["id"], r["issued"]["value"], r["lag_days"]) for r in ingested],
                             [("AM-2", "2026-12-12", 0), ("AM-1", "2026-12-10", 4)])
            last_arrived = F.amendments()[0]["patch"]["closing"]
            self.assertNotEqual(last_arrived, chain[-1]["effective"]["closing"])
            # Replay the original unchanged: nothing re-applied, same digests, no duplicate record.
            again = self.scenario(root, seq)
            self.assertEqual(again[0], [[], []])
            self.assertEqual(digest(again[1:4]), digest([ingested, chain, pick]))
            self.assertEqual((again[4], seq.applied["TND-1"]), ([False, False], ["AM-1", "AM-2"]))


if __name__ == "__main__":
    unittest.main()
