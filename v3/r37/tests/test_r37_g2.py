"""R37 group 2 (correction scope): A, B and A-prime runs on synthetic multi-lot tenders and GeM time claims."""
from datetime import timedelta
import tempfile
import unittest

from v3.r37 import fixtures as F
from v3.r37 import scope as C
from v3.r37.core import PrivateRecord, Rejected, digest
from v3.r37.reuse import milestone_lots

NOW = "2026-12-11T06:00:00Z"
WHOLE = {"id": "EXT-W", "scope": {"kind": "whole_tender", "packages": ["L1", "L2", "L3", "L4"]},
         "cutoff": "2026-12-18T09:30:00Z"}
LOT2 = {"id": "EXT-L2", "scope": {"kind": "lots", "packages": ["L2"]}, "cutoff": "2026-12-18T09:30:00Z"}


def state(sched):
    return {"rows": sched.rows(), "history": sched.history, "lot_cutoff": sched.lot_cutoff}


class TestR37_06(unittest.TestCase):
    """R37.06 A whole-tender extension lands once on each lot it still applies to, never twice."""

    def run_order(self, order):
        sched, other = C.LotSchedule(F.tender()), C.LotSchedule(F.tender("TND-8"))
        return sched, other, sched.apply(order)

    def test_a_original(self):
        sched, _, got = self.run_order(WHOLE)
        self.assertEqual(got, {"applied": ["L1", "L2", "L3"], "repeated": []})
        self.assertEqual(sched.rows(), [("EXT-W", "L1", "2026-12-18T09:30:00Z"), ("EXT-W", "L2", "2026-12-18T09:30:00Z"),
                                        ("EXT-W", "L3", "2026-12-18T09:30:00Z")])
        self.assertEqual(sched.history["L4"], [])
        with self.assertRaises(Rejected) as partial:
            sched.resolve_scope(dict(WHOLE, scope={"kind": "whole_tender", "packages": ["L1", "L2"]}))
        self.assertEqual((partial.exception.reason, partial.exception.detail), ("scope_incomplete", {"missing": ["L3"]}))

    def test_b_changed(self):
        dup = dict(WHOLE, scope={"kind": "whole_tender", "packages": ["L1", "L2", "L2", "L3", "L4"]})
        sched, other, got = self.run_order(dup)
        self.assertEqual(got, {"applied": ["L1", "L2", "L3"], "repeated": ["L2"]})
        self.assertEqual(len(sched.rows()), 3)
        self.assertEqual(sched.history["L2"], [{"order": "EXT-W", "from": "2026-12-10T09:30:00Z",
                                                "to": "2026-12-18T09:30:00Z"}])
        self.assertEqual(sched.history["L4"], [])
        self.assertEqual(sched.closure("L4", NOW)["state"], "cancelled")
        self.assertEqual(state(other), state(C.LotSchedule(F.tender("TND-8"))))

    def test_a_replay(self):
        sched, _, _ = self.run_order(WHOLE)
        first = digest(state(sched))
        self.assertEqual(sched.apply(WHOLE), {"applied": [], "repeated": ["L1", "L2", "L3"]})
        self.assertEqual(digest(state(sched)), first)
        fresh, _, _ = self.run_order(WHOLE)
        self.assertEqual(digest(state(fresh)), first)


class TestR37_07(unittest.TestCase):
    """R37.07 A lot-two extension after lot one closed leaves lot one's closure intact."""

    def closures(self, sched):
        return {lot: sched.closure(lot, NOW) for lot in ("L1", "L2", "L3", "L4")}

    def test_a_original(self):
        got = self.closures(C.LotSchedule(F.tender()))
        self.assertEqual({k: (v["state"], v["cutoff"]) for k, v in got.items()},
                         {"L1": ("closed", "2026-12-10T09:30:00Z"), "L2": ("closed", "2026-12-10T09:30:00Z"),
                          "L3": ("closed", "2026-12-10T09:30:00Z"), "L4": ("cancelled", None)})

    def test_b_changed(self):
        sched = C.LotSchedule(F.tender())
        base = self.closures(C.LotSchedule(F.tender()))
        self.assertEqual(sched.apply(LOT2)["applied"], ["L2"])
        got = self.closures(sched)
        self.assertEqual(got["L2"], {"lot": "L2", "state": "open", "cutoff": "2026-12-18T09:30:00Z"})
        self.assertEqual(got["L1"], base["L1"])
        self.assertEqual(got["L3"], base["L3"])
        self.assertEqual(sched.tender["cutoff"], F.tender()["cutoff"])
        narrow = C.LotSchedule(dict(F.tender(), cutoff={"value": "2026-12-20T09:30:00Z", "lots": ["L1"]}))
        self.assertEqual(narrow.closure("L2", NOW), {"lot": "L2", "state": "unknown", "cutoff": None})

    def test_a_replay(self):
        first = digest(self.closures(C.LotSchedule(F.tender())))
        C.LotSchedule(F.tender()).apply(LOT2)
        self.assertEqual(digest(self.closures(C.LotSchedule(F.tender()))), first)


