"""R06 group 3 (change control): A, B and A-prime runs in disposable git repositories and artifact folders."""
import shutil
import tempfile
import unittest
from pathlib import Path

from v3.r06 import change_control as C
from v3.r06.common import commit_all, digest, git, init_repo, rev, sha256, write_files


class _Tmp(unittest.TestCase):
    def fresh(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)


def candidate(root):
    """Synthetic reviewed candidate: one base commit and three reviewed groups."""
    repo = init_repo(root / "candidate")
    write_files(repo, {"archive/store.py": "def keep(x):\n    return x\n",
                       "reporting/report.py": "def total(xs):\n    return len(xs)\n",
                       "docs/NOTES.txt": "draft\n"})
    base = commit_all(repo, "base (synthetic)", "2026-12-01T10:00:00+00:00")
    write_files(repo, {"archive/store.py": "def keep(x):\n    return sorted(x)\n"})
    c_archive = commit_all(repo, "archive: keep sorted", "2026-12-02T10:00:00+00:00")
    write_files(repo, {"reporting/report.py": "from reporting.format import line\n\ndef total(xs):\n"
                                              "    return line(len(xs))\n",
                       "reporting/format.py": "def line(n):\n    return 'total=' + str(n)\n"})
    c_report = commit_all(repo, "reporting: formatted totals", "2026-12-03T10:00:00+00:00")
    write_files(repo, {"docs/NOTES.txt": "synthetic reviewed notes\n"})
    c_docs = commit_all(repo, "docs: notes", "2026-12-04T10:00:00+00:00")
    groups = {
        "archive": {"commits": [c_archive], "paths": ["archive/store.py"], "base": base,
                    "check": "from archive.store import keep\nassert keep([2, 1]) == [1, 2]"},
        "reporting": {"commits": [c_report], "paths": ["reporting/report.py", "reporting/format.py"],
                      "base": base, "check": "from reporting.report import total\nassert total([1]) == 'total=1'"},
        "docs": {"commits": [c_docs], "paths": ["docs/NOTES.txt"], "base": base,
                 "check": "assert open('docs/NOTES.txt').read().startswith('synthetic')"},
    }
    return repo, groups


class TestR06_11(_Tmp):
    """R06.11 Reverting the reporting group keeps the archive and docs groups intact and passing."""

    def test_a_original(self):
        repo, groups = candidate(self.fresh())
        self.assertEqual(C.check_all(repo, groups), {"archive": "pass", "docs": "pass", "reporting": "pass"})
        self.assertEqual(rev(repo, "HEAD^{tree}"), CANDIDATE_TREE)

    def test_b_changed(self):
        root = self.fresh()
        repo, groups = candidate(root)
        archive_bytes = (repo / "archive/store.py").read_bytes()
        out = C.reverse_group(repo, groups, "reporting", root)
        self.assertEqual((out["decision"], out["restored"], out["checks"]),
                         ("independent", True, {"archive": "pass", "docs": "pass"}))
        self.assertEqual(out["tree"], REVERTED_TREE)
        reverted = root / "reverse-reporting"
        self.assertFalse((reverted / "reporting/format.py").exists())
        self.assertEqual((reverted / "archive/store.py").read_bytes(), archive_bytes)  # sibling retained
        for name in ("archive", "docs"):
            here = digest(sorted((p, sha256((repo / p).read_bytes())) for p in groups[name]["paths"]))
            self.assertEqual(out["untouched"][name], here)
        self.assertEqual(rev(repo, "HEAD^{tree}"), CANDIDATE_TREE)  # the reviewed candidate is untouched
        dependent = dict(groups, summary={"commits": [], "paths": [], "base": groups["docs"]["base"],
                                          "check": "pass", "depends_on": ["reporting"]})
        self.assertEqual(C.reverse_group(repo, dependent, "reporting", root),
                         {"decision": "refused", "reason": "dependent-groups", "groups": ["summary"]})

    def test_a_replay(self):
        root = self.fresh()
        repo, groups = candidate(root)
        first = C.check_all(repo, groups)
        C.reverse_group(repo, groups, "reporting", root)
        self.assertEqual(C.check_all(repo, groups), first)
        self.assertEqual(git(repo, "rev-list", "--count", "HEAD").stdout.strip(), "4")  # no added commits


def staged_copy(root):
    repo = init_repo(root / "review")
    write_files(repo, {"a.py": "a = 1\n", "old.py": "moved = True\n" * 4, "c.py": "c = 3\n" * 4})
    commit_all(repo, "base (synthetic)")
    write_files(repo, {"a.py": "a = 2\n", "b.py": "b = 1\n"})
    git(repo, "add", "a.py", "b.py")
    git(repo, "mv", "old.py", "new.py")
    return repo


REVIEWED = [("M", "a.py"), ("A", "b.py"), ("R", "old.py", "new.py")]


