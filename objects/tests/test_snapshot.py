"""A snapshot survives the writer. It cannot grant or renew access."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from objects import check_snapshot, save_snapshot, snapshot
from objects.fixtures import BODY, CHECK, END, fixture


class SnapshotTests(TestCase):
    def setUp(self):
        private = TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.root = Path(private.name)
        self.dest = self.root / "snapshot"
        self.panel = fixture(7)

    def save(self):
        self.receipt = save_snapshot(self.panel, self.dest, at=CHECK)
        self.pin = self.receipt["snapshot_sha256"]
        self.body = self.dest / ("sha256:" + sha256(BODY).hexdigest())

    def check(self, at=CHECK):
        return check_snapshot(self.dest, expected_sha256=self.pin, at=at)

    def test_read_only_restart(self):
        self.save()
        self.assertEqual(self.body.read_bytes(), BODY)
        self.assertEqual(self.dest.stat().st_mode & 0o777, 0o700)
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o400 for p in self.dest.iterdir()))
        ledger = json.loads((self.dest / "ledger.json").read_bytes())
        self.assertNotIn("body_b64", json.dumps(ledger))
        a, b = ledger["references"]
        self.assertEqual(a["key"], b["key"])
        self.assertNotEqual(a["scope"]["source_key"], b["scope"]["source_key"])
        self.assertNotEqual(a["policy_sha256"], b["policy_sha256"])
        self.assertEqual(self.receipt["references"], 2)
        self.assertEqual(self.receipt["objects"], 1)
        self.assertFalse(self.receipt["download_allowed"] or self.receipt["publication_allowed"])
        before = {p.name: p.stat().st_mtime_ns for p in self.dest.iterdir()}
        program = ("import json, sys; from objects import check_snapshot; "
                   "print(json.dumps(check_snapshot(sys.argv[1], expected_sha256=sys.argv[2], "
                   "at='2026-04-07T17:00:00Z')))")
        child = subprocess.run([sys.executable, "-B", "-c", program, str(self.dest), self.pin],
                               cwd=snapshot.ROOT, check=True, capture_output=True)
        self.assertEqual(json.loads(child.stdout), self.receipt)
        self.assertEqual(before, {p.name: p.stat().st_mtime_ns for p in self.dest.iterdir()})

    def test_snapshot_requires_one_exclusive_destination(self):
        def attempt(_):
            try:
                return save_snapshot(self.panel, self.dest, at=CHECK)
            except FileExistsError:
                return None
        with ThreadPoolExecutor(max_workers=2) as workers:
            outcomes = list(workers.map(attempt, [1, 2]))
        result, = [r for r in outcomes if r is not None]
        self.assertEqual(result, check_snapshot(self.dest, expected_sha256=result["snapshot_sha256"], at=CHECK))

    def test_reject_paths_and_unsafe_parent(self):
        alias = self.root / "alias"
        alias.symlink_to(self.root)
        public = self.root / "shared"
        public.mkdir()
        public.chmod(0o755)
        for path in (alias / "snapshot", public / "snapshot", snapshot.ROOT / "snapshot",
                     Path("relative"), self.root / ".." / "snapshot"):
            with self.assertRaises((OSError, ValueError)):
                save_snapshot(self.panel, path, at=CHECK)
        self.assertFalse(self.dest.exists())

    def test_unsafe_and_missing_content(self):
        self.save()
        self.body.chmod(0o600)
        with self.assertRaises(ValueError):
            self.check()
        self.body.write_bytes(BODY[::-1])
        self.body.chmod(0o400)
        with self.assertRaises(ValueError):
            self.check()
        self.body.unlink()
        with self.assertRaises(ValueError):
            self.check()
        outside = self.root / "copy"
        outside.write_bytes(BODY)
        outside.chmod(0o400)
        self.body.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.check()

    def test_modified_ledger_and_marker_cannot_repin(self):
        self.save()
        ledger, marker = self.dest / "ledger.json", self.dest / "COMPLETE"
        raw = ledger.read_bytes().replace(b'"water"', b'"other"')
        self.assertNotEqual(sha256(raw).hexdigest(), self.pin)
        for path, data in [(ledger, raw), (marker, sha256(raw).hexdigest().encode())]:
            path.chmod(0o600)
            path.write_bytes(data)
            path.chmod(0o400)
        with self.assertRaises(ValueError):
            self.check()

    def test_interrupted_commit_never_usable(self):
        original = snapshot._write

        def fail(folder, name, raw):
            original(folder, name, raw)
            if name == "COMPLETE":
                raise OSError("interrupted")
        with patch.object(snapshot, "_write", side_effect=fail), self.assertRaises(OSError):
            self.save()
        self.pin = sha256((self.dest / "ledger.json").read_bytes()).hexdigest()
        self.assertFalse((self.dest / "COMPLETE").exists())
        with self.assertRaises(ValueError):
            self.check()
        with self.assertRaises(FileExistsError):
            self.save()

    def test_reject_unavailable_uncommitted_and_expired(self):
        for case in (2, 5, 10, 11, 13, 15, 16, 21, 22, 24, 25):
            panel = fixture(case)
            with self.subTest(case=case), self.assertRaises(ValueError):
                save_snapshot(panel, self.dest, at=max(CHECK, panel["steps"][-1]["at"]))
            self.assertFalse(self.dest.exists())
        with self.assertRaises(ValueError):
            save_snapshot(self.panel, self.dest, at=END)
        self.assertFalse(self.dest.exists())

    def test_shortest_scope_limits_integrity_window(self):
        early = "2026-04-07T12:00:05Z"
        self.panel["sources"][1]["policy"]["snapshots"][0]["rules"][0]["end"] = early
        self.save()
        self.assertEqual(self.receipt["verify_before"], early)
        self.assertEqual(self.check(), self.receipt)
        for at in (early, "2026-04-07T12:00:02Z", END):
            with self.assertRaises(ValueError):
                self.check(at)
