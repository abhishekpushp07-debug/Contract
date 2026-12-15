"""R32 group 1 (private storage): A, B and A-prime runs on synthetic files in temporary folders."""
import hashlib
import os
from pathlib import Path
import stat
import tempfile
import unittest

from objects import reconcile
from objects.fixtures import request as object_request, source as object_source

from v3.r32 import fixtures as F
from v3.r32 import storage as S
from v3.r32.core import Rejected, digest, sha

BODY = (bytes(range(256)) * 782)[:199_986] + b"synthetic tail"  # 200,000 bytes: four 64 KiB chunks
URL = F.BASE + "nit-volume-1.pdf"
NOW = "2026-05-01T12:00:00Z"


def grant(expires_at, actions=("read", "process", "publish")):
    return dict(actions=list(actions), expires_at=expires_at)


class Temp(unittest.TestCase):
    def tmp(self):
        handle = tempfile.TemporaryDirectory()
        self.addCleanup(handle.cleanup)
        return Path(handle.name)


class TestR32_01(Temp):
    """R32.01 The recorded chunked digest is confirmed by an independent whole-file read."""

    def run_original(self):
        root = self.tmp()
        path = root / "nit.pdf"
        path.write_bytes(BODY)
        record = S.record_file(path)
        return path, record, S.confirm_file(path, record)

    def test_a_original(self):
        path, record, confirmed = self.run_original()
        self.assertEqual(len(BODY), 200_000)
        self.assertEqual(len(list(S.chunks(path))), 4)
        self.assertEqual(record["sha256"], hashlib.sha256(BODY).hexdigest())
        self.assertEqual(record["bytes"], 200_000)
        self.assertTrue(confirmed["confirmed"])

    def test_b_changed(self):
        path, full, _ = self.run_original()
        sibling = path.with_name("boq.xlsx")
        sibling.write_bytes(F.rates_xlsx())
        sibling_record = S.record_file(sibling)
        short = S.record_file(path, blocks=list(S.chunks(path))[:-1])  # last chunk dropped
        self.assertEqual(short["bytes"], 3 * 65536)
        self.assertNotEqual(short["sha256"], full["sha256"])
        with self.assertRaises(Rejected) as refused:
            S.confirm_file(path, short)
        self.assertEqual(refused.exception.reason, "digest_mismatch")
        self.assertEqual(refused.exception.detail["independent"], full["sha256"])
        self.assertEqual(refused.exception.detail["file_bytes"], 200_000)
        # Siblings: the complete record and another file still confirm; the bytes are untouched.
        self.assertTrue(S.confirm_file(path, full)["confirmed"])
        self.assertTrue(S.confirm_file(sibling, sibling_record)["confirmed"])
        self.assertEqual(path.read_bytes(), BODY)

    def test_a_replay(self):
        _, first, _ = self.run_original()
        path, _, _ = self.run_original()
        with self.assertRaises(Rejected):
            S.confirm_file(path, S.record_file(path, blocks=list(S.chunks(path))[:-1]))
        _, again, confirmed = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertTrue(confirmed["confirmed"])


class TestR32_02(Temp):
    """R32.02 A replaced file at the same URL keeps the earlier immutable content reference."""

    V1 = F.plain_pdf(1)
    V2 = F.plain_pdf(2)

    def run_original(self):
        store = S.ContentStore(self.tmp())
        first = store.observe("cap-1", URL, self.V1, "2026-04-07T10:00:00Z")
        return store, first

    def test_a_original(self):
        store, first = self.run_original()
        self.assertEqual(store.versions(URL), [first])
        self.assertEqual(first["sha256"], sha(self.V1))
        self.assertEqual(store.open_version(first), self.V1)
        self.assertEqual(store.writes, 1)

    def test_b_changed(self):
        store, first = self.run_original()
        other = store.observe("cap-9", F.BASE + "boq.xlsx", F.rates_xlsx(), "2026-04-07T10:05:00Z")
        old_path = store.path("private-retained", first["sha256"])
        inode = old_path.stat().st_ino
        second = store.observe("cap-2", URL, self.V2, "2026-04-09T10:00:00Z")  # same URL, new bytes
        versions = store.versions(URL)
        self.assertEqual([v["capture_id"] for v in versions], ["cap-1", "cap-2"])
        self.assertEqual(versions[0]["sha256"], sha(self.V1))
        self.assertEqual(second["sha256"], sha(self.V2))
        self.assertEqual(store.open_version(versions[0]), self.V1)
        self.assertEqual(store.open_version(versions[1]), self.V2)
        self.assertEqual((old_path.stat().st_ino, old_path.read_bytes()), (inode, self.V1))
        self.assertEqual(stat.S_IMODE(old_path.stat().st_mode), 0o444)  # stored read-only
        with self.assertRaises(Rejected) as refused:
            store.observe("cap-1", URL, self.V2, "2026-04-07T10:00:00Z")
        self.assertEqual(refused.exception.reason, "capture_conflict")
        # Sibling: the other URL's single version is unchanged.
        self.assertEqual(store.versions(F.BASE + "boq.xlsx"), [other])
        self.assertEqual(store.writes, 3)

    def test_a_replay(self):
        _, first = self.run_original()
        store, _ = self.run_original()
        store.observe("cap-2", URL, self.V2, "2026-04-09T10:00:00Z")
        store, again = self.run_original()
        repeat = store.observe("cap-1", URL, self.V1, "2026-04-07T10:00:00Z")
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(repeat, again)
        self.assertEqual((len(store.observations), store.writes), (1, 1))


