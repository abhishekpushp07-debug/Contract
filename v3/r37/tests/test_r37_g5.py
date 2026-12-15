"""R37 group 5 (consistent publication): A, B and A-prime runs on a synthetic store, index, caches and surfaces."""
import tempfile
import unittest

from indexing import archive_revision, index_projection

from v3.r37 import fixtures as F
from v3.r37 import publication as P
from v3.r37.core import PrivateRecord, Rejected, digest

R1 = F.rev("r1", 1, "2026-12-15T15:00")
R2 = F.rev("r2", 2, "2026-12-20T15:00")
R3 = F.rev("r3", 3, "2026-12-22T15:00")
S1 = F.rev("s1", 1, "2026-12-15T12:00", tender="TND-2", lot="W")


def store():
    s = P.Store()
    assert [s.commit(R1), s.commit(S1)] == ["committed", "committed"]
    return s


def dump(s):
    return {"revisions": s.db.execute("SELECT * FROM revisions ORDER BY id").fetchall(), "events": s.events()}


def archive_store(db, *versions, faults=None):
    """R37 Existing indexing store fed with the archive's NIT-04 lot 02 revisions (reuse cross-check)."""
    batch = dict(revisions=[archive_revision("bsbccl-nit04-2026", "02", v) for v in versions])
    if faults:
        batch["faults"] = faults
    return index_projection(batch, database=db)


class TestR37_21(unittest.TestCase):
    """R37.21 A failure before the outbox insert leaves neither a new effective revision nor an event."""

    def test_a_original(self):
        s = store()
        self.assertEqual(s.commit(R2), "committed")
        self.assertEqual((s.effective("TND-1", "P2")["id"], s.effective("TND-1", "P2")["predecessor"]), ("r2", "r1"))
        self.assertEqual([e["event"] for e in s.events()], ["ev-r1", "ev-s1", "ev-r2"])
        self.assertEqual(s.orphans(), ([], []))

    def test_b_changed(self):
        s = store()
        before = dump(s)
        self.assertEqual(s.commit(R2, fault="before_outbox"), "rolled_back")
        self.assertEqual(s.effective("TND-1", "P2")["id"], "r1")
        self.assertIsNone(s.revision("r2"))
        self.assertEqual(dump(s), before)
        self.assertEqual(s.orphans(), ([], []))
        self.assertEqual(s.effective("TND-2", "W")["id"], "s1")
        with tempfile.TemporaryDirectory() as root:
            db = root + "/index.sqlite"
            archive_store(db, 2)
            got = archive_store(db, 3, faults=[dict(position=1, fail="before_outbox")])
            self.assertEqual([w["status"] for w in got["writes"]], ["rolled_back"])
            self.assertEqual([(d["revision"], d["deadline"]) for d in got["documents"]], [(2, "2026-06-15T15:00")])

    def test_a_replay(self):
        s = store()
        s.commit(R2)
        first = digest(dump(s))
        self.assertEqual(s.commit(R2), "duplicate")
        self.assertEqual(digest(dump(s)), first)
        fresh = store()
        fresh.commit(R2, fault="before_outbox")
        again = store()
        again.commit(R2)
        self.assertEqual(digest(dump(again)), first)


def indexed():
    s, idx = store(), P.SearchIndex()
    idx.seed("TND-1", "P1", "pkg-tnd1-p1", "Road works package 1")
    idx.seed("TND-1", "P2", "pkg-tnd1-p2", "Road works package 2")
    idx.seed("TND-2", "W", "pkg-tnd2-w", "Hostel block")
    for e in s.events(pending_only=True):
        idx.consume(s, e)
    return s, idx


def event(s, rid):
    return next(e for e in s.events() if e["revision"] == rid)