SOON = "2026-12-14T06:00:00Z"
WINDOW = timedelta(hours=48)


def index():
    idx = C.DeadlineIndex()
    for k, c in (("TND-1/P1", "2026-12-15T09:30:00Z"), ("TND-1/P2", "2026-12-16T05:00:00Z"),
                 ("TND-3/W", "2026-12-20T09:30:00Z")):
        idx.put(k, c)
    return idx


class TestR37_08(unittest.TestCase):
    """R37.08 A cutoff pushed one minute past the chosen window drops out of the closing-soon list."""

    def test_a_original(self):
        idx = index()
        self.assertEqual(idx.closing_soon(SOON, WINDOW), ["TND-1/P1", "TND-1/P2"])
        idx.put("TND-1/P1", "2026-12-16T06:00:00Z")
        self.assertEqual(idx.closing_soon(SOON, WINDOW), ["TND-1/P2", "TND-1/P1"])

    def test_b_changed(self):
        idx = index()
        idx.put("TND-1/P1", "2026-12-16T06:01:00Z")
        self.assertEqual(idx.closing_soon(SOON, WINDOW), ["TND-1/P2"])
        self.assertEqual(len(idx.entries), 3)
        self.assertNotIn(("2026-12-15T09:30:00Z", "TND-1/P1"), idx.entries)
        self.assertEqual(idx.by_key["TND-1/P2"], "2026-12-16T05:00:00Z")

    def test_a_replay(self):
        first = index()
        moved = index()
        moved.put("TND-1/P1", "2026-12-16T06:01:00Z")
        again = index()
        self.assertEqual(digest([again.entries, again.closing_soon(SOON, WINDOW)]),
                         digest([first.entries, first.closing_soon(SOON, WINDOW)]))
        self.assertEqual(len(again.entries), 3)


TENDERS = {"TND-1": {"utc": "2026-12-21T09:30:00Z", "precision": "minute", "verified": True},
           "TND-2": {"utc": "2026-12-22T09:30:00Z", "precision": "minute", "verified": True}}


class TestR37_09(unittest.TestCase):
    """R37.09 Once the clock equals the verified cutoff, an ordinary tender is no longer listed as active."""

    def test_a_original(self):
        res = C.ActiveResults(TENDERS)
        self.assertEqual(res.get("2026-12-21T09:29:59Z"), ["TND-1", "TND-2"])
        self.assertEqual(res.get("2026-12-21T09:29:59Z"), ["TND-1", "TND-2"])
        self.assertEqual((res.builds, res.cache["expires"]), (1, "2026-12-21T09:30:00Z"))
        self.assertIsNone(C.is_open(dict(TENDERS["TND-1"], verified=False), "2026-12-21T09:29:59Z"))

    def test_b_changed(self):
        res = C.ActiveResults(TENDERS)
        res.get("2026-12-21T09:29:59Z")
        self.assertEqual(res.get("2026-12-21T09:30:00Z"), ["TND-2"])
        self.assertIs(C.is_open(TENDERS["TND-1"], "2026-12-21T09:30:00Z"), False)
        self.assertEqual((res.builds, res.cache["expires"]), (2, "2026-12-22T09:30:00Z"))
        self.assertIs(C.is_open(TENDERS["TND-2"], "2026-12-21T09:30:00Z"), True)

    def test_a_replay(self):
        first = C.ActiveResults(TENDERS)
        first.get("2026-12-21T09:29:59Z")
        C.ActiveResults(TENDERS).get("2026-12-21T09:30:00Z")
        again = C.ActiveResults(TENDERS)
        again.get("2026-12-21T09:29:59Z")
        self.assertEqual(digest(again.cache), digest(first.cache))
        self.assertEqual(again.builds, 1)