class TestR32_03(Temp):
    """R32.03 Identical bytes share one object; each source keeps its own grant."""

    BYTES = F.plain_pdf(3)

    def run_original(self, mirror_expiry="2026-06-30T00:00:00Z"):
        store = S.ContentStore(self.tmp())
        board = store.attach("board", self.BYTES, "private-retained", grant("2026-06-30T00:00:00Z"))
        mirror = store.attach("mirror", self.BYTES, "private-retained", grant(mirror_expiry))
        return store, board, mirror

    def test_a_original(self):
        store, board, mirror = self.run_original()
        self.assertEqual(store.writes, 1)
        self.assertEqual(board["sha256"], mirror["sha256"])
        self.assertEqual(len(list((store.root / "objects" / "private-retained").iterdir())), 1)
        self.assertEqual([store.decide(s, "read", NOW)["allowed"] for s in ("board", "mirror")], [True, True])

    def test_b_changed(self):
        _, board_a, _ = self.run_original()
        store, board, mirror = self.run_original(mirror_expiry="2026-05-10T00:00:00Z")  # shorter grant
        self.assertEqual(store.writes, 1)  # still one shared object
        self.assertEqual((board["expires_at"], mirror["expires_at"]),
                         ("2026-06-30T00:00:00Z", "2026-05-10T00:00:00Z"))
        later = "2026-05-15T00:00:00Z"
        self.assertEqual(store.decide("board", "read", later)["reason"], "granted")
        self.assertEqual(store.decide("mirror", "read", later)["reason"], "retention_expired")
        # Sibling: the board reference is unchanged; an incompatible policy gets its own object.
        self.assertEqual(board, board_a)
        store.attach("scratch", self.BYTES, "private-transient", grant("2026-05-02T00:00:00Z"))
        self.assertEqual(store.writes, 2)
        with self.assertRaises(Rejected) as refused:
            store.attach("mirror", self.BYTES, "private-retained", grant("2026-07-01T00:00:00Z"))
        self.assertEqual(refused.exception.reason, "source_conflict")

    def test_a_replay(self):
        _, board, mirror = self.run_original()
        self.run_original(mirror_expiry="2026-05-10T00:00:00Z")
        store, board2, mirror2 = self.run_original()
        again = store.attach("mirror", self.BYTES, "private-retained", grant("2026-06-30T00:00:00Z"))
        self.assertEqual(digest([board2, mirror2]), digest([board, mirror]))
        self.assertEqual((again, store.writes, len(store.refs)), (mirror2, 1, 2))


class TestR32_04(Temp):
    """R32.04 One source's retention expiry ends access through that source only."""

    BYTES = F.plain_pdf(2)

    def run_original(self):
        store = S.ContentStore(self.tmp())
        store.attach("board", self.BYTES, "private-retained", grant("2026-07-31T00:00:00Z"))
        store.attach("mirror", self.BYTES, "private-retained", grant("2026-05-31T00:00:00Z"))
        store.attach("annex", F.rates_xlsx(), "private-retained", grant("2026-12-31T00:00:00Z"))
        return store, [store.read(s, NOW) for s in ("board", "mirror")], store.sweep(NOW)

    def test_a_original(self):
        store, reads, removed = self.run_original()
        self.assertEqual(reads, [self.BYTES, self.BYTES])
        self.assertEqual(removed, [])
        self.assertTrue(store.path("private-retained", sha(self.BYTES)).exists())

    def test_b_changed(self):
        store, _, _ = self.run_original()
        later = "2026-06-15T00:00:00Z"  # past the mirror's deadline only
        with self.assertRaises(Rejected) as refused:
            store.read("mirror", later)
        self.assertEqual(refused.exception.reason, "retention_expired")
        self.assertEqual(store.read("board", later), self.BYTES)
        self.assertEqual(store.sweep(later), [])
        end = "2026-08-01T00:00:00Z"  # past the last permitted use
        removed = store.sweep(end)
        self.assertEqual(removed, [dict(policy="private-retained", sha256=sha(self.BYTES), at=end)])
        self.assertFalse(store.path("private-retained", sha(self.BYTES)).exists())
        with self.assertRaises(Rejected):
            store.read("board", end)
        # Sibling: the annex object with a later deadline survives and reads.
        self.assertEqual(store.read("annex", end), F.rates_xlsx())

    def test_a_replay(self):
        _, reads, removed = self.run_original()
        store, _, _ = self.run_original()
        store.sweep("2026-08-01T00:00:00Z")
        store, reads2, removed2 = self.run_original()
        self.assertEqual(digest([sha(r) for r in reads2]), digest([sha(r) for r in reads]))
        self.assertEqual((removed2, store.writes, store.removed), ([], 2, []))


