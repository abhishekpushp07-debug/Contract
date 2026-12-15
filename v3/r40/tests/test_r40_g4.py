"""R40 group 4 (recovery exercise): A, B and A-prime runs on synthetic observations, snapshots, events and queues."""
import os
import random
import tempfile
import unittest
from pathlib import Path

from v3.r40 import drill as D
from v3.r40 import fixtures as F
from v3.r40.core import PrivateRecord, Rejected, Stopped, digest, no_send
from v3.r40.reuse import archive_edition, indexing_rebuild, recovery_drill
from v3.r40.updates import UpdateStore, record_matches

T = F.TENDER


def obs(n, revision, queries=("Q-BIH", "Q-SAH")):
    return {"id": f"obs-{n}", "revision": revision, "source": "bsbccl", "at": f"2026-12-14T08:{n:02d}:00Z",
            "queries": list(queries), "synthetic": True}


OBS = [obs(1, "rev-1"), obs(2, "rev-2"), obs(3, "rev-2"), obs(4, "rev-3"), obs(5, "rev-4", ("Q-DBG",))]


class TestR40_16(unittest.TestCase):
    """R40.16 A stop after the observation commit keeps the change for indexing on resume."""

    def test_a_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = D.StagedPipeline(Path(tmp) / "pipe.sqlite")
            self.assertEqual((p.run(OBS[0]), p.run(OBS[1])), (["obs-1"], ["obs-2"]))
            self.assertEqual(p.state(), {"observations": ["obs-1", "obs-2"], "pending": [],
                                         "indexed": ["obs-1", "obs-2"], "acks": ["obs-1", "obs-2"]})

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pipe.sqlite"
            p = D.StagedPipeline(path)
            p.run(OBS[0])
            sibling = p.db.execute("SELECT * FROM indexed").fetchall()
            with self.assertRaises(Stopped):
                p.run(OBS[1], stop="after_observation")
            p.close()
            q = D.StagedPipeline(path)  # a fresh worker process on the same durable files
            self.assertEqual(q.state(), {"observations": ["obs-1", "obs-2"], "pending": ["obs-2"],
                                         "indexed": ["obs-1"], "acks": ["obs-1", "obs-2"]})
            self.assertEqual(q.index_pending(), ["obs-2"])
            self.assertEqual(q.state()["indexed"], ["obs-1", "obs-2"])
            self.assertEqual(q.db.execute("SELECT * FROM indexed WHERE id = 'obs-1'").fetchall(), sibling)

    def test_a_replay(self):
        def run():
            with tempfile.TemporaryDirectory() as tmp:
                p = D.StagedPipeline(Path(tmp) / "pipe.sqlite")
                p.run(OBS[0])
                p.run(OBS[1])
                self.assertEqual(p.run(OBS[1]), [])  # replayed observation: nothing new to index
                return p.state()
        first = run()
        self.test_b_changed()  # B in between: A' must not see it
        self.assertEqual(digest(run()), digest(first))
        self.assertEqual(len(run()["indexed"]), 2)


def snapshots():
    def snap(verified, *revisions):
        return {"verified": verified, "revisions": {f"{T}/{e['lot']}": [e["revision_id"], e["deadline"]]
                                                    for e in map(archive_edition, revisions)}}
    return {"E-2026-12-10": snap(True, 2), "E-2026-12-12": snap(False, 3)}


