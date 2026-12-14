"""R04 group 5 (build record): A, B and A-prime runs on synthetic projects, a real tsc and an offline npm ci."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from v3.r04 import main_build as B
from v3.r04.main_common import sha256, tree_listing

TSC = B.ROOT / "node_modules" / "typescript" / "bin" / "tsc"
RECORDED = {"node": ["22.23"], "npm": ["10.9"], "synthetic": True}
OBSERVED = {"node": "22.23.5", "npm": "10.9.9"}
LOCK = {"name": "r04-synthetic", "version": "1.0.0", "lockfileVersion": 3, "requires": True,
        "packages": {"": {"name": "r04-synthetic", "version": "1.0.0"}}}


class _Tmp(unittest.TestCase):
    def fresh(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)


class TestR04_21(_Tmp):
    """R04.21 A runtime version outside the recorded set invalidates the build comparison."""

    def test_a_original(self):
        recorded = {k: v for k, v in RECORDED.items() if k != "synthetic"}
        self.assertEqual(B.compare_runtime(OBSERVED, recorded)["valid"], True)
        captured = B.capture_runtime(self.fresh())
        self.assertEqual(sorted(captured), ["node", "npm"])
        for version in captured.values():
            self.assertRegex(version, r"^\d+\.\d+\.\d+$")

    def test_b_changed(self):
        recorded = {k: v for k, v in RECORDED.items() if k != "synthetic"}
        result = B.compare_runtime(dict(OBSERVED, node="22.24.0"), recorded)
        self.assertEqual((result["valid"], result["outside"]), (False, ["node"]))
        self.assertEqual(B.compare_runtime(dict(OBSERVED, node="22.23.9"), recorded)["valid"], True)
        self.assertEqual(B.compare_runtime({"node": "22.23.5"}, recorded)["outside"], ["npm"])

    def test_a_replay(self):
        recorded = {k: v for k, v in RECORDED.items() if k != "synthetic"}
        first = B.compare_runtime(OBSERVED, recorded)
        B.compare_runtime(dict(OBSERVED, node="22.24.0"), recorded)
        self.assertEqual(B.compare_runtime(OBSERVED, recorded), first)


def _project(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "package.json").write_text(json.dumps({"name": "r04-synthetic", "version": "1.0.0", "private": True}) + "\n")
    (root / "package-lock.json").write_text(json.dumps(LOCK, indent=2) + "\n")
    return root


def _add_local_dependency(root):
    extra = root / "vendor" / "r04-extra"
    extra.mkdir(parents=True)
    (extra / "package.json").write_text('{"name":"r04-extra","version":"1.0.0"}\n')
    manifest = json.loads((root / "package.json").read_text())
    manifest["dependencies"] = {"r04-extra": "file:vendor/r04-extra"}
    (root / "package.json").write_text(json.dumps(manifest) + "\n")


class TestR04_22(_Tmp):
    """R04.22 A dependency added to the manifest alone stops the frozen install; the lockfile is not rewritten."""

    def install(self, change=False):
        tmp = self.fresh()
        project = _project(tmp / "project")
        if change:
            _add_local_dependency(project)
        return project, B.frozen_install(project, tmp / "npm-cache", offline=True)

    def test_a_original(self):
        project, result = self.install()
        self.assertEqual((result["exit"], result["lock_unchanged"]), (0, True))
        self.assertEqual(result["lock_before"], sha256((json.dumps(LOCK, indent=2) + "\n").encode()))

    def test_b_changed(self):
        sibling, before = self.install()
        project, result = self.install(change=True)
        self.assertEqual((result["stopped"], result["code"], result["missing"]), (True, "EUSAGE", ["r04-extra@1.0.0"]))
        self.assertEqual(result["lock_after"], result["lock_before"])
        self.assertEqual(result["lock_before"], before["lock_before"])
        self.assertFalse((project / "node_modules" / "r04-extra").exists())
        self.assertEqual(json.loads((sibling / "package.json").read_text()).get("dependencies"), None)

    def test_a_replay(self):
        first = self.install()[1]
        self.install(change=True)
        self.assertEqual(self.install()[1], first)


PAGE = """type PageProps = { title: string; noticeId: string };
export function Page(props: PageProps): string { return props.title + props.noticeId; }
export const rendered = Page({ title: TITLE, noticeId: "synthetic-1" });
"""
OTHER = "export const label: string = \"synthetic\";\n"


def _typecheck(base, title):
    root = Path(base) / "types"
    root.mkdir()
    (root / "tsconfig.json").write_text(json.dumps({"compilerOptions": {
        "strict": True, "noEmit": True, "target": "es2022", "module": "esnext", "moduleResolution": "bundler",
        "types": []}, "files": ["page.ts", "other.ts"]}))
    (root / "page.ts").write_text(PAGE.replace("TITLE", title))
    (root / "other.ts").write_text(OTHER)
    result = B.type_check(root, ["node", str(TSC), "-p", "."])
    result["listing"] = tree_listing(root)
    return result


NEXT_BIN = B.ROOT / "node_modules" / ".bin" / "next"
SIBLING_PAGE = "app/page.tsx"


@unittest.skipUnless(TSC.is_file() and NEXT_BIN.exists(), "Next.js or TypeScript is not installed in node_modules")
class TestR04_23(_Tmp):
    """R04.23 next typegen and tsc on a fresh copy of the checkout reject a numeric value for a string page prop."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tree, cls.first = B.fresh_type_check(B.ROOT, Path(tmp.name) / "candidate")

    def test_a_original(self):
        result = self.first
        self.assertEqual((result["exit"], result["errors"], result["prior_outputs"], result["route_types"]),
                         (0, [], [], True))
        self.assertFalse((self.tree / B.FIXTURE_PAGE).exists())

    def test_b_changed(self):
        tree, result = B.fresh_type_check(B.ROOT, self.fresh() / "candidate", fixture=True)
        self.assertEqual((result["exit"], result["errors"], result["prior_outputs"]),
                         (2, [(B.FIXTURE_PAGE, "TS2322")], []))
        self.assertEqual(sha256((tree / SIBLING_PAGE).read_bytes()), sha256((B.ROOT / SIBLING_PAGE).read_bytes()))
        self.assertFalse((B.ROOT / B.FIXTURE_PAGE).parent.exists())

    def test_a_replay(self):
        tree, again = B.fresh_type_check(B.ROOT, self.fresh() / "candidate")
        self.assertEqual((again["digest"], again["errors"]), (self.first["digest"], []))
        self.assertEqual(again, self.first)
        self.assertFalse((tree / B.FIXTURE_PAGE).parent.exists())


