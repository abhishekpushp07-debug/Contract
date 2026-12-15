"""R26 group 4 (incremental indexing): A, B and A-prime runs against a fresh SQLite store per run."""
import json
import tempfile
import unittest
from pathlib import Path

from v3.r26 import fixtures as F
from v3.r26.incremental import IndexStore, SimulatedCrash


class _Store(unittest.TestCase):
    def store(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = IndexStore(str(Path(tmp.name) / "index.sqlite"))
        self.addCleanup(store.close)
        return store

    def loaded(self, events=None):
        store = self.store()
        outcomes = [store.apply(e)["outcome"] for e in (events or F.g4_events())]
        return store, outcomes


class TestR26_16(_Store):
    """R26.16 A late lower sequence is recorded as stale and leaves the newer deadline."""

    def test_a_original(self):
        store, outcomes = self.loaded()
        self.assertEqual(outcomes, ["applied", "applied", "applied"])
        self.assertEqual(store.doc("NIT04/02")["fields"], {"deadline": "2026-06-22T15:00"})
        self.assertEqual(store.doc("NIT04/02")["seq"], 8)

    def test_b_changed(self):
        store, _ = self.loaded()
        sibling = store.doc("NIT04/01")
        result = store.apply(F.g4_late())
        self.assertEqual(result, {"outcome": "stale", "doc_key": "NIT04/02"})
        self.assertEqual(store.doc("NIT04/02")["fields"], {"deadline": "2026-06-22T15:00"})
        self.assertEqual((store.doc("NIT04/02")["seq"], store.doc("NIT04/02")["revision_id"]), (8, "NIT04-02-r8"))
        self.assertEqual(store.doc("NIT04/01"), sibling)
        self.assertIn((7, "NIT04-02-r7", "active"), store.history("NIT04/02"))

    def test_a_replay(self):
        first, _ = self.loaded()
        first_digest = first.state_digest()
        self.test_b_changed()
        again, outcomes = self.loaded()
        self.assertEqual(outcomes, ["applied", "applied", "applied"])
        self.assertEqual(again.state_digest(), first_digest)
        self.assertEqual(again.counts(), {"docs": 2, "applied": 3, "history": 3})


class TestR26_17(_Store):
    """R26.17 Redelivery is a no-op and the applied record commits with the projection."""

    def test_a_original(self):
        store, _ = self.loaded()
        self.assertEqual(store.active(), ["NIT04/01", "NIT04/02"])
        self.assertEqual(store.doc("NIT04/02")["writes"], 2)

    def test_b_changed(self):
        store, _ = self.loaded()
        before, sibling = store.state_digest(), store.doc("NIT04/01")
        redelivered = F.g4_events()[2]
        self.assertEqual(store.apply(redelivered)["outcome"], "duplicate")
        self.assertEqual(store.state_digest(), before)
        self.assertEqual(store.counts(), {"docs": 2, "applied": 3, "history": 3})
        self.assertEqual(store.doc("NIT04/02")["writes"], 2)
        self.assertEqual(store.doc("NIT04/01"), sibling)
        # A crash between the projection write and the applied record rolls both back.
        fresh = F.event("NIT04", "01", 9, "correction", {"deadline": "2026-06-30T15:00"}, commit_seq=44)
        with self.assertRaises(SimulatedCrash):
            store.apply(fresh, crash=True)
        self.assertEqual(store.doc("NIT04/01"), sibling)
        self.assertEqual(store.counts(), {"docs": 2, "applied": 3, "history": 3})
        self.assertEqual(store.apply(fresh)["outcome"], "applied")
        self.assertEqual(store.apply(fresh)["outcome"], "duplicate")
        self.assertEqual(store.doc("NIT04/01")["writes"], 2)

    def test_a_replay(self):
        first, _ = self.loaded()
        first_digest = first.state_digest()
        self.test_b_changed()
        again, _ = self.loaded()
        self.assertEqual(again.state_digest(), first_digest)
        self.assertEqual(again.active(), ["NIT04/01", "NIT04/02"])
        self.assertEqual(again.counts(), {"docs": 2, "applied": 3, "history": 3})


class TestR26_18(_Store):
    """R26.18 A cancellation marker hides the active result and history keeps every revision."""

    def cancelled(self):
        store, _ = self.loaded()
        store.apply(F.event("NIT04", "02", 9, "cancellation", channel="bihar", commit_seq=44))
        return store

    def test_a_original(self):
        store = self.cancelled()
        self.assertEqual(store.active(), ["NIT04/01"])
        self.assertEqual(store.doc("NIT04/02")["status"], "cancelled")
        self.assertEqual([h[0] for h in store.history("NIT04/02")], [1, 8, 9])

    def test_b_changed(self):
        store = self.cancelled()
        sibling = store.doc("NIT04/01")
        old = F.event("NIT04", "02", 8, "correction", {"deadline": "2026-06-22T15:00"}, commit_seq=45)
        old["revision_id"] = "NIT04-02-r8-replayed"
        self.assertEqual(store.apply(old)["outcome"], "stale")
        self.assertEqual(store.active(), ["NIT04/01"])
        self.assertEqual(store.doc("NIT04/02")["status"], "cancelled")
        self.assertEqual(store.doc("NIT04/02")["fields"], {"deadline": "2026-06-22T15:00"})
        self.assertEqual([h[1] for h in store.history("NIT04/02")],
                         ["NIT04-02-r1", "NIT04-02-r8", "NIT04-02-r8-replayed", "NIT04-02-r9"])
        self.assertEqual(store.doc("NIT04/01"), sibling)

    def test_a_replay(self):
        first = self.cancelled()
        first_digest, first_counts = first.state_digest(), first.counts()
        self.test_b_changed()
        again = self.cancelled()
        self.assertEqual(again.state_digest(), first_digest)
        self.assertEqual(again.counts(), first_counts)
        self.assertEqual(again.active(), ["NIT04/01"])


class TestR26_19(_Store):
    """R26.19 Per-channel checkpoints report the contiguous head and missing sequences."""

    COMMITTED = [("bihar", 40), ("bihar", 41), ("bihar", 42), ("bihar", 43), ("central", 7), ("central", 8)]

    def central(self):
        return [F.event("C9", "01", 1, "invitation", {"deadline": "2026-07-01T17:00"}, "central", 7),
                F.event("C9", "01", 2, "correction", {"deadline": "2026-07-08T17:00"}, "central", 8)]

    def test_a_original(self):
        store, _ = self.loaded(F.g4_events()[:2] + [F.g4_late(), F.g4_events()[2]] + self.central())
        self.assertEqual(store.checkpoints(self.COMMITTED), {
            "bihar": {"committed": 43, "contiguous": 43, "missing": []},
            "central": {"committed": 8, "contiguous": 8, "missing": []}})

    def test_b_changed(self):
        store, _ = self.loaded(F.g4_events() + self.central())
        report = store.checkpoints(self.COMMITTED)
        self.assertEqual(report["bihar"], {"committed": 43, "contiguous": 41, "missing": [42]})
        self.assertEqual(report["central"], {"committed": 8, "contiguous": 8, "missing": []})
        store.apply(F.g4_late())
        self.assertEqual(store.checkpoints(self.COMMITTED)["bihar"], {"committed": 43, "contiguous": 43, "missing": []})

    def test_a_replay(self):
        events = F.g4_events()[:2] + [F.g4_late(), F.g4_events()[2]] + self.central()
        first, _ = self.loaded(events)
        first_report, first_digest = first.checkpoints(self.COMMITTED), first.state_digest()
        gapped, _ = self.loaded(F.g4_events() + self.central())
        self.assertEqual(gapped.checkpoints(self.COMMITTED)["bihar"]["missing"], [42])
        again, _ = self.loaded(events)
        self.assertEqual(again.checkpoints(self.COMMITTED), first_report)
        self.assertEqual(first_report["bihar"], {"committed": 43, "contiguous": 43, "missing": []})
        self.assertEqual(again.state_digest(), first_digest)


class TestR26_20(_Store):
    """R26.20 Reconciliation rebuilds only documents whose fields differ from canonical."""

    def test_a_original(self):
        store, _ = self.loaded()
        self.assertEqual(store.reconcile(F.g4_events()), {"checked": 2, "rebuilt": []})

    def test_b_changed(self):
        store, _ = self.loaded()
        sibling = store.doc("NIT04/01")
        with store.db:
            store.db.execute("UPDATE docs SET fields=? WHERE doc_key=?",
                             (json.dumps({"deadline": "2026-06-12T15:00"}), "NIT04/02"))
        self.assertEqual(store.doc("NIT04/02")["revision_id"], "NIT04-02-r8")
        result = store.reconcile(F.g4_events())
        self.assertEqual(result, {"checked": 2, "rebuilt": ["NIT04/02"]})
        self.assertEqual(store.doc("NIT04/02")["fields"], {"deadline": "2026-06-22T15:00"})
        self.assertEqual(store.doc("NIT04/01"), sibling)
        self.assertEqual(store.reconcile(F.g4_events())["rebuilt"], [])

    def test_a_replay(self):
        first, _ = self.loaded()
        first.reconcile(F.g4_events())
        self.test_b_changed()
        again, _ = self.loaded()
        self.assertEqual(again.reconcile(F.g4_events()), {"checked": 2, "rebuilt": []})
        self.assertEqual(again.state_digest(), first.state_digest())


class TestGroupR26_4(_Store):
    """R26-4 Out-of-order, duplicate and late events converge on the newest correction."""

    def scenario(self, late_first):
        events = F.g4_events()
        order = ([F.g4_late()] + events) if late_first else (events + [F.g4_late(), events[2]])
        store, outcomes = self.loaded(order)
        committed = [(e["channel"], e["commit_seq"]) for e in events + [F.g4_late()]]
        return store, outcomes, store.checkpoints(committed), store.reconcile(events + [F.g4_late()])

    def test_scenario(self):
        store, outcomes, checkpoints, repair = self.scenario(late_first=False)
        self.assertEqual(outcomes, ["applied", "applied", "applied", "stale", "duplicate"])
        self.assertEqual(store.doc("NIT04/02")["fields"], {"deadline": "2026-06-22T15:00"})
        self.assertEqual(checkpoints["bihar"], {"committed": 43, "contiguous": 43, "missing": []})
        self.assertEqual(repair["rebuilt"], [])
        other, outcomes2, _, _ = self.scenario(late_first=True)
        self.assertEqual(outcomes2, ["applied", "applied", "stale", "applied"])
        self.assertEqual(other.doc("NIT04/02")["fields"], {"deadline": "2026-06-22T15:00"})
        replay, _, _, _ = self.scenario(late_first=False)
        self.assertEqual(replay.state_digest(), store.state_digest())
        with tempfile.TemporaryDirectory() as private:
            record = Path(private) / "r26-4-review.json"
            record.write_text(json.dumps({"check": "R26-4", "outcomes": outcomes, "digest": store.state_digest(),
                                          "review": "awaiting independent V3 reviewer", "synthetic": True}))
            self.assertTrue(record.exists())


if __name__ == "__main__":
    unittest.main()