class TestR40_17(unittest.TestCase):
    """R40.17 After restore the website and API name the same previously verified revision."""

    def test_a_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            got = D.restore(D.Editions(tmp, snapshots()), "E-2026-12-10")
            self.assertEqual(got["status"], "restored")
            self.assertEqual(got["website"]["revisions"], got["api"]["revisions"])
            self.assertEqual(got["api"]["revisions"], {f"{T}/02": [f"{T}/02@r2", F.FIRST_EXTENSION]})

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            ed = D.Editions(tmp, snapshots())
            got = D.restore(ed, "E-2026-12-10", pins={"api": "E-2026-12-12"})
            self.assertEqual(got["status"], "edition_mismatch")
            self.assertEqual((got["website"]["revisions"][f"{T}/02"][0], got["api"]["revisions"][f"{T}/02"][0]),
                             (f"{T}/02@r2", f"{T}/02@r3"))
            self.assertEqual((ed.pointer(), got["website"]["snapshot"]), ("E-2026-12-10", "E-2026-12-10"))  # sibling
            with self.assertRaises(Rejected) as bad:
                ed.point("E-2026-12-12")
            self.assertEqual(bad.exception.reason, "unverified_snapshot")
            self.assertEqual(ed.pointer(), "E-2026-12-10")

    def test_a_replay(self):
        with tempfile.TemporaryDirectory() as t1, tempfile.TemporaryDirectory() as t2:
            first = D.restore(D.Editions(t1, snapshots()), "E-2026-12-10")
            self.test_b_changed()  # B in between: A' must not see it
            ed = D.Editions(t2, snapshots())
            again = D.restore(ed, "E-2026-12-10")
            self.assertEqual(digest(again), digest(first))
            self.assertEqual(digest(D.restore(ed, "E-2026-12-10")), digest(first))
            self.assertEqual(len(list(Path(t2, "snapshots").iterdir())), 2)

    @unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "browser observation is opt-in (RUN_BROWSER=1)")
    def test_site(self):
        from v3.r40.site import observe
        seen = observe()
        self.assertEqual(seen["heading"], "1 tender")
        self.assertEqual((seen["site"]["june22"], seen["api"]["deadline"], seen["api"]["changes"]),
                         (True, F.SECOND_EXTENSION, 2))
        # Recorded product gap (pre-R06 hold): neither the page nor the API names an edition, snapshot or revision.
        self.assertEqual((seen["site"]["edition"], seen["api"]["edition_fields"], seen["api"]["edition_headers"]),
                         (False, [], []))


def events(omit=()):
    rows = [{"id": "e1", "tender": "SYN-CANAL-2026", "kind": "notice", "sequence": 1, "lots": ["A", "B", "C"],
             "deadline": "2026-12-20T15:00"},
            {"id": "e2", "tender": "SYN-CANAL-2026", "kind": "amendment", "sequence": 2, "lots": ["B"],
             "deadline": "2026-12-27T15:00"},
            {"id": "e3", "tender": "SYN-CANAL-2026", "kind": "cancellation", "sequence": 3, "lots": ["C"],
             "deadline": None},
            {"id": "e4", "tender": T, "kind": "notice", "sequence": 1, "lots": ["01", "02"], "deadline": F.DUE},
            {"id": "e5", "tender": T, "kind": "amendment", "sequence": 2, "lots": ["02"], "deadline": F.FIRST_EXTENSION},
            {"id": "e6", "tender": T, "kind": "amendment", "sequence": 3, "lots": ["02"],
             "deadline": F.SECOND_EXTENSION}]
    rows = [r for r in rows if r["id"] not in omit]
    random.Random(40).shuffle(rows)  # retained order differs from governing order
    return rows


REFERENCE = [f"{T}/01", f"{T}/02", "SYN-CANAL-2026/A", "SYN-CANAL-2026/B"]