class TestR06_12(_Tmp):
    """R06.12 An unlisted staged rename blocks the staged diff; listed changes still match."""

    def test_a_original(self):
        out = C.inspect_staged(staged_copy(self.fresh()), REVIEWED)
        self.assertEqual(out, {"decision": "matches-review", "matched": ["A b.py", "M a.py", "R old.py -> new.py"],
                               "unlisted": [], "missing": []})

    def test_b_changed(self):
        root = self.fresh()
        original = staged_copy(root)
        temp = root / "temp-review"
        shutil.copytree(original, temp)
        git(temp, "mv", "c.py", "d.py")
        out = C.inspect_staged(temp, REVIEWED)
        self.assertEqual((out["decision"], out["unlisted"]), ("blocked", ["R c.py -> d.py"]))
        self.assertEqual(out["matched"], ["A b.py", "M a.py", "R old.py -> new.py"])
        self.assertEqual(C.inspect_staged(original, REVIEWED)["decision"], "matches-review")  # sibling copy

    def test_a_replay(self):
        root = self.fresh()
        repo = staged_copy(root)
        first = C.inspect_staged(repo, REVIEWED)
        temp = root / "temp-review"
        shutil.copytree(repo, temp)
        git(temp, "mv", "c.py", "d.py")
        C.inspect_staged(temp, REVIEWED)
        self.assertEqual(C.inspect_staged(repo, REVIEWED), first)


FONT = b"synthetic woff2 font bytes v1"
ICON = b"<svg xmlns='http://www.w3.org/2000/svg'><title>synthetic</title></svg>"
REUSE = {sha256(FONT): {"id": "RR-001", "reuse_allowed": True}, sha256(ICON): {"id": "RR-002", "reuse_allowed": True}}


def artifact(root, extra=None):
    files = {"app.js": "console.log('synthetic');\n", "styles.css": "body{}\n", "icon.svg": ICON,
             "fonts/inter.woff2": FONT}
    files.update(extra or {})
    write_files(root, files)
    return root


class TestR06_13(_Tmp):
    """R06.13 A newly bundled font with no reuse record fails the second review."""

    def test_a_original(self):
        out = C.second_review(artifact(self.fresh()), REUSE)
        self.assertEqual((out["decision"], out["reasons"]), ("pass", []))
        self.assertEqual(out["assets"], [{"path": "fonts/inter.woff2", "record": "RR-001"},
                                         {"path": "icon.svg", "record": "RR-002"}])

    def test_b_changed(self):
        out = C.second_review(artifact(self.fresh(), {"fonts/extra.woff2": b"synthetic unrecorded font"}), REUSE)
        self.assertEqual((out["decision"], out["reasons"]), ("fail", ["no-reuse-record:fonts/extra.woff2"]))
        self.assertIn({"path": "fonts/inter.woff2", "record": "RR-001"}, out["assets"])  # sibling still joined
        key = "-----BEGIN " + "PRIVATE KEY-----"
        leaked = C.second_review(artifact(self.fresh(), {"app.js": key + "\n"}), REUSE)
        self.assertEqual(leaked["reasons"], ["secret:app.js"])

    def test_a_replay(self):
        root = artifact(self.fresh())
        first = C.second_review(root, REUSE)
        C.second_review(artifact(self.fresh(), {"fonts/extra.woff2": b"synthetic unrecorded font"}), REUSE)
        self.assertEqual(C.second_review(root, REUSE), first)
        self.assertEqual(len(REUSE), 2)


CAND, OTHER = "c" * 64, "d" * 64
FIXTURES = {"fx-lot": lambda cand: "pass" if cand == CAND else "fail", "fx-date": lambda cand: "pass"}


def findings(f2_candidate=CAND):
    return [{"id": "F1", "disposition": "fixed", "rationale": "guard added (synthetic)", "failing_fixture": "fx-lot",
             "retest": {"candidate": CAND, "fixture": "fx-lot", "result": "pass"}},
            {"id": "F2", "disposition": "fixed", "rationale": "date parse (synthetic)", "failing_fixture": "fx-date",
             "retest": {"candidate": f2_candidate, "fixture": "fx-date", "result": "pass"}}]