class TestR37_10(unittest.TestCase):
    """R37.10 Disputed GeM times keep both citations and warn at the earlier one without a countdown."""

    def test_a_original(self):
        got = C.gem_deadline(F.gem_claims())
        self.assertEqual((got["state"], got["cutoff"], got["countdown"]), ("resolved", "2026-12-21T09:30:00Z", True))
        self.assertEqual(C.countdown(got, "2026-12-21T08:30:00Z"), 3600)
        with self.assertRaises(Rejected) as bare:
            C.gem_deadline([dict(F.gem_claims()[0], locator="")])
        self.assertEqual(bare.exception.reason, "claim_without_locator")

    def test_b_changed(self):
        got = C.gem_deadline(F.gem_claims(listing="2026-12-21T09:00:00Z"))
        self.assertEqual((got["state"], got["warning_at"], got["countdown"], got["cutoff"]),
                         ("disputed", "2026-12-21T09:00:00Z", False, None))
        self.assertEqual([(c["source"], c["value"]) for c in got["citations"]],
                         [("gem_listing", "2026-12-21T09:00:00Z"), ("gem_bid_document", "2026-12-21T09:30:00Z")])
        self.assertTrue(all(c["locator"] for c in got["citations"]))
        self.assertIsNone(C.countdown(got, "2026-12-21T08:30:00Z"))
        self.assertEqual(C.gem_deadline(F.gem_claims())["state"], "resolved")

    def test_a_replay(self):
        first = C.gem_deadline(F.gem_claims())
        C.gem_deadline(F.gem_claims(listing="2026-12-21T09:00:00Z"))
        self.assertEqual(digest(C.gem_deadline(F.gem_claims())), digest(first))


class TestGroupR37_2(unittest.TestCase):
    """R37-2 A lot-two-only extension leaves the already closed first lot closed; replay is unchanged."""

    def scenario(self, root):
        sched = C.LotSchedule(F.tender(lots=("L1", "L2"), cancelled=()))
        before = {lot: sched.closure(lot, NOW) for lot in ("L1", "L2")}
        applied = [sched.apply(LOT2), sched.apply(LOT2)]
        after = {lot: sched.closure(lot, NOW) for lot in ("L1", "L2")}
        idx = C.DeadlineIndex()
        for lot in ("L1", "L2"):
            idx.put("TND-7/" + lot, sched.effective_cutoff(lot))
        soon = idx.closing_soon(NOW, timedelta(days=8))
        active = C.ActiveResults({lot: {"utc": sched.effective_cutoff(lot), "precision": "minute", "verified": True}
                                  for lot in ("L1", "L2")}).get(NOW)
        gem = C.gem_deadline([{"value": sched.effective_cutoff("L2"), "source": "issuer_order", "locator": "EXT-L2 p1"},
                              {"value": "2026-12-18T09:30:00Z", "source": "gem_listing", "locator": "listing row 2"}])
        diff = {lot: [before[lot], after[lot]] for lot in after if before[lot] != after[lot]}
        record = PrivateRecord(root)
        wrote = [record.write("r37-2-diff", diff),
                 record.write("r37-2-review", {"check": "R37-2", "reviewer": "builder-only", "diff": digest(diff),
                                               "verdict": "lot_one_closed"})]
        return [before, after, applied, soon, active, gem, diff], wrote, record

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            facts, wrote, record = self.scenario(root)
            before, after, applied, soon, active, gem, diff = facts
            self.assertEqual(applied, [{"applied": ["L2"], "repeated": []}, {"applied": [], "repeated": ["L2"]}])
            self.assertEqual(after["L1"], {"lot": "L1", "state": "closed", "cutoff": "2026-12-10T09:30:00Z"})
            self.assertEqual(after["L1"], before["L1"])
            self.assertEqual(list(diff), ["L2"])
            self.assertEqual((soon, active, gem["state"]), (["TND-7/L2"], ["L2"], "resolved"))
            lots = milestone_lots()  # existing milestones projector: group 02 corrigenda leave lot 01 alone
            self.assertEqual(lots["01"]["submission"], ["2026-06-10T15:00"])
            self.assertEqual(wrote, [True, True])
            again, rewrote, _ = self.scenario(root)
            self.assertEqual(digest(again), digest(facts))
            self.assertEqual(rewrote, [False, False])
            self.assertEqual(record.names(), ["r37-2-diff", "r37-2-review"])


if __name__ == "__main__":
    unittest.main()
