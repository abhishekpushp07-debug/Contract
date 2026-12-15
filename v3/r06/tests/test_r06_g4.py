"""R06 group 4 (remote verification): disposable upstream, local and published repositories; nothing is pushed."""
import tempfile
import unittest
from pathlib import Path

from v3.r06 import remote as M
from v3.r06.common import commit_all, git, init_repo, rev, write_files

NOW = "2026-12-14T12:00:00Z"


class World:
    """Synthetic upstream (stands in for the remote), a reviewer's local clone and a candidate commit."""

    def __init__(self, root):
        self.root = Path(root)
        self.upstream = init_repo(self.root / "upstream")
        write_files(self.upstream, {"README.txt": "synthetic archive\n", "app/main.py": "VERSION = 1\n"})
        self.base = commit_all(self.upstream, "base (synthetic)", "2026-12-01T10:00:00+00:00")
        self.local = self.root / "local"
        git(self.root, "clone", "-q", "--no-local", str(self.upstream), str(self.local))
        write_files(self.local, {"app/main.py": "VERSION = 2\n", "docs/CHANGES.txt": "v2 (synthetic)\n"})
        self.candidate = commit_all(self.local, "release candidate", "2026-12-10T10:00:00+00:00")
        self.record = {"id": "REL-SYN-1", "branch": "main", "candidate": self.candidate,
                       "reviewed_tip": self.base, "valid_from": "2026-12-14T00:00:00Z",
                       "valid_until": "2026-12-21T00:00:00Z", "authority": "synthetic release grant"}
        self.approval = {p: rev(self.local, f"{self.candidate}:{p}") for p in ("app/main.py", "docs/CHANGES.txt")}

    def advance_upstream(self):
        """Someone else lands a commit on the remote after review (made directly in the upstream, no push)."""
        write_files(self.upstream, {"README.txt": "synthetic archive, edited later\n"})
        return commit_all(self.upstream, "later remote change", "2026-12-12T10:00:00+00:00")

    def observed(self):
        return M.tip_from(M.ls_remote(self.upstream, "main"), "main")

    def published(self):
        """A bare copy of the local candidate standing in for the remote after an authorised publication."""
        target = self.root / "published.git"
        git(self.root, "clone", "-q", "--bare", "--no-local", str(self.local), str(target))
        return target


