"""R32 group 3 (archive controls): A, B and A-prime runs on synthetic ZIP and workbook files."""
import base64
import json
from pathlib import Path
import tempfile
import unittest

from inspection.limits import Hold
from workbook import inspect_sheets

from v3.r32 import archives as A
from v3.r32 import fixtures as F
from v3.r32.core import digest, sha

PACK = [("specs/conditions.pdf", F.plain_pdf(1)), ("boq/rates.xlsx", F.rates_xlsx())]


class Temp(unittest.TestCase):
    def tmp(self):
        handle = tempfile.TemporaryDirectory()
        self.addCleanup(handle.cleanup)
        return Path(handle.name)


def files_under(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


class TestR32_11(Temp):
    """R32.11 The member inventory is complete before any extracted file reaches storage."""

    def run_original(self, root=None):
        ex = A.Extractor((root or self.tmp()) / "out")
        return ex, ex.extract("pack-a", F.archive(PACK))

    def test_a_original(self):
        ex, result = self.run_original()
        self.assertEqual([(m["ordinal"], m["path"]) for m in A.inventory(F.archive(PACK))],
                         [(1, "specs/conditions.pdf"), (2, "boq/rates.xlsx")])
        self.assertEqual(result["outcome"], "complete")
        kinds = [e[0] for e in ex.events]
        self.assertEqual(kinds, ["inventory", "write", "write"])
        self.assertEqual(ex.events[0][3], 2)
        self.assertEqual(files_under(ex.root), ["pack-a/boq/rates.xlsx", "pack-a/specs/conditions.pdf"])

    def test_b_changed(self):
        ex, _ = self.run_original()
        before = {p: (ex.root / p).read_bytes() for p in files_under(ex.root)}
        broken = F.bad_offset(F.archive(PACK))  # extra final entry with an invalid offset
        with self.assertRaises(Hold) as held:
            A.inventory(broken)
        self.assertEqual(held.exception.reason, "invalid_offset")
        result = ex.extract("pack-b", broken)
        self.assertEqual((result["outcome"], result["reason"], result["written"]),
                         ("stopped", "invalid_offset", 0))
        self.assertEqual(ex.writes, 2)  # only the earlier archive's two files
        self.assertFalse((ex.root / "pack-b").exists())
        # Sibling: the earlier archive's files are byte-identical.
        self.assertEqual({p: (ex.root / p).read_bytes() for p in files_under(ex.root)}, before)

    def test_a_replay(self):
        _, first = self.run_original()
        ex, _ = self.run_original()
        ex.extract("pack-b", F.bad_offset(F.archive(PACK)))
        repeat = ex.extract("pack-a", F.archive(PACK))
        _, again = self.run_original()
        self.assertEqual(again["digest"], first["digest"])
        self.assertEqual((repeat["digest"], ex.writes), (first["digest"], 2))


class TestR32_12(Temp):
    """R32.12 Nesting past the configured depth, or a shared expansion overrun, stops extraction."""

    def run_original(self):
        ex = A.Extractor(self.tmp() / "out", depth=2, expanded_bytes=1_000_000)
        return ex, ex.extract("nest-2", F.nested(2))

    def test_a_original(self):
        ex, result = self.run_original()
        self.assertEqual(result["outcome"], "complete")
        self.assertEqual([(m["path"], m["state"], m["depth"]) for m in result["members"]],
                         [("level2.zip", "container", 1), ("leaf.txt", "written", 2)])
        self.assertEqual(files_under(ex.root), ["nest-2/level2.zip.contents/leaf.txt"])

    def test_b_changed(self):
        ex, _ = self.run_original()
        deep = ex.extract("nest-3", F.nested(3))  # one level beyond the configured depth
        self.assertEqual((deep["outcome"], deep["reason"], deep["written"]), ("stopped", "depth_limit", 0))
        self.assertEqual([e[2] for e in ex.events if e[0] == "inventory"], [1, 2, 1, 2])  # depth 3 never listed
        self.assertFalse((ex.root / "nest-3").exists())
        # One counter is shared across children: each child fits alone, together they do not.
        child = F.bomb(members=1, size=600_000)
        alone = ex.extract("child", F.archive([("a.zip", child)]))
        self.assertEqual(alone["outcome"], "complete")
        both = ex.extract("pair", F.archive([("a.zip", child), ("b.zip", F.bomb(members=1, size=600_001))]))
        self.assertEqual((both["outcome"], both["reason"]), ("stopped", "expanded_bytes_limit"))
        self.assertLessEqual(both["expanded_bytes"], 1_000_000)
        # Sibling: the depth-2 archive written before is still there.
        self.assertEqual(files_under(ex.root / "nest-2"), ["level2.zip.contents/leaf.txt"])

    def test_a_replay(self):
        _, first = self.run_original()
        ex, _ = self.run_original()
        ex.extract("nest-3", F.nested(3))
        _, again = self.run_original()
        self.assertEqual(again["digest"], first["digest"])


class TestR32_13(Temp):
    """R32.13 A member pointing outside its folder is refused and surrounding files stay untouched."""

    SAFE = [("docs/a.pdf", F.plain_pdf(1)), ("docs/b.txt", b"synthetic note")]

    def run_original(self, extra=(), links=()):
        base = self.tmp()
        sentinel = base / "outside.txt"
        sentinel.write_bytes(b"sentinel")
        neighbour = base / "out" / "neighbour" / "keep.txt"
        neighbour.parent.mkdir(parents=True)
        neighbour.write_bytes(b"keep")
        ex = A.Extractor(base / "out")
        body = F.zip_with(self.SAFE + list(extra), links=links)
        return base, ex, ex.extract("pack", body)

    def test_a_original(self):
        base, ex, result = self.run_original()
        self.assertEqual(result["outcome"], "complete")
        self.assertEqual(files_under(ex.root / "pack"), ["docs/a.pdf", "docs/b.txt"])

    def test_b_changed(self):
        base, ex, result = self.run_original(extra=[("../../outside.txt", b"overwritten"),
                                                    ("shortcut", b"../neighbour/keep.txt")],
                                             links=("shortcut",))
        rows = {m["path"]: (m["state"], m["reason"]) for m in result["members"]}
        self.assertEqual(rows["../../outside.txt"], ("rejected", "path_escape"))
        self.assertEqual(rows["shortcut"], ("rejected", "link_refused"))
        self.assertEqual(result["outcome"], "partial")
        self.assertEqual((base / "outside.txt").read_bytes(), b"sentinel")
        self.assertEqual((ex.root / "neighbour" / "keep.txt").read_bytes(), b"keep")
        self.assertEqual(files_under(base), ["out/neighbour/keep.txt", "out/pack/docs/a.pdf",
                                             "out/pack/docs/b.txt", "outside.txt"])
        self.assertFalse(any(p.is_symlink() for p in base.rglob("*")))
        # Sibling: the safe members are written with their original bytes.
        self.assertEqual((ex.root / "pack" / "docs" / "b.txt").read_bytes(), b"synthetic note")

    def test_a_replay(self):
        _, _, first = self.run_original()
        self.run_original(extra=[("../../outside.txt", b"overwritten")])
        _, ex, again = self.run_original()
        self.assertEqual(again["digest"], first["digest"])
        self.assertEqual(ex.writes, 2)


class TestR32_14(unittest.TestCase):
    """R32.14 A macro part stays inactive and withheld while ordinary cells remain readable."""

    MARKER = b"Synthetic inert project marker"

    def run_original(self):
        return A.passive_workbook(F.rates_xlsx())

    def test_a_original(self):
        book = self.run_original()
        self.assertEqual(book["cells"], {"Rates": {"A1": "42.50"}})
        self.assertEqual((book["inert_parts"], book["macros_executed"]), ([], False))

    def test_b_changed(self):
        plain = self.run_original()
        book = A.passive_workbook(F.macro_xlsx())
        self.assertEqual(book["cells"], {"Rates": {"A1": "42.50"}})
        self.assertEqual([(p["path"], p["kind"], p["state"]) for p in book["inert_parts"]],
                         [("xl/vbaProject.bin", "macro", "inactive")])
        self.assertEqual(book["inert_parts"][0]["sha256"], sha(self.MARKER))
        self.assertFalse(book["macros_executed"])
        self.assertIn("macro_inert", book["warnings"])
        encoded = json.dumps(book).encode()
        raw_reader = json.dumps(inspect_sheets(F.macro_xlsx())).encode()
        marker_b64 = base64.b64encode(self.MARKER)
        self.assertIn(marker_b64, raw_reader)  # the underlying reader carries the macro bytes ...
        self.assertNotIn(marker_b64, encoded)  # ... the passive view withholds them
        self.assertNotIn(self.MARKER, encoded)
        # Sibling: the plain workbook's reading is unchanged.
        self.assertEqual(self.run_original(), plain)

    def test_a_replay(self):
        first = self.run_original()
        A.passive_workbook(F.macro_xlsx())
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR32_15(Temp):
    """R32.15 Same-named members in different archives trace to their own containers."""

    PACK_A = F.archive([("specs/conditions.pdf", F.plain_pdf(1)), ("boq.xlsx", F.rates_xlsx())])
    PACK_B = F.archive([("specs/conditions.pdf", F.plain_pdf(2))])

    def run_original(self):
        ex = A.Extractor(self.tmp() / "out")
        return ex, ex.extract("pack-a", self.PACK_A)

    def test_a_original(self):
        ex, result = self.run_original()
        first = result["members"][0]
        self.assertEqual(first["key"], f"{sha(self.PACK_A)}:1")
        self.assertEqual(ex.trace(first["key"]), dict(container_id="pack-a", container=sha(self.PACK_A),
                                                       path="specs/conditions.pdf", ordinal=1))

    def test_b_changed(self):
        ex, a = self.run_original()
        b = ex.extract("pack-b", self.PACK_B)
        key_a, key_b = a["members"][0]["key"], b["members"][0]["key"]
        self.assertNotEqual(key_a, key_b)
        self.assertEqual(a["members"][0]["path"], b["members"][0]["path"])
        self.assertEqual(ex.trace(key_a)["container_id"], "pack-a")
        self.assertEqual(ex.trace(key_b)["container_id"], "pack-b")
        self.assertEqual(ex.trace(key_b)["container"], sha(self.PACK_B))
        self.assertEqual((ex.root / "pack-a/specs/conditions.pdf").read_bytes(), F.plain_pdf(1))
        self.assertEqual((ex.root / "pack-b/specs/conditions.pdf").read_bytes(), F.plain_pdf(2))
        # Sibling: pack-a's keys are what they were before pack-b arrived.
        self.assertEqual([m["key"] for m in a["members"]], [f"{sha(self.PACK_A)}:1", f"{sha(self.PACK_A)}:2"])

    def test_a_replay(self):
        _, first = self.run_original()
        ex, _ = self.run_original()
        ex.extract("pack-b", self.PACK_B)
        _, again = self.run_original()
        self.assertEqual(again["digest"], first["digest"])


class TestGroupR32_3(Temp):
    """R32-3 An archive over the expansion limit cannot exhaust the worker."""

    def scenario(self):
        ex = A.Extractor(self.tmp() / "out", expanded_bytes=1_000_000)
        bomb = F.bomb(members=5, size=400_000)  # 2,000,000 bytes declared from a few KiB
        return ex, bomb, ex.extract("bomb", bomb), ex.extract("ordinary", F.archive(PACK))

    def test_group_check(self):
        ex, bomb, stopped, ordinary = self.scenario()
        self.assertLess(len(bomb), 10_000)
        self.assertEqual((stopped["outcome"], stopped["reason"], stopped["written"]),
                         ("stopped", "expanded_bytes_limit", 0))
        self.assertEqual(stopped["expanded_bytes"], 800_000)
        self.assertEqual([m["events"] for m in stopped["members"]][2], ["check"])  # third never inflated
        self.assertFalse((ex.root / "bomb").exists())
        self.assertEqual((ordinary["outcome"], ordinary["written"]), ("complete", 2))
        _, _, stopped2, ordinary2 = self.scenario()
        self.assertEqual(digest(stopped2["members"]), digest(stopped["members"]))
        self.assertEqual(ordinary2["digest"], ordinary["digest"])


if __name__ == "__main__":
    unittest.main()
