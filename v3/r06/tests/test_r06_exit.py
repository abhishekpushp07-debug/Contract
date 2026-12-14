"""R06 exit: offline second-checkout reproduction plus the prerequisite and private-evidence gate."""
import tempfile
import unittest
from pathlib import Path

from v3.r06 import exit_check as E
from v3.r06.common import commit_all, digest, git, init_repo, rev, write_files

RESTRICTED = {"RST-SYN-DB": {"storage": "restricted", "checkpoint": "CKPT-SYN-7", "synthetic": True}}
PRIVATE = {"bihar-overlay": "CKPT-SYN-7", "archive-db": "CKPT-SYN-7"}


class TestExitR06(unittest.TestCase):
    """R06-exit A reviewer's second checkout reproduces the authorised revision; private parts stay separate."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.remote = init_repo(self.root / "authorised")
        write_files(self.remote, {"app/page.txt": "public archive (synthetic)\n", "README.txt": "synthetic\n"})
        commit = commit_all(self.remote, "authorised release (synthetic)", "2026-12-14T09:00:00+00:00")
        self.record = {"branch": "main", "commit": commit, "tree": rev(self.remote, "HEAD^{tree}")}

    def test_second_checkout_reproduces(self):
        out = E.reproduce_release(self.record, self.remote, self.root / "second")
        self.assertEqual((out["decision"], out["tree"], out["problems"]), ("reproduced", self.record["tree"], []))
        self.assertEqual(out["tree"], EXIT_TREE)
        again = E.reproduce_release(self.record, self.remote, self.root / "third")
        self.assertEqual(again, out)  # independent replay, same result
        moved = dict(self.record, commit="0" * 40)
        self.assertEqual(E.reproduce_release(moved, self.remote, self.root / "fourth"),
                         {"decision": "blocked", "reason": "remote-commit-mismatch"})

    def test_private_components_accounted_separately(self):
        evidence = [{"kind": "public-build-log", "ref": "log", "component": "archive-db"},
                    {"kind": "private-restore-receipt", "ref": "RST-SYN-DB", "component": "archive-db",
                     "digest": digest(RESTRICTED["RST-SYN-DB"])}]
        out = E.account_private(PRIVATE, evidence, RESTRICTED)
        self.assertEqual(out, {"archive-db": "private-recovery-verified", "bihar-overlay": "not-satisfied"})

    def test_gate(self):
        public = E.reproduce_release(self.record, self.remote, self.root / "second")
        ok = {"archive-db": "private-recovery-verified", "bihar-overlay": "private-recovery-verified"}
        passed = {"R04-exit": "offline-pass", "R05-exit": "offline-pass"}
        self.assertEqual(E.exit_status(public, ok, passed, "synthetic grant", reviewer="synthetic reviewer"),
                         {"status": "offline-pass", "missing": []})
        pending = E.exit_status(public, ok, dict(passed, **{"R05-exit": "not-started"}), "synthetic grant",
                                reviewer="synthetic reviewer")
        self.assertEqual(pending, {"status": "field-pending", "missing": ["R05-exit:not-started"]})
        failed = E.exit_status({"decision": "blocked", "reason": "remote-commit-mismatch"}, ok, passed, "g", "r")
        self.assertEqual(failed["status"], "fail")

    def test_real_records_keep_exit_field_pending(self):
        prereq = E.read_prerequisites()
        self.assertEqual(sorted(prereq), ["R04-exit", "R05-exit"])
        public = E.reproduce_release(self.record, self.remote, self.root / "second")
        out = E.exit_status(public, {"bihar-overlay": "not-satisfied"}, prereq, release_rights=None)
        self.assertEqual(out["status"], "field-pending")
        self.assertIn("release-rights", out["missing"])
        self.assertIn("private:bihar-overlay", out["missing"])
        self.assertEqual(git(self.remote, "rev-list", "--count", "HEAD").stdout.strip(), "1")


EXIT_TREE = "bdb5b21fa80653137e8bb8b5c937aff0e89a156d"

if __name__ == "__main__":
    unittest.main()
