from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from frontier import Frontier
from frontier.tests.test_model import JOB


class LocalQueue(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "frontier.sqlite"
        self.time = datetime.fromisoformat(JOB["window"])

    def open(self):
        return Frontier(self.path, clock=lambda: self.time)


class Persistence(LocalQueue):
    def test_ten_simultaneous_submissions_restart_then_tomorrow(self):
        barrier = Barrier(10, timeout=10)

        def submit(_):
            barrier.wait()
            return self.open().enqueue(JOB)

        with ThreadPoolExecutor(max_workers=10) as pool:
            receipts = list(pool.map(submit, range(10)))
        self.assertEqual(sum(item["inserted"] for item in receipts), 1)
        reopened = self.open()
        self.assertEqual(reopened.snapshot(), [receipts[0]["job"]])
        self.assertFalse(reopened.enqueue(JOB)["inserted"])
        next_window = dict(JOB, window="2026-01-02T00:00:00Z")
        self.assertTrue(reopened.enqueue(next_window)["inserted"])
        rows = self.open().snapshot()
        self.assertEqual([row["window"] for row in rows], [JOB["window"], next_window["window"]])
        self.assertEqual(len({r["key"] for r in rows}), 2)

    def test_repeated_instruction_cannot_overwrite_evidence_or_times(self):
        queue = self.open()
        receipt = queue.enqueue(dict(JOB, transient_url="https://cache.example/get?discard=secret"))
        for change in (dict(request="notice"), dict(entry="https://board.example/other"),
                       dict(expires="2026-01-02T00:00:00Z"), dict(earliest="2026-01-01T10:00:00Z")):
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                queue.enqueue(dict(JOB, **change))
        self.assertEqual(queue.snapshot(), [receipt["job"]])
        self.assertNotIn(b"discard", self.path.read_bytes())

    def test_boundary_retained_across_restart_and_clock_regression_rejected(self):
        queue = self.open()
        queue.enqueue(JOB)
        self.time = datetime.fromisoformat(JOB["expires"])
        self.assertEqual(self.open().snapshot()[0]["state"], "expired")
        self.assertFalse(queue.enqueue(JOB)["inserted"])
        self.assertEqual(queue.enqueue(dict(JOB, target="R2"))["job"]["state"], "expired")
        self.time = datetime.fromisoformat(JOB["window"])
        with self.assertRaisesRegex(ValueError, "backwards"):
            self.open().snapshot()
        self.time = self.time.replace(tzinfo=None)
        with self.assertRaises(ValueError):
            queue.snapshot()

    def test_worker_rechecks_file_when_reopening_between_transactions(self):
        queue = self.open()
        os.chmod(self.path, 0o644)
        with self.assertRaises(ValueError):
            queue.enqueue(JOB)
        os.chmod(self.path, 0o600)
        self.path.rename(self.path.with_suffix(".previous"))
        self.open()
        with self.assertRaisesRegex(ValueError, "replaced"):
            queue.enqueue(JOB)

    def test_private_file_and_refusal_of_indirect_or_unrelated_files(self):
        self.open()
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        link = self.path.with_suffix(".link")
        link.symlink_to(self.path)
        with self.assertRaises(ValueError):
            Frontier(link)
        os.chmod(self.path, 0o644)
        with self.assertRaises(ValueError):
            self.open()
        other = self.path.with_suffix(".other")
        other.touch(mode=0o600)
        db = sqlite3.connect(other)
        db.execute("CREATE TABLE unrelated(x INTEGER)")
        db.close()
        original = other.read_bytes()
        with self.assertRaises(ValueError):
            Frontier(other)
        self.assertEqual(other.read_bytes(), original)