class TestR40_18(unittest.TestCase):
    """R40.18 A rebuild from retained events reproduces open lots and keeps cancelled lots out."""

    def test_a_original(self):
        got = D.verify_rebuild(events(), REFERENCE)
        self.assertEqual((got["status"], got["cancelled"]), ("matches_reference", ["SYN-CANAL-2026/C"]))
        self.assertEqual(got["deadlines"][f"{T}/02"], F.SECOND_EXTENSION)
        self.assertEqual(indexing_rebuild(), {"writes": [[3, "indexed"], [2, "stale"]],
                                              "documents": [["02", 3, F.SECOND_EXTENSION]]})

    def test_b_changed(self):
        first = D.verify_rebuild(events(), REFERENCE)
        got = D.verify_rebuild(events(omit={"e3"}), REFERENCE)
        self.assertEqual((got["status"], got["unexpected_open"], got["missing_open"]),
                         ("rebuild_mismatch", ["SYN-CANAL-2026/C"], []))
        self.assertEqual(got["deadlines"][f"{T}/02"], first["deadlines"][f"{T}/02"])  # sibling tender unchanged
        with self.assertRaises(Rejected) as bad:
            D.rebuild(events(omit={"e1"}))
        self.assertEqual(bad.exception.reason, "event_before_notice")

    def test_a_replay(self):
        first = D.verify_rebuild(events(), REFERENCE)
        self.test_b_changed()  # B in between: A' must not see it
        again = D.verify_rebuild(list(reversed(events())), REFERENCE)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["open"]), 4)


class TestR40_19(unittest.TestCase):
    """R40.19 A restart after reading but before committing a batch resumes from the durable cursor."""

    def test_a_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = D.DurableQueue(Path(tmp) / "queue.sqlite")
            q.enqueue(OBS)
            self.assertEqual(q.work(batch=2), 3)
            self.assertEqual(q.state()["cursor"], 5)
            self.assertEqual([r[0] for r in q.state()["results"]], [o["id"] for o in OBS])

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.sqlite"
            q = D.DurableQueue(path)
            q.enqueue(OBS)
            with self.assertRaises(Stopped):
                q.work(batch=2, stop_after_read=2)
            self.assertEqual(q.state(), {"cursor": 2, "results": [["obs-1", "rev-1", 1], ["obs-2", "rev-2", 2]]})
            sibling = q.state()["results"]
            q.close()
            again = D.DurableQueue(path)
            again.enqueue(OBS)  # unacknowledged observations are offered again; nothing is duplicated
            self.assertEqual(again.work(batch=2), 2)
            state = again.state()
            self.assertEqual((state["cursor"], [r[0] for r in state["results"]]), (5, [o["id"] for o in OBS]))
            self.assertEqual(state["results"][:2], sibling)

    def test_a_replay(self):
        def run():
            with tempfile.TemporaryDirectory() as tmp:
                q = D.DurableQueue(Path(tmp) / "queue.sqlite")
                q.enqueue(OBS)
                q.work(batch=2)
                self.assertEqual(q.work(batch=2), 0)
                return q.state()
        first = run()
        self.test_b_changed()  # B in between: A' must not see it
        again = run()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["results"]), 5)


def run_record(updates, order=None):
    history = [{"seq": n, "kind": "observation", "id": o["id"]} for n, o in enumerate(OBS, 1)]
    return {"history": [history[i] for i in order] if order else history,
            "updates": [{"query": q, "revision": r} for q, r in updates]}


UPDATES = [("Q-BIH", "rev-1"), ("Q-SAH", "rev-1"), ("Q-BIH", "rev-2"), ("Q-SAH", "rev-2"), ("Q-DBG", "rev-4")]


class TestR40_20(unittest.TestCase):
    """R40.20 Recovered history equals uninterrupted processing with one update per matching saved query."""

    def test_a_original(self):
        got = D.compare_runs(run_record(UPDATES, order=[4, 2, 0, 1, 3]), run_record(UPDATES))
        self.assertEqual(got, {"history_equal": True, "duplicates": [], "missing": [], "extra": [],
                               "distinct_pairs": 5, "match": True})

    def test_b_changed(self):
        got = D.compare_runs(run_record(UPDATES + UPDATES[-1:], order=[4, 2, 0, 1, 3]), run_record(UPDATES))
        self.assertEqual(got, {"history_equal": True, "duplicates": [["Q-DBG", "rev-4"]], "missing": [], "extra": [],
                               "distinct_pairs": 5, "match": False})
        lost = D.compare_runs(run_record(UPDATES[:-1]), run_record(UPDATES))
        self.assertEqual((lost["missing"], lost["match"]), ([["Q-DBG", "rev-4"]], False))

    def test_a_replay(self):
        first = D.compare_runs(run_record(UPDATES), run_record(UPDATES))
        self.test_b_changed()  # B in between: A' must not see it
        again = D.compare_runs(run_record(UPDATES), run_record(UPDATES))
        self.assertEqual(digest(again), digest(first))
        self.assertTrue(again["match"])


