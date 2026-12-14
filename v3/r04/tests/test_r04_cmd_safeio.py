"""R04.14: unit checks of the shared safeio helper on disposable synthetic files."""
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock

import safeio

SYNTHETIC = True
MARK = b"synthetic prior receipt\n"


class TestSafeIO(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="r04io-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def listing(self, root):
        return sorted(p.relative_to(root).as_posix() for p in Path(root).rglob("*"))

    def pair(self, root, first=b"first\n", second=b"second\n"):
        return safeio.Plan(root).add("P001.10/r.json", first).add("P001.11/r.json", second)

    def test_pair_publishes_both_ids_planned_first(self):
        plan = self.pair(self.root / "out")
        self.assertEqual(plan.ids(), ["P001.10/r.json", "P001.11/r.json"])
        self.assertEqual(plan.publish(), ["P001.10/r.json", "P001.11/r.json"])
        self.assertEqual(self.listing(self.root / "out"), ["P001.10", "P001.10/r.json", "P001.11", "P001.11/r.json"])
        self.assertEqual(oct((self.root / "out" / "P001.10" / "r.json").stat().st_mode & 0o777), "0o600")

    def test_occupied_destination_keeps_bytes_and_leaves_nothing(self):
        out = self.root / "out"
        (out / "P001.11").mkdir(parents=True)
        (out / "P001.11" / "r.json").write_bytes(MARK)
        for _ in range(2):
            with self.assertRaises(safeio.SafeIOError) as caught:
                self.pair(out).publish()
            self.assertEqual(caught.exception.code, "destination-occupied")
        self.assertEqual(self.listing(out), ["P001.11", "P001.11/r.json"])
        self.assertEqual((out / "P001.11" / "r.json").read_bytes(), MARK)

    def test_late_collision_removes_only_this_runs_files(self):
        out = self.root / "out"

        def competitor(plan):
            (out / "P001.11" / "r.json").write_bytes(MARK)

        with mock.patch.object(safeio, "BEFORE_PUBLISH", competitor):
            with self.assertRaises(safeio.SafeIOError):
                self.pair(out).publish()
        self.assertEqual(self.listing(out), ["P001.11", "P001.11/r.json"])
        self.assertEqual((out / "P001.11" / "r.json").read_bytes(), MARK)

    def test_rollback_spares_a_replaced_name(self):
        out = self.root / "out"

        def swap_after_first(plan):
            # A competitor that wins P001.11 after staging; P001.10 is published then rolled back.
            (out / "P001.11" / "r.json").write_bytes(MARK)

        with mock.patch.object(safeio, "BEFORE_PUBLISH", swap_after_first):
            with self.assertRaises(safeio.SafeIOError):
                self.pair(out, b"x\n", b"y\n").publish()
        self.assertFalse((out / "P001.10").exists())
        self.assertFalse(any(p.name.startswith(safeio.STAGE_PREFIX) for p in out.rglob("*")))

    def test_links_in_parent_or_leaf_are_rejected(self):
        real = self.root / "real"
        real.mkdir()
        (self.root / "link").symlink_to(real, target_is_directory=True)
        for target in (self.root / "link" / "run", self.root / "link"):
            with self.assertRaises(safeio.SafeIOError) as caught:
                self.pair(target).publish()
            self.assertEqual(caught.exception.code, "linked-path")
        self.assertEqual(list(real.iterdir()), [])
        (real / "in.json").write_bytes(b"{}")
        (self.root / "leaf.json").symlink_to(real / "in.json")
        for source in (self.root / "link" / "in.json", self.root / "leaf.json"):
            with self.assertRaises(safeio.SafeIOError) as caught:
                safeio.read_input(source)
            self.assertEqual(caught.exception.code, "linked-path")
        self.assertEqual(safeio.read_input(real / "in.json"), b"{}")

    def test_bounded_bytes_and_regular_files(self):
        path = self.root / "in.json"
        path.write_bytes("क".encode() * 2)
        self.assertEqual(len(safeio.read_input(path, 6)), 6)
        with self.assertRaises(safeio.SafeIOError) as caught:
            safeio.read_input(path, 5)
        self.assertEqual(caught.exception.code, "input-too-large")
        with self.assertRaises(safeio.SafeIOError) as caught:
            safeio.read_input(self.root)
        self.assertIn(caught.exception.code, ("input-not-regular", "io-error:EISDIR"))

    def test_names_and_codes_hold_no_paths(self):
        for bad in ("../x.json", ".hidden", "a/../b", ""):
            with self.assertRaises(safeio.SafeIOError) as caught:
                safeio.Plan(self.root).add(bad, b"x")
            self.assertEqual(caught.exception.code, "invalid-name")
        error = OSError(2, "No such file or directory", str(self.root / "secret.json"))
        self.assertEqual(safeio.describe(error), "io-error:ENOENT")
        self.assertNotIn(str(self.root), safeio.describe(ValueError(f"bad {self.root}/x.json")))
        with self.assertRaises(safeio.SafeIOError) as caught:
            safeio.read_input(self.root / "missing" / "x.json")
        self.assertEqual(str(caught.exception), "missing-path")

    def test_identical_replay_modes(self):
        out = self.root / "out"
        self.pair(out).publish()
        inode = (out / "P001.10" / "r.json").stat().st_ino
        with self.assertRaises(FileExistsError):
            self.pair(out).publish()
        plan = safeio.Plan(out, identical="accept").add("P001.10/r.json", b"first\n").add("P001.11/r.json", b"second\n")
        self.assertEqual((plan.publish(), plan.written), (["P001.10/r.json", "P001.11/r.json"], []))
        self.assertEqual((out / "P001.10" / "r.json").stat().st_ino, inode)
        with self.assertRaises(safeio.DestinationOccupied):
            safeio.Plan(out, identical="accept").add("P001.10/r.json", b"first!\n").publish()
        # A directory unit refuses to complete a half pair, even when the remaining half is identical.
        half = safeio.Plan(out, "accept", "directory").add("P001.11/r.json", b"second\n").add("P001.11/s.json", b"x")
        with self.assertRaises(safeio.DestinationOccupied):
            half.publish()
        self.assertEqual(self.listing(out), ["P001.10", "P001.10/r.json", "P001.11", "P001.11/r.json"])

    def test_two_concurrent_writers_one_winner(self):
        out = self.root / "out"
        barrier = threading.Barrier(2)
        order = threading.Lock()
        results = {}

        def hook(plan):
            barrier.wait(timeout=10)
            order.acquire()

        def writer(name, data):
            try:
                self.pair(out, data, data).publish()
                results[name] = "published"
            except safeio.SafeIOError as error:
                results[name] = error.code
            finally:
                order.release()

        with mock.patch.object(safeio, "BEFORE_PUBLISH", hook):
            threads = [threading.Thread(target=writer, args=(n, n.encode())) for n in ("a", "b")]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)
        self.assertEqual(sorted(results.values()), ["destination-occupied", "published"])
        winner = next(n for n, r in results.items() if r == "published").encode()
        self.assertEqual({(out / c / "r.json").read_bytes() for c in ("P001.10", "P001.11")}, {winner})
        self.assertEqual(len(self.listing(out)), 4)


if __name__ == "__main__":
    unittest.main()