class _Tmp(unittest.TestCase):
    def world(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return World(tmp.name)


class TestR06_16(_Tmp):
    """R06.16 A remote tip that moved after review, or a missing release record, blocks the proposal."""

    def test_a_original(self):
        w = self.world()
        out = M.check_publication(w.record, w.candidate, "main", w.observed(), NOW)
        self.assertEqual((out["decision"], out["reasons"], out["observed_tip"]), ("may-propose", [], BASE))

    def test_b_changed(self):
        w = self.world()
        record = dict(w.record)
        later = w.advance_upstream()
        out = M.check_publication(w.record, w.candidate, "main", w.observed(), NOW)
        self.assertEqual((out["decision"], out["reasons"], out["observed_tip"]),
                         ("blocked", ["unexpected-remote-tip"], later))
        self.assertEqual(w.record, record)  # the release record is not rewritten
        self.assertEqual(rev(w.local, "HEAD"), w.candidate)  # sibling: candidate unchanged
        self.assertEqual(M.check_publication(None, w.candidate, "main", BASE, NOW)["reasons"],
                         ["no-release-authority"])
        gate = lambda rec, cand=w.candidate, branch="main": M.check_publication(rec, cand, branch, BASE, NOW)
        self.assertEqual(gate(dict(w.record, authority=""))["reasons"], ["no-release-authority"])
        self.assertEqual(gate(dict(w.record, valid_until="2026-12-13T00:00:00Z"))["reasons"],
                         ["authority-not-valid-now"])
        self.assertEqual(gate(dict(w.record, valid_from="2026-12-15T00:00:00Z"))["reasons"],
                         ["authority-not-valid-now"])
        self.assertEqual(gate(w.record, branch="release")["reasons"], ["scope-branch-mismatch"])
        self.assertEqual(gate(w.record, cand=w.base)["reasons"], ["candidate-mismatch"])
        self.assertEqual(gate(w.record)["decision"], "may-propose")  # the reviewed tip with the real record

    def test_a_replay(self):
        w = self.world()
        first = M.check_publication(w.record, w.candidate, "main", w.observed(), NOW)
        M.check_publication(w.record, w.candidate, "main", "f" * 40, NOW)
        again = M.check_publication(w.record, w.candidate, "main", w.observed(), NOW)
        self.assertEqual(again, first)
        self.assertEqual(again["digest"], A16_DIGEST)


class TestR06_17(_Tmp):
    """R06.17 Sibling commits from a common base fail the ancestry check and no ref is rewritten."""

    def test_a_original(self):
        w = self.world()
        self.assertEqual(M.fast_forward_possible(w.local, w.observed(), w.candidate),
                         {"decision": "fast-forward", "rewrote": False})

    def test_b_changed(self):
        w = self.world()
        sibling = w.advance_upstream()
        git(w.local, "fetch", "-q", "origin")
        refs = git(w.local, "for-each-ref").stdout
        out = M.fast_forward_possible(w.local, sibling, w.candidate)
        self.assertEqual(out, {"decision": "divergent", "rewrote": False})
        self.assertEqual(git(w.local, "for-each-ref").stdout, refs)
        self.assertEqual(rev(w.upstream, "HEAD"), sibling)  # the remote history is left as it is
        self.assertEqual(M.fast_forward_possible(w.local, w.base, w.candidate)["decision"], "fast-forward")

    def test_a_replay(self):
        w = self.world()
        first = M.fast_forward_possible(w.local, w.observed(), w.candidate)
        M.fast_forward_possible(w.local, w.candidate, w.base)
        self.assertEqual(M.fast_forward_possible(w.local, w.observed(), w.candidate), first)


class TestR06_18(_Tmp):
    """R06.18 An extra generated file in the outgoing diff falls outside the current approval."""

    def test_a_original(self):
        w = self.world()
        out = M.dry_run(w.local, w.base, w.candidate, w.approval)
        self.assertEqual((out["decision"], [r[:2] for r in out["outgoing"]]),
                         ("within-approval", [["M", "app/main.py"], ["A", "docs/CHANGES.txt"]]))

    def test_b_changed(self):
        w = self.world()
        before = M.dry_run(w.local, w.base, w.candidate, w.approval)
        write_files(w.local, {"build/generated.json": "{\"synthetic\": true}\n"})
        extra = commit_all(w.local, "generated output", "2026-12-11T10:00:00+00:00")
        out = M.dry_run(w.local, w.base, extra, w.approval)
        self.assertEqual((out["decision"], out["uncovered"]), ("blocked", ["build/generated.json"]))
        self.assertEqual([r for r in out["outgoing"] if r[1] != "build/generated.json"], before["outgoing"])
        # An approved path edited after approval carries a blob the approval does not cover.
        w2 = self.world()
        write_files(w2.local, {"app/main.py": "VERSION = 3\n"})
        edited = commit_all(w2.local, "edit after approval", "2026-12-11T10:00:00+00:00")
        out = M.dry_run(w2.local, w2.base, edited, w2.approval)
        self.assertEqual((out["decision"], out["uncovered"]), ("blocked", ["app/main.py"]))
        self.assertEqual([r[:2] for r in out["outgoing"]], [["M", "app/main.py"], ["A", "docs/CHANGES.txt"]])

    def test_a_replay(self):
        w = self.world()
        first = M.dry_run(w.local, w.base, w.candidate, w.approval)
        M.dry_run(w.local, w.base, w.candidate, {})
        again = M.dry_run(w.local, w.base, w.candidate, w.approval)
        self.assertEqual(again, first)
        self.assertEqual(again["digest"], A18_DIGEST)


class TestR06_19(_Tmp):
    """R06.19 A remote commit sharing only the short prefix of the recorded release commit is refused."""

    def test_a_original(self):
        w = self.world()
        out = M.read_back(M.ls_remote(w.published(), "main"), "main", w.candidate)
        self.assertEqual(out, {"decision": "exact-match", "remote": CANDIDATE})

    def test_b_changed(self):
        w = self.world()
        real = M.ls_remote(w.published(), "main")
        lookalike = w.candidate[:7] + ("0" if w.candidate[7] != "0" else "1") + w.candidate[8:]
        out = M.read_back(f"{lookalike}\trefs/heads/main\n{w.base}\trefs/heads/old\n", "main", w.candidate)
        self.assertEqual((out["decision"], out["reason"], out["same_short_prefix"]),
                         ("blocked", "remote-commit-mismatch", True))
        self.assertEqual(M.read_back(real, "main", w.candidate[:7])["reason"], "recorded-id-not-full")
        self.assertEqual(M.read_back(real, "main", w.candidate)["decision"], "exact-match")  # sibling output

    def test_a_replay(self):
        w = self.world()
        published = w.published()
        first = M.read_back(M.ls_remote(published, "main"), "main", w.candidate)
        M.read_back("0" * 40 + "\trefs/heads/main\n", "main", w.candidate)
        self.assertEqual(M.read_back(M.ls_remote(published, "main"), "main", w.candidate), first)


class TestR06_20(_Tmp):
    """R06.20 A fresh fetch with the local object cache disabled reproduces the approved tree."""

    def test_a_original(self):
        w = self.world()
        out = M.fresh_fetch(w.published(), "main", w.candidate, CANDIDATE_TREE, w.root / "fresh-1")
        self.assertEqual(out, {"decision": "reproduced", "problems": [], "tree": CANDIDATE_TREE})

    def test_b_changed(self):
        w = self.world()
        published = w.published()
        first = M.fresh_fetch(published, "main", w.candidate, CANDIDATE_TREE, w.root / "fresh-1")
        out = M.fresh_fetch(published, "main", w.candidate, CANDIDATE_TREE, w.root / "fresh-2", no_cache=True)
        self.assertEqual(out, {"decision": "reproduced", "problems": [], "tree": CANDIDATE_TREE})
        self.assertFalse((w.root / "fresh-2/.git/objects/info/commit-graph").exists())
        self.assertEqual(M.verify_checkout(w.root / "fresh-1", w.candidate, CANDIDATE_TREE), first)  # sibling
        git(w.root, "clone", "-q", "--shared", str(w.local), str(w.root / "shared"))
        shared = M.verify_checkout(w.root / "shared", w.candidate, CANDIDATE_TREE)
        self.assertEqual((shared["decision"], shared["problems"]), ("blocked", ["shared-object-directory"]))

    def test_a_replay(self):
        w = self.world()
        published = w.published()
        first = M.fresh_fetch(published, "main", w.candidate, CANDIDATE_TREE, w.root / "fresh-1")
        M.fresh_fetch(published, "main", w.candidate, CANDIDATE_TREE, w.root / "fresh-2", no_cache=True)
        self.assertEqual(M.fresh_fetch(published, "main", w.candidate, CANDIDATE_TREE, w.root / "fresh-3"), first)
        self.assertEqual(git(published, "rev-list", "--count", "main").stdout.strip(), "2")


class TestGroupR06_4(_Tmp):
    """R06-4 A newer remote commit stops publication and nothing forces or rewrites history."""

    def test_group(self):
        w = self.world()
        tip = w.observed()
        gate = M.check_publication(w.record, w.candidate, "main", tip, NOW)
        self.assertEqual(gate["decision"], "may-propose")
        self.assertEqual(M.fast_forward_possible(w.local, tip, w.candidate)["decision"], "fast-forward")
        self.assertEqual(M.dry_run(w.local, tip, w.candidate, w.approval)["decision"], "within-approval")
        later = w.advance_upstream()
        upstream_refs = git(w.upstream, "for-each-ref").stdout
        stopped = M.check_publication(w.record, w.candidate, "main", w.observed(), NOW)
        self.assertEqual((stopped["decision"], stopped["reasons"]), ("blocked", ["unexpected-remote-tip"]))
        git(w.local, "fetch", "-q", "origin")
        self.assertEqual(M.fast_forward_possible(w.local, later, w.candidate),
                         {"decision": "divergent", "rewrote": False})
        self.assertEqual(git(w.upstream, "for-each-ref").stdout, upstream_refs)  # no forced update
        self.assertEqual(rev(w.local, "main"), w.candidate)  # the candidate is not rebased
        replay = World(w.root / "replay")
        again = M.check_publication(replay.record, replay.candidate, "main", replay.observed(), NOW)
        self.assertEqual(again, gate)


BASE = "c80ca0b2c807b22412d13b6fbf5ee931879cbdeb"
CANDIDATE = "c3731aa67af30844f169f3b0bd4c6ed5e3a4082a"
CANDIDATE_TREE = "3592b962546d0d1a3bd149da91122ecaea422817"
A16_DIGEST = "e33e8c65c95a6a5f3d583862bf1c0dcef783b54b5e33d958f9356b2171c10d4d"
A18_DIGEST = "c9e3dfe685f197413c862e0820bf6ca4afaee7325e6adadbf91756d1f3d27362"

if __name__ == "__main__":
    unittest.main()