class TestR32_05(Temp):
    """R32.05 A single flipped byte in a stored copy blocks reuse under the same filename."""

    BYTES = F.plain_pdf(2)

    def run_original(self):
        store = S.ContentStore(self.tmp())
        store.attach("board", self.BYTES, "private-retained", grant("2026-12-31T00:00:00Z"))
        store.attach("annex", F.rates_xlsx(), "private-retained", grant("2026-12-31T00:00:00Z"))
        return store, store.read("board", NOW)

    def test_a_original(self):
        store, data = self.run_original()
        self.assertEqual(sha(data), sha(self.BYTES))
        self.assertEqual(store.incidents, [])

    def test_b_changed(self):
        store, _ = self.run_original()
        target = store.path("private-retained", sha(self.BYTES))
        os.chmod(target, 0o644)
        damaged = bytearray(target.read_bytes())
        damaged[100] ^= 0x01
        target.write_bytes(bytes(damaged))
        self.assertEqual(target.name, sha(self.BYTES))  # filename unchanged
        with self.assertRaises(Rejected) as refused:
            store.read("board", NOW)
        self.assertEqual(refused.exception.reason, "integrity_mismatch")
        self.assertEqual(refused.exception.detail["actual"], sha(bytes(damaged)))
        self.assertEqual(len(store.incidents), 1)
        # Sibling: the other object still passes its check.
        self.assertEqual(store.read("annex", NOW), F.rates_xlsx())

    def test_a_replay(self):
        _, first = self.run_original()
        # B on its own store: one flipped byte is refused.
        store_b, _ = self.run_original()
        target = store_b.path("private-retained", sha(self.BYTES))
        os.chmod(target, 0o644)
        damaged = bytearray(target.read_bytes())
        damaged[100] ^= 0x01
        target.write_bytes(bytes(damaged))
        with self.assertRaises(Rejected):
            store_b.read("board", NOW)
        # Fresh replay of the untouched original.
        store, again = self.run_original()
        self.assertEqual(sha(again), sha(first))
        self.assertEqual((store.writes, store.incidents), (2, []))


class TestGroupR32_1(Temp):
    """R32-1 One stored object, two sources: the source without publish rights is refused publishing."""

    BYTES = b"%PDF-1.7\nSynthetic tender conditions\n%%EOF"

    def scenario(self):
        store = S.ContentStore(self.tmp())
        store.attach("board", self.BYTES, "private-retained", grant("2026-12-31T00:00:00Z"))
        store.attach("mirror", self.BYTES, "private-retained",
                     grant("2026-12-31T00:00:00Z", actions=("read", "process")))
        decisions = [store.decide(s, a, NOW) for s in ("board", "mirror") for a in ("read", "publish")]
        return store, decisions

    def test_group_check(self):
        store, decisions = self.scenario()
        self.assertEqual(store.writes, 1)
        self.assertEqual([(d["source_id"], d["action"], d["reason"]) for d in decisions], [
            ("board", "read", "granted"), ("board", "publish", "granted"),
            ("mirror", "read", "granted"), ("mirror", "publish", "not_granted")])
        self.assertEqual(len({d["sha256"] for d in decisions}), 1)
        # Independent cross-check with the existing object-reference module on the same idea.
        first = object_source("pier", "marine", "south", self.BYTES)
        second = object_source("field", "parks", "inland", self.BYTES, mirror=False)
        panel = dict(sources=[first, second], grace_seconds=300, ttl_seconds=45,
                     steps=[dict(op="acquire", at="2026-04-07T12:00:00Z", refs=["pier", "field"]),
                            object_request(first), object_request(second)])
        report = reconcile(panel, deliver=lambda ref, data: None)
        self.assertEqual(len(report["inventory"]["objects"]), 1)
        self.assertEqual([r["allowed"] for r in report["audit"]], [True, False])
        # Replay the original unchanged: same decisions, no new object.
        store2, again = self.scenario()
        self.assertEqual(digest(again), digest(decisions))
        self.assertEqual(store2.writes, 1)


if __name__ == "__main__":
    unittest.main()