@unittest.skipUnless(TSC.is_file(), "TypeScript is not installed in node_modules")
class TestR04_23Synthetic(_Tmp):
    """R04.23 Secondary check: bare tsc on a synthetic page detects a numeric value for a string property."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.first = _typecheck(tmp.name, '"Synthetic notice"')

    def check(self, title):
        return _typecheck(self.fresh(), title)

    def test_a_original(self):
        result = self.first
        self.assertEqual((result["exit"], result["errors"]), (0, []))
        self.assertFalse(any(p.endswith(".tsbuildinfo") for p, _ in result["listing"]))

    def test_b_changed(self):
        result = self.check("42")
        self.assertEqual((result["exit"], result["errors"]), (2, [("page.ts", "TS2322")]))
        self.assertEqual(dict(result["listing"])["other.ts"], sha256(OTHER))

    def test_a_replay(self):
        again = self.check('"Synthetic notice"')
        self.assertEqual((again["digest"], again["listing"]), (self.first["digest"], self.first["listing"]))


def _source(root):
    for rel in ("app/page.tsx", "app/api/v1/tenders/route.ts", "app/worksites/[...place]/page.tsx"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("// synthetic " + rel + "\n")
    (root / ".next" / "cache").mkdir(parents=True)
    (root / ".next" / "cache" / "stale.bin").write_bytes(b"synthetic stale cache")
    (root / "tsconfig.tsbuildinfo").write_text("{}\n")
    return root


ROUTES = ["/", "/api/v1/tenders", "/worksites/[...place]"]


class TestR04_24(_Tmp):
    """R04.24 The full build runs only on input without earlier build output or caches."""

    def test_a_original(self):
        tmp = self.fresh()
        src = _source(tmp / "src")
        rehearsal = B.scratch_copy(src, tmp / "input", exclude=("node_modules",))
        result = B.clean_build(rehearsal, B.synthetic_builder)
        self.assertEqual((result["decision"], result["found"]), ("refused", [".next", "tsconfig.tsbuildinfo"]))
        self.assertEqual((rehearsal / ".next" / "cache" / "stale.bin").read_bytes(), b"synthetic stale cache")

    def test_b_changed(self):
        tmp = self.fresh()
        src = _source(tmp / "src")
        before = tree_listing(src)
        rehearsal = B.scratch_copy(src, tmp / "input")
        result = B.clean_build(rehearsal, B.synthetic_builder)
        self.assertEqual((result["decision"], result["routes"]), ("built", ROUTES))
        self.assertFalse((rehearsal / ".next" / "cache").exists())
        self.assertEqual(tree_listing(src), before)

    def test_a_replay(self):
        outcomes = []
        for _ in range(2):
            tmp = self.fresh()
            rehearsal = B.scratch_copy(_source(tmp / "src"), tmp / "input", exclude=("node_modules",))
            outcomes.append(B.clean_build(rehearsal, B.synthetic_builder))
        self.assertEqual(outcomes[0], outcomes[1])


def _built(tmp, name="input", extra=None):
    src = _source(tmp / ("src-" + name))
    tree = B.scratch_copy(src, tmp / name)
    _project(tree)
    for rel in extra or ():
        (tree / rel).parent.mkdir(parents=True, exist_ok=True)
        (tree / rel).write_text("// synthetic " + rel + "\n")
    built = B.clean_build(tree, B.synthetic_builder)
    lock = sha256((tree / "package-lock.json").read_bytes())
    return tree, B.source_manifest(tree), B.build_manifest(tree / ".next", lock, built["source"]["digest"]), lock


class TestR04_25(_Tmp):
    """R04.25 Source and build digests are paired with one lockfile in one receipt per candidate."""

    def test_a_original(self):
        tmp = self.fresh()
        tree, source, build, lock = _built(tmp)
        result = B.record_receipt(tmp / "receipts", "cand-synthetic-1", source, build, lock)
        self.assertEqual(result["decision"], "recorded")
        self.assertEqual(result["receipt"], {"candidate": "cand-synthetic-1", "source_digest": source["digest"],
                                             "build_digest": build["digest"], "lock_sha256": lock})
        self.assertEqual(source["files"], 5)

    def test_b_changed(self):
        tmp = self.fresh()
        tree, source, build, lock = _built(tmp)
        B.record_receipt(tmp / "receipts", "cand-synthetic-1", source, build, lock)
        earlier = (tmp / "receipts" / "cand-synthetic-1.json").read_bytes()
        other = dict(build, lock_sha256=sha256(b"another lockfile (synthetic)"))
        result = B.record_receipt(tmp / "receipts", "cand-synthetic-2", source, other, lock)
        self.assertEqual((result["decision"], result["reason"]), ("rejected", "build-from-other-lockfile"))
        self.assertEqual(sorted(p.name for p in (tmp / "receipts").iterdir()), ["cand-synthetic-1.json"])
        self.assertEqual((tmp / "receipts" / "cand-synthetic-1.json").read_bytes(), earlier)
        _, other_source, other_build, _ = _built(tmp, "other-input", extra=["app/other/page.tsx"])
        self.assertNotEqual(other_source["digest"], source["digest"])
        mixed = B.record_receipt(tmp / "receipts", "cand-x", source, other_build, lock)
        self.assertEqual((mixed["decision"], mixed["reason"]), ("rejected", "build-from-other-source"))
        self.assertEqual(sorted(p.name for p in (tmp / "receipts").iterdir()), ["cand-synthetic-1.json"])
        clash = B.record_receipt(tmp / "receipts", "cand-synthetic-1", other_source, other_build, lock)
        self.assertEqual((clash["decision"], clash["reason"]), ("rejected", "candidate-already-has-another-receipt"))
        self.assertEqual((tmp / "receipts" / "cand-synthetic-1.json").read_bytes(), earlier)

    def test_a_replay(self):
        tmp = self.fresh()
        tree, source, build, lock = _built(tmp)
        first = B.record_receipt(tmp / "receipts", "cand-synthetic-1", source, build, lock)
        again = B.record_receipt(tmp / "receipts", "cand-synthetic-1", source, build, lock)
        self.assertEqual((again["decision"], again["digest"]), ("already-recorded", first["digest"]))
        tmp2 = self.fresh()
        _, source2, build2, lock2 = _built(tmp2)
        self.assertEqual(B.record_receipt(tmp2 / "receipts", "cand-synthetic-1", source2, build2, lock2)["digest"],
                         first["digest"])
        self.assertEqual(len(list((tmp / "receipts").iterdir())), 1)


class TestGroupR04_5(_Tmp):
    """R04-5 A changed dependency forces a fresh build and another review."""

    def test_group_scenario(self):
        tmp = self.fresh()
        tree, source, build, lock = _built(tmp)
        receipt = B.record_receipt(tmp / "receipts", "cand-synthetic-1", source, build, lock)["receipt"]
        self.assertEqual(B.review_state(receipt, lock, source["digest"])["state"], "current")
        project = _project(tmp / "project")
        _add_local_dependency(project)
        stopped = B.frozen_install(project, tmp / "npm-cache", offline=True)
        self.assertEqual((stopped["code"], stopped["lock_unchanged"]), ("EUSAGE", True))
        new_lock = sha256(b"regenerated lockfile with r04-extra (synthetic)")
        state = B.review_state(receipt, new_lock, source["digest"])
        self.assertEqual(state, {"state": "rebuild-and-review", "reasons": ["dependency-changed"]})
        reuse = B.record_receipt(tmp / "receipts", "cand-synthetic-2", source, build, new_lock)
        self.assertEqual(reuse["reason"], "build-from-other-lockfile")
        rebuilt = _project(B.scratch_copy(_source(tmp / "src2"), tmp / "input2"))
        rebuild = B.clean_build(rebuilt, B.synthetic_builder)
        self.assertEqual((rebuild["decision"], rebuild["source"]), ("built", source))
        fresh = B.record_receipt(tmp / "receipts", "cand-synthetic-2", source,
                                 B.build_manifest(rebuilt / ".next", new_lock, rebuild["source"]["digest"]), new_lock)
        self.assertEqual(fresh["decision"], "recorded")
        replay = B.record_receipt(tmp / "receipts", "cand-synthetic-1", source, build, lock)
        self.assertEqual(replay["decision"], "already-recorded")
        self.assertEqual(sorted(p.name for p in (tmp / "receipts").iterdir()),
                         ["cand-synthetic-1.json", "cand-synthetic-2.json"])
        self.assertTrue(re.fullmatch(r"[0-9a-f]{64}", fresh["receipt"]["build_digest"]))


if __name__ == "__main__":
    unittest.main()