class TestR37_22(unittest.TestCase):
    """R37.22 Revised lot deadlines reach search; a stale replay changes no row or package identifier."""

    def test_a_original(self):
        s, idx = indexed()
        before = {k: dict(v) for k, v in idx.rows.items()}
        s.commit(R2)
        self.assertEqual(idx.consume(s, event(s, "r2")), [("P2", "upserted")])
        self.assertEqual((idx.rows[("TND-1", "P2")]["deadline"], idx.rows[("TND-1", "P2")]["package_id"]),
                         ("2026-12-20T15:00", "pkg-tnd1-p2"))
        self.assertEqual(idx.rows[("TND-1", "P1")], before[("TND-1", "P1")])
        self.assertEqual(idx.rows[("TND-2", "W")], before[("TND-2", "W")])

    def test_b_changed(self):
        s, idx = indexed()
        s.commit(R2)
        s.commit(R3)
        self.assertEqual(idx.consume(s, event(s, "r3")), [("P2", "upserted")])
        latest = {k: dict(v) for k, v in idx.rows.items()}
        self.assertEqual(idx.consume(s, event(s, "r2")), [("P2", "stale")])
        self.assertEqual(idx.rows, latest)
        self.assertEqual(idx.rows[("TND-1", "P2")]["deadline"], "2026-12-22T15:00")
        self.assertEqual(sorted(r["package_id"] for r in idx.rows.values()), ["pkg-tnd1-p1", "pkg-tnd1-p2", "pkg-tnd2-w"])
        self.assertEqual(idx.rows[("TND-2", "W")]["deadline"], "2026-12-15T12:00")
        with tempfile.TemporaryDirectory() as root:
            got = archive_store(root + "/index.sqlite", 3, 2)
            self.assertEqual([(w["revision"], w["status"]) for w in got["writes"]], [(3, "indexed"), (2, "stale")])

    def test_a_replay(self):
        s, idx = indexed()
        s.commit(R2)
        idx.consume(s, event(s, "r2"))
        first = digest(idx.snapshot())
        self.assertEqual(idx.consume(s, event(s, "r2")), [("P2", "stale")])
        s2, idx2 = indexed()
        s2.commit(R2)
        idx2.consume(s2, event(s2, "r2"))
        self.assertEqual(digest(idx2.snapshot()), first)


NOW = "2026-12-14T06:00:00Z"
KEYS = [("TND-1", "P2"), ("TND-2", "W")]


def reads(s, cache):
    detail = {f"{t}/{l}": cache.get(f"detail:{t}/{l}", lambda t=t, l=l: (
        s.effective(t, l)["deadline"], ["rev:" + s.effective(t, l)["id"]])) for t, l in KEYS}
    soon = cache.get("filter:closing_soon", lambda: P.closing_soon(s, KEYS, NOW, 48))
    return detail, soon


class TestR37_23(unittest.TestCase):
    """R37.23 A committed new deadline expires the detail entry and closing-soon result tagged with the old revision."""

    def test_a_original(self):
        s, cache = store(), P.TaggedCache()
        first = reads(s, cache)
        self.assertEqual(first, ({"TND-1/P2": "2026-12-15T15:00", "TND-2/W": "2026-12-15T12:00"},
                                 ["TND-1/P2", "TND-2/W"]))
        self.assertEqual(reads(s, cache), first)
        self.assertEqual((cache.builds, cache.hits), (3, 3))

    def test_b_changed(self):
        s, cache = store(), P.TaggedCache()
        reads(s, cache)
        s.commit(R2)
        self.assertEqual(P.on_committed(cache, s, event(s, "r2")), ["detail:TND-1/P2", "filter:closing_soon"])
        detail, soon = reads(s, cache)
        self.assertEqual((detail["TND-1/P2"], soon), ("2026-12-20T15:00", ["TND-2/W"]))
        self.assertEqual(detail["TND-2/W"], "2026-12-15T12:00")
        self.assertEqual((cache.builds, cache.hits), (5, 1))

    def test_a_replay(self):
        s, cache = store(), P.TaggedCache()
        first = reads(s, cache)
        s2, c2 = store(), P.TaggedCache()
        reads(s2, c2)
        s2.commit(R2)
        P.on_committed(c2, s2, event(s2, "r2"))
        s3, c3 = store(), P.TaggedCache()
        self.assertEqual(digest(reads(s3, c3)), digest(first))
        self.assertEqual(c3.builds, 3)


