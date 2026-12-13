"""Independent per-member limits, cumulative limits and workbook structure."""
from io import BytesIO
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from inspection.archive import dispatch
from inspection.fixtures import archive, panel, pdf, workbook
from ingestion import replay
from ingestion.fixtures import example


def _route(data, member_bytes, **limits):
    f = panel(data, "forms.zip", limits=limits)
    return replay(example(f, readers=["archive"], member_bytes=member_bytes))


class ArchiveTests(unittest.TestCase):
    def test_two_members_each_fit_and_only_total_can_stop_second(self):
        sample = pdf()
        size = len(sample)
        data = archive([("lot-1.pdf", sample), ("lot-2.pdf", sample)])
        for total in (4194304, 2*size, 2*size-1):
            result = _route(data, size, expanded_bytes=total)
            observation, = result["observations"]
            first, second = observation["file"]["members"]
            self.assertEqual(observation["limits"]["expanded_bytes"], total)
            self.assertEqual(first["state"], "inspected")
            if total >= 2*size:
                self.assertEqual(observation["used"]["expanded_bytes"], 2*size)
                self.assertEqual(second["state"], "inspected")
                self.assertEqual([j["reader"] for j in result["jobs"]], ["archive"])
            else:
                self.assertEqual(observation["used"]["expanded_bytes"], size)
                self.assertEqual(second["warnings"], ["expanded_bytes_limit"])
                self.assertEqual(second["events"], ["check", "held"])
                self.assertFalse(result["jobs"])

    def test_member_rejected_before_dispatch_at_each_depth(self):
        sample = pdf()
        inner = archive([("too-big.dat", bytes(5000)), ("after.pdf", sample)], compress=True)
        for nested in (False, True):
            data = archive([("nested.zip", inner)]) if nested else inner
            limit = max(len(sample), len(inner))
            self.assertLess(limit, 5000)
            with patch("inspection.archive.dispatch", wraps=dispatch) as calls:
                result = _route(data, limit)
            order = [c.args[1].path for c in calls.call_args_list]
            self.assertEqual(order, ["nested.zip", "after.pdf"] if nested else ["after.pdf"])
            observation, = result["observations"]
            members = observation["file"]["members"]
            first, second = members[0]["members"] if nested else members
            self.assertEqual(first["warnings"], ["member_bytes_limit"])
            self.assertEqual(first["events"], ["check", "held"])
            self.assertEqual(second["state"], "inspected")
            self.assertEqual(observation["used"]["expanded_bytes"], len(sample)+(len(inner) if nested else 0))
            self.assertFalse(result["jobs"])
            hold, = result["decisions"][0]["holds"]
            self.assertEqual(hold["ordinals"], [1, 1] if nested else [1])

    def test_nested_budget_charges_container_and_each_child(self):
        sample = pdf()
        inner = archive([("a.pdf", sample), ("b.pdf", sample)], compress=True)
        data = archive([("collection.zip", inner)])
        limit = max(len(sample), len(inner))
        total = 2*len(sample) + len(inner)
        valid = _route(data, limit, expanded_bytes=total)
        self.assertEqual(valid["observations"][0]["used"]["expanded_bytes"], total)
        self.assertEqual(valid["jobs"][0]["reader"], "archive")
        short = _route(data, limit, expanded_bytes=total-1)
        self.assertFalse(short["jobs"])
        self.assertEqual(short["observations"][0]["failures"],
                         [dict(ordinals=[1, 2], category="oversized", reason="expanded_bytes_limit")])


class WorkbookTests(unittest.TestCase):
    def setUp(self):
        # These are fixed local test bytes, built within this process.
        with ZipFile(BytesIO(workbook(("Roads", "Drains")))) as book:
            self.parts = {name: book.read(name) for name in book.namelist()}
        self.rels = "xl/_rels/workbook.xml.rels"

    def route(self, parts):
        f = panel(archive(list(parts.items()), compress=True), "SBD.pdf", declared_mime="application/pdf")
        return replay(example(f, readers=["workbook", "archive"]))

    def check_held(self, parts):
        result = self.route(parts)
        self.assertFalse(result["jobs"])
        self.assertEqual(result["decisions"][0]["reader"], "review")
        self.assertFalse(result["complete"])

    def test_absolute_and_relative_worksheet_relationships(self):
        for prefix in (b"worksheets/", b"/xl/worksheets/"):
            parts = self.parts.copy()
            parts[self.rels] = parts[self.rels].replace(b"worksheets/", prefix)
            result = self.route(parts)
            self.assertEqual([j["reader"] for j in result["jobs"]], ["workbook"])
            self.assertEqual(result["decisions"][0]["sheets"], ["Roads", "Drains"])

    def test_metadata_only_and_missing_core_or_sheet_parts(self):
        self.check_held({"xl/workbook.xml": self.parts["xl/workbook.xml"]})
        self.check_held({k: v for k, v in self.parts.items() if not k.startswith("xl/worksheets/")})
        for name in self.parts:
            if name != "xl/workbook.xml":
                with self.subTest(missing=name):
                    self.check_held({k: v for k, v in self.parts.items() if k != name})

    def test_unresolved_ambiguous_and_external_parts(self):
        for name, old, new in [
            (self.rels, b"sheet2.xml", b"sheet1.xml"),
            (self.rels, b"sheet2.xml", b"gone.xml"),
            (self.rels, b"rId2", b"rId1"),
            (self.rels, b'Target="worksheets/sheet2.xml"', b'TargetMode="External" Target="worksheets/sheet2.xml"'),
            (self.rels, b"worksheets/sheet2.xml", b"../xl/worksheets/sheet2.xml"),
            (self.rels, b'relationships/worksheet"', b'relationships/styles"'),
            ("xl/workbook.xml", b"rId2", b"rId1"),
            ("xl/workbook.xml", b'r:id="rId2"', b'r:id="rId3"'),
            ("xl/workbook.xml", b'sheetId="2"', b'sheetId="1"'),
            ("_rels/.rels", b"xl/workbook.xml", b"other.xml"),
            ("[Content_Types].xml", b"worksheet+xml", b"styles+xml"),
            ("xl/worksheets/sheet1.xml", b"sheetData", b"ignored"),
        ]:
            with self.subTest(part=name, old=old, new=new):
                parts = self.parts.copy()
                self.assertIn(old, parts[name])
                parts[name] = parts[name].replace(old, new)
                self.check_held(parts)