class TestR06_14(unittest.TestCase):
    """R06.14 A passing retest taken from another candidate does not resolve its finding."""

    def test_a_original(self):
        out = C.resolve_findings(findings(), CAND, FIXTURES)
        self.assertEqual(out, {"decision": "resolved", "problems": [],
                               "findings": [{"id": "F1", "resolved": True}, {"id": "F2", "resolved": True}]})

    def test_b_changed(self):
        out = C.resolve_findings(findings(OTHER), CAND, FIXTURES)
        self.assertEqual((out["decision"], out["problems"]), ("blocked", ["retest-candidate-mismatch:F2"]))
        self.assertEqual(out["findings"][0], {"id": "F1", "resolved": True})  # sibling finding unaffected
        undisposed = findings()
        del undisposed[1]["disposition"]
        self.assertEqual(C.resolve_findings(undisposed, CAND, FIXTURES)["problems"], ["no-disposition:F2"])
        misreported = findings()
        misreported[1]["retest"]["result"] = "fail"  # recorded result disagrees with the rerun
        self.assertEqual(C.resolve_findings(misreported, CAND, FIXTURES)["problems"],
                         ["retest-result-mismatch:F2"])
        still_failing = findings()
        still_failing[1]["retest"]["result"] = "fail"  # honestly recorded, but a "fixed" finding still fails
        broken = dict(FIXTURES, **{"fx-date": lambda cand: "fail"})
        self.assertEqual(C.resolve_findings(still_failing, CAND, broken)["problems"], ["retest-result-mismatch:F2"])
        elsewhere = findings()
        elsewhere[1]["retest"]["fixture"] = "fx-lot"  # a retest of some other fixture
        self.assertEqual(C.resolve_findings(elsewhere, CAND, FIXTURES)["problems"], ["retest-fixture-mismatch:F2"])

    def test_a_replay(self):
        first = C.resolve_findings(findings(), CAND, FIXTURES)
        C.resolve_findings(findings(OTHER), CAND, FIXTURES)
        self.assertEqual(C.resolve_findings(findings(), CAND, FIXTURES), first)


def reviewed_tree(root):
    write_files(root, {"tools/run.sh": "#!/bin/sh\necho synthetic\n", "lib/a.py": "A = 1\n"})
    for path in ("tools/run.sh", "lib/a.py"):
        (root / path).chmod(0o644)
    return root, ["tools/run.sh", "lib/a.py"]


class TestR06_15(_Tmp):
    """R06.15 Changing only the executable bit on a reviewed script breaks the frozen digest."""

    def test_a_original(self):
        root, paths = reviewed_tree(self.fresh())
        frozen = C.freeze_manifest(root, paths)
        self.assertEqual(frozen["digest"], FROZEN_DIGEST)
        self.assertEqual(C.compare_frozen(root, frozen), {"decision": "match", "changed": [],
                                                           "digest": FROZEN_DIGEST})

    def test_b_changed(self):
        root, paths = reviewed_tree(self.fresh())
        frozen = C.freeze_manifest(root, paths)
        (root / "tools/run.sh").chmod(0o755)
        out = C.compare_frozen(root, frozen)
        self.assertEqual((out["decision"], out["changed"]), ("post-review-edit", ["tools/run.sh"]))
        now = C.freeze_manifest(root, paths)["entries"]
        self.assertEqual(now[0], frozen["entries"][0])  # sibling lib/a.py entry identical
        self.assertEqual(now[1][2], frozen["entries"][1][2])  # same content hash, only the mode moved

    def test_a_replay(self):
        root, paths = reviewed_tree(self.fresh())
        first = C.freeze_manifest(root, paths)
        other, _ = reviewed_tree(self.fresh())
        (other / "tools/run.sh").chmod(0o755)
        C.compare_frozen(other, first)
        self.assertEqual(C.freeze_manifest(root, paths), first)


class TestGroupR06_3(_Tmp):
    """R06-3 Any edit after review invalidates the reviewed digest, so the earlier approval does not carry over."""

    def test_group(self):
        root = self.fresh()
        repo, groups = candidate(root)
        paths = sorted(p for spec in groups.values() for p in spec["paths"])
        frozen = C.freeze_manifest(repo, paths)
        self.assertEqual(C.reverse_group(repo, groups, "docs", root)["decision"], "independent")
        self.assertEqual(C.second_review(artifact(root / "bundle"), REUSE)["decision"], "pass")
        self.assertEqual(C.resolve_findings(findings(), CAND, FIXTURES)["decision"], "resolved")
        self.assertEqual(C.compare_frozen(repo, frozen)["decision"], "match")
        write_files(repo, {"archive/store.py": "def keep(x):\n    return sorted(x)  # late edit\n"})
        late = C.compare_frozen(repo, frozen)
        self.assertEqual((late["decision"], late["changed"]), ("post-review-edit", ["archive/store.py"]))
        self.assertEqual(C.inspect_staged(repo, [])["decision"], "matches-review")  # nothing staged yet
        git(repo, "add", "archive/store.py")
        self.assertEqual(C.inspect_staged(repo, [])["unlisted"], ["M archive/store.py"])
        git(repo, "reset", "-q", "--hard")  # discard the late edit in the disposable copy
        self.assertEqual(C.compare_frozen(repo, frozen)["decision"], "match")


CANDIDATE_TREE = "5018e58979d6eb0e097c29dc795c3e97bbe38d15"
REVERTED_TREE = "cf0d5130dd12232560b2ba794f4d5d62090fab08"
FROZEN_DIGEST = "a1c7372142b9842c19dada13030a4abd5f3569f78a6c39a514424d85407398d9"

if __name__ == "__main__":
    unittest.main()