def pair():
    s = store()
    s.commit(F.rev("r2", 2, "2026-12-28T15:00"))
    eff, pred = s.effective("TND-1", "P2"), s.revision("r1")
    return eff, pred, P.deadline_pair(eff, pred)


class TestR37_24(unittest.TestCase):
    """R37.24 The previous/revised pair keeps each label on its own revision; swapped labels are caught."""

    def test_a_original(self):
        eff, pred, shown = pair()
        self.assertEqual([(r["label"], r["text"], r["revision"]) for r in shown],
                         [("Previous deadline", "15 Dec 2026, 15:00 IST", "r1"),
                          ("Revised deadline", "28 Dec 2026, 15:00 IST", "r2")])
        self.assertEqual(P.check_display(shown, eff, pred), [])
        with self.assertRaises(Rejected) as wrong:
            P.deadline_pair(eff, F.rev("s1", 1, "2026-12-15T12:00", tender="TND-2", lot="W"))
        self.assertEqual(wrong.exception.reason, "not_predecessor")

    def test_b_changed(self):
        eff, pred, shown = pair()
        swapped = [dict(shown[0], label="Revised deadline"), dict(shown[1], label="Previous deadline")]
        self.assertEqual(P.check_display(swapped, eff, pred), ["labels_swapped"])
        self.assertEqual([r["text"] for r in swapped], [r["text"] for r in shown])
        self.assertEqual(P.check_display(shown, eff, pred), [])
        day = dict(eff, deadline="2026-12-28")
        self.assertEqual([r["text"] for r in P.deadline_pair(day, pred)],
                         ["15 Dec 2026 (time not stated)", "28 Dec 2026 (time not stated)"])

    def test_a_replay(self):
        first = pair()
        eff, pred, shown = pair()
        P.check_display([dict(shown[0], label="Revised deadline"), dict(shown[1], label="Previous deadline")], eff, pred)
        self.assertEqual(digest(pair()), digest(first))


def pinned():
    """R37.25 Pin one issuer revision: the archive's third NIT-04 lot 02 version (13 June corrigendum)."""
    row = archive_revision("bsbccl-nit04-2026", "02", 3)
    return {"lot": row["lot"], "deadline": row["deadline"], "citation": row["evidence"]["citation"]}


class TestR37_25(unittest.TestCase):
    """R37.25 Every public surface agrees with the pinned issuer deadline; a stale card is reported."""

    def test_a_original(self):
        issuer = pinned()
        self.assertEqual((issuer["lot"], issuer["deadline"]), ("02", "2026-06-22T15:00"))
        got = P.compare_surfaces(issuer, P.render("bsbccl-nit04-2026", "02", "2026-06-22T15:00"))
        self.assertEqual((got["agree"], got["mismatches"]), (True, []))

    def test_b_changed(self):
        issuer = pinned()
        surfaces = P.render("bsbccl-nit04-2026", "02", "2026-06-22T15:00")
        surfaces["card"] = P.render("bsbccl-nit04-2026", "02", "2026-06-15T15:00")["card"]
        got = P.compare_surfaces(issuer, surfaces)
        self.assertEqual(got["mismatches"], [{"surface": "card", "field": "deadline", "expected": "2026-06-22T15:00",
                                              "got": "2026-06-15T15:00"}])
        self.assertEqual(P.read_surface("api", surfaces["api"]), {"lot": "02", "deadline": "2026-06-22T15:00"})
        self.assertEqual(P.read_surface("detail", surfaces["detail"]), {"lot": "02", "deadline": "2026-06-22T15:00"})
        wrong_lot = dict(surfaces, card=P.render("bsbccl-nit04-2026", "02", "2026-06-22T15:00")["card"],
                         detail=P.render("bsbccl-nit04-2026", "01", "2026-06-22T15:00")["detail"])
        self.assertEqual(P.compare_surfaces(issuer, wrong_lot)["mismatches"],
                         [{"surface": "detail", "field": "lot", "expected": "02", "got": "01"}])

    def test_a_replay(self):
        first = P.compare_surfaces(pinned(), P.render("bsbccl-nit04-2026", "02", "2026-06-22T15:00"))
        P.compare_surfaces(pinned(), P.render("bsbccl-nit04-2026", "02", "2026-06-15T15:00"))
        again = P.compare_surfaces(pinned(), P.render("bsbccl-nit04-2026", "02", "2026-06-22T15:00"))
        self.assertEqual(digest(again), digest(first))