def process(tmp, name, interrupt):
    """R40-4 Run observations through the staged pipeline and durable queue, writing in-product updates."""
    pipe, queue = D.StagedPipeline(Path(tmp) / f"{name}-pipe.sqlite"), D.DurableQueue(Path(tmp) / f"{name}-q.sqlite")
    for o in OBS:
        try:
            pipe.run(o, stop="after_observation" if interrupt and o["id"] == "obs-3" else None)
        except Stopped:
            pipe.close()
            pipe = D.StagedPipeline(Path(tmp) / f"{name}-pipe.sqlite")
            pipe.index_pending()
    staged = pipe.state()["indexed"]  # taken before the queue replay can re-create a lost row
    queue.enqueue(OBS)
    if interrupt:
        try:
            queue.work(batch=2, stop_after_read=2)
        except Stopped:
            queue.close()
            queue = D.DurableQueue(Path(tmp) / f"{name}-q.sqlite")
            queue.enqueue(OBS)
            for o in OBS:  # retained observations are replayed into the pipeline too
                pipe.run(o)
    queue.work(batch=2)
    store = UpdateStore()
    by_id = {o["id"]: o for o in OBS}
    for oid, revision, _ in queue.state()["results"]:
        record_matches(store, {"tender_id": T, "revision_id": revision}, by_id[oid]["queries"])
    return {"history": [{"seq": n, "kind": "observation", "id": i} for n, i in enumerate(staged, 1)],
            "updates": [{"query": q, "revision": r} for q, r in store.pairs()], "indexed": staged}


class TestGroupR40_4(unittest.TestCase):
    """R40-4 An injected outage loses no observation and duplicates no update."""

    def scenario(self, root):
        with no_send() as calls, tempfile.TemporaryDirectory() as tmp:
            clean, broken = process(tmp, "clean", False), process(tmp, "broken", True)
            restored = D.restore(D.Editions(Path(tmp) / "editions", snapshots()), "E-2026-12-10")
            result = {"compare": D.compare_runs(broken, clean),
                      "lost": sorted({o["id"] for o in OBS} - set(broken["indexed"])),
                      "updates": broken["updates"], "restore": restored["status"],
                      "rebuild": D.verify_rebuild(events(), REFERENCE)["status"], "existing_drill": recovery_drill(),
                      "outbound": calls}
        rec = PrivateRecord(root)
        wrote = (rec.write("r40-4-diff", result),
                 rec.write("r40-4-review", {"check": "R40-4", "result": digest(result), "reviewer": "pending"}))
        return result, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, wrote = self.scenario(root)
            self.assertEqual(result["compare"], {"history_equal": True, "duplicates": [], "missing": [], "extra": [],
                                                 "distinct_pairs": 7, "match": True})
            self.assertEqual(result["lost"], [])
            self.assertEqual(len(result["updates"]), 7)  # rev-2 observed twice still yields one update per query
            self.assertEqual((result["restore"], result["rebuild"]), ("restored", "matches_reference"))
            drill = result["existing_drill"]
            self.assertEqual((drill["signed_off"], drill["duplicate_deliveries"], drill["production_sends"]),
                             (True, 0, 0))
            self.assertEqual(result["outbound"], {})
            self.assertEqual(wrote, (True, True))
            again, rewrote = self.scenario(root)
            self.assertEqual(digest(again), digest(result))
            self.assertEqual(rewrote, (False, False))


if __name__ == "__main__":
    unittest.main()