class TestGroupR37_5(unittest.TestCase):
    """R37-5 A failed index update makes card/API disagreement visible, never silent; replay is unchanged."""

    def scenario(self, root, name):
        s, idx = indexed()
        s.commit(R2)
        failed = idx.consume(s, event(s, "r2"), fail=True)
        during = P.surface_state(s, idx, "TND-1", "P2")
        surfaces = P.render("TND-1", "P2", s.effective("TND-1", "P2")["deadline"])
        surfaces["card"] = P.render("TND-1", "P2", idx.rows[("TND-1", "P2")]["deadline"])["card"]
        seen = P.compare_surfaces({"lot": "P2", "deadline": "2026-12-20T15:00"}, surfaces)["mismatches"]
        retried = idx.consume(s, event(s, "r2"))
        after = P.surface_state(s, idx, "TND-1", "P2")
        # Variant: the event was acknowledged but the card copy still holds the old date (lost write).
        lost_s, lost_idx = indexed()
        lost_s.commit(R2)
        lost_idx.consume(lost_s, event(lost_s, "r2"))
        lost_idx.rows[("TND-1", "P2")]["deadline"] = "2026-12-15T15:00"
        with self.assertRaises(Rejected) as silent:
            P.surface_state(lost_s, lost_idx, "TND-1", "P2")
        db = root + f"/{name}.sqlite"
        archive_store(db, 2)
        pending = archive_store(db, 3, faults=[dict(position=1, fail="temporary")])
        drained = index_projection(dict(revisions=[], drain=True), database=db)
        reuse = {"pending": [w["status"] for w in pending["writes"]], "withheld": pending["counts"]["withheld"],
                 "served": [d["deadline"] for d in pending["documents"]],
                 "drained": [(d["revision"], d["deadline"]) for d in drained["documents"]]}
        return {"failed": failed, "during": during, "seen": seen, "silent": silent.exception.reason,
                "retried": retried, "after": after, "pending": [e["event"] for e in s.events(pending_only=True)],
                "reuse": reuse}

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            got = self.scenario(root, "first")
            self.assertEqual(got["failed"], [("P2", "failed")])
            self.assertEqual((got["during"]["state"], got["during"]["api"], got["during"]["card"], got["during"]["events"]),
                             ("index_pending", "2026-12-20T15:00", "2026-12-15T15:00", ["ev-r2"]))
            self.assertEqual(got["during"]["warning"], "Deadline update pending; check the detail page")
            self.assertEqual(got["seen"], [{"surface": "card", "field": "deadline", "expected": "2026-12-20T15:00",
                                            "got": "2026-12-15T15:00"}])
            self.assertEqual(got["silent"], "silent_mismatch")
            self.assertEqual((got["retried"], got["after"]["state"], got["pending"]),
                             ([("P2", "upserted")], "consistent", []))
            self.assertEqual(got["reuse"], {"pending": ["pending"], "withheld": 1, "served": [],
                                            "drained": [(3, "2026-06-22T15:00")]})
            diff = {"TND-1/P2": ["2026-12-15T15:00", "2026-12-20T15:00"], "during_failure": got["during"]["state"]}
            record = PrivateRecord(root)
            self.assertEqual([record.write("r37-5-diff", diff),
                              record.write("r37-5-review", {"check": "R37-5", "reviewer": "builder-only",
                                                            "diff": digest(diff)})], [True, True])
            again = self.scenario(root, "again")
            self.assertEqual(digest(again), digest(got))
            self.assertFalse(record.write("r37-5-diff", diff))
            self.assertEqual(record.names(), ["r37-5-diff", "r37-5-review"])


if __name__ == "__main__":
    unittest.main()
