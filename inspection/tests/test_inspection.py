from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import stat
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from identity.model import encode
from inspection import inspect_document, validate
from inspection.cli import CASES, REPORT, main
from inspection.fixtures import archive, fixture, panel, pdf, workbook
from inspection.proofs import prove
from transfers.fixtures import add, panel as transfer_panel, response


class Inspection(unittest.TestCase):
    def test_original_cases_from_disk(self):
        with TemporaryDirectory() as folder:
            for n in range(1, 27):
                with self.subTest(n=n):
                    record = prove(n)
                    path = Path(folder) / (record["case"] + ".json")
                    path.write_text(encode(record))
                    saved = json.loads(path.read_text())
                    self.assertEqual(saved["pocket"], f"C046.{n - int(n > 10):02}")
                    self.assertEqual(sha256(encode(saved["fixture"]).encode()).hexdigest(),
                                     saved["input_sha256"])
                    self.assertEqual(encode(inspect_document(saved["fixture"])), encode(saved["decision"]))
                    self.assertTrue(saved["mutation_detected"].startswith("Incorrect report."))
        self.assertEqual(CASES["C046.10"], (10, 11))
        self.assertEqual(CASES["C046.11"], (12,))
        self.assertEqual(CASES["C046.25"], (26,))

    def test_verified_resume_requires_complete_matching_object(self):
        body = pdf(3)
        saved = transfer_panel()
        add(saved, response(body, cut=170))
        add(saved, response(body, offset=170))
        data = dict(transfer=saved, name="finished.pdf")
        with self.assertRaises(ValueError):
            inspect_document(data)
        data["body_b64"] = b64encode(body).decode()
        report = inspect_document(data)
        self.assertEqual(report["file"]["page_count"], 3)
        self.assertTrue(validate(data, report))
        data["body_b64"] = b64encode(body.replace(b"Schedule", b"Abstract")).decode()
        with self.assertRaises(ValueError):
            inspect_document(data)

    def test_no_inspection_withheld_or_stale(self):
        for grant in (dict(metadata=False), dict(collection=False), dict(binding="other")):
            data = fixture(5)
            data["transfer"]["grant"].update(grant)
            with patch("inspection.report.read_pdf", side_effect=AssertionError):
                with self.assertRaises(ValueError):
                    inspect_document(data)
        data = fixture(5)
        add(data["transfer"], response(b"%PDF-1.3"))
        with self.assertRaises(ValueError):
            inspect_document(data)

    def test_scope_bound_to_last_attempt(self):
        data = fixture(5)
        old = inspect_document(data)
        add(data["transfer"], response(pdf(), tag="two"))
        new = inspect_document(data)
        self.assertEqual(old["route"]["scope"], new["route"]["scope"])
        self.assertNotEqual(old["transfer_reference"], new["transfer_reference"])
        old["route"]["scope"]["source_key"] = "other"
        with self.assertRaisesRegex(ValueError, "source_key"):
            validate(data, old)

    def test_drawing_paths_and_encryption(self):
        bundle = archive([("lot-1/plan.dwg", b"AC1024" + bytes(10)),
                          ("lot-2/plan.dwg", b"AC1027" + bytes(10)),
                          ("front.pdf", pdf(encrypted=True))], compress=True)
        data = panel(bundle, "Main package.ZIP")
        original = deepcopy(data)
        with patch("socket.socket", side_effect=AssertionError):
            result = inspect_document(data)
        self.assertEqual(data, original)
        self.assertFalse(result["publication_allowed"])
        self.assertEqual(result["file"]["collisions"], [])
        rows = result["file"]["members"]
        self.assertEqual([r["path"] for r in rows], ["lot-1/plan.dwg", "lot-2/plan.dwg", "front.pdf"])
        self.assertNotEqual(rows[0]["sha256"], rows[1]["sha256"])
        self.assertEqual((rows[2]["state"], rows[2]["preview"]), ("encrypted", "held"))
        self.assertNotIn("pages", rows[2])
        self.assertNotIn("data_b64", encode(result))

    def test_one_tree_budget(self):
        inner = archive([("part.pdf", pdf())])
        outer = archive([("inner.zip", inner)])
        data = panel(outer, "forms.zip", limits={"expanded_bytes": len(inner)+len(pdf())-1})
        report = inspect_document(data)
        self.assertEqual(report["used"]["expanded_bytes"], len(inner))
        self.assertEqual(report["failures"][0]["ordinals"], [1, 1])
        self.assertEqual(report["failures"][0]["reason"], "expanded_bytes_limit")
        data["limits"] = dict(members=1)
        self.assertEqual(inspect_document(data)["failures"][0]["reason"], "members_limit")
        for bad in ({"depth": True}, {"members": 101}, {"pages": 0}, {"unknown": 1}):
            data["limits"] = bad
            with self.assertRaises(ValueError):
                inspect_document(data)

    def test_corrupt_declared_length_and_crc(self):
        data = bytearray(archive([("tiny", b"ab"*300)], compress=True))
        pos = data.index(b"PK\x01\x02")
        for location in (22, pos+24):
            struct.pack_into("<I", data, location, 4)
        report = inspect_document(panel(bytes(data), "files.zip", limits=dict(expanded_bytes=4)))
        self.assertEqual(report["failures"][0]["reason"], "invalid_deflate_size")
        self.assertLessEqual(report["used"]["expanded_bytes"], 4)
        data = archive([("form.pdf", pdf())]).replace(b"Schedule", b"Abstract")
        result = inspect_document(panel(data, "f.zip"))
        self.assertEqual(result["failures"][0]["reason"], "invalid_crc")
        self.assertNotIn("sha256", result["file"]["members"][0])

    def test_reject_special_files_and_unsafe_paths(self):
        names = ["C:/x", "folder\\file", "/abs", "a//b", "a/../b", "a/．．/b"]
        data = archive([(name, pdf()) for name in names])
        report = inspect_document(panel(data, "paths.zip"))
        self.assertEqual(len(report["failures"]), len(names))
        self.assertEqual(report["used"]["expanded_bytes"], 0)
        raw = bytearray(archive([("alias", b"target")]))
        struct.pack_into("<I", raw, raw.index(b"PK\x01\x02")+38, (stat.S_IFLNK | 0o777) << 16)
        report = inspect_document(panel(bytes(raw), "links.zip"))
        self.assertEqual(report["failures"][0]["reason"], "special_entry")

    def test_casefold_collisions_and_empty_directory(self):
        data = archive([("docs/", b""), ("docs/É.pdf", pdf()), ("docs/e\u0301.pdf", pdf(3))],
                       compress=True)
        info = inspect_document(panel(data, "drawings.zip"))["file"]
        self.assertEqual(info["collisions"], [[2, 3]])
        self.assertEqual(info["members"][0]["kind"], "directory")
        self.assertEqual(info["members"][2]["page_count"], 3)

    def test_workbook_content_beats_declared_suffix(self):
        raw = workbook(("Cost", "Site"), formula=True, macro=True, external=True)
        with patch("socket.socket", side_effect=AssertionError):
            info = inspect_document(panel(raw, "SBD.pdf", declared_mime="application/pdf"))["file"]
        self.assertEqual(info["kind"], "spreadsheet")
        self.assertEqual(info["sheets"], ["Cost", "Site"])
        self.assertEqual(info["formula_count"], 2)
        self.assertFalse(info["external_refresh"] or info["formulas_executed"] or info["macros_executed"])
        self.assertIn("mime_mismatch", info["warnings"])
        self.assertNotIn("rates.example", encode(info))

    def test_workbook_ambiguous_xml(self):
        for xml in (b"<!DOCTYPE x><workbook/>", b"<workbook", b"\xff\xfe<\x00"):
            raw = archive([("xl/workbook.xml", xml)])
            info = inspect_document(panel(raw, "x.xlsx"))["file"]
            self.assertEqual(info["state"], "malformed")
            self.assertEqual(info["preview"], "held")
            self.assertNotIn("sheets", info)
        duplicate = workbook(("Lab", "lab"))
        self.assertEqual(inspect_document(panel(duplicate, "x.xlsx"))["failures"][0]["reason"],
                         "invalid_sheets")

    def test_pdf_conflicts_and_unknown_text(self):
        for raw in (pdf().replace(b"/Count 1", b"/Count 2"), pdf().replace(b"[3 0 R]", b"[2 0 R]"),
                    pdf().replace(b"0000000015", b"0000000016")):
            record = inspect_document(panel(raw, "x.pdf"))["file"]
            self.assertEqual(record["state"], "malformed")
            self.assertEqual(record["preview"], "held")
        raw = pdf().replace(b"Tj ET", b"xx ET")
        record = inspect_document(panel(raw, "x.pdf"))["file"]
        self.assertEqual(record["pages"][0]["text_layer"], "unknown")
        self.assertIn("text_layer_unknown", record["warnings"])
        limited = inspect_document(panel(pdf(3), "x.pdf", limits=dict(pages=2)))
        self.assertEqual(limited["failures"][0]["reason"], "pages_limit")

    def test_cli_refuses_overwrites_and_duplicate_json(self):
        with TemporaryDirectory() as folder, redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            root = Path(folder)
            path = root / "source.json"
            path.write_text(encode(fixture(1)))
            args = ["inspect", "document", "--input", str(path), "--out", str(root / "result")]
            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(sorted(pool.map(main, [args, args])), [0, 1])
            out = root / "result" / REPORT
            self.assertEqual(out.stat().st_mode & 0o777, 0o600)
            saved = out.read_bytes()
            self.assertEqual(main(args), 1)
            self.assertEqual(out.read_bytes(), saved)
            path.write_text('{"name":"injected",' + encode(fixture(1))[1:])
            args[-1] = str(root / "other")
            self.assertEqual(main(args), 1)
            self.assertFalse((root / "other").exists())
            path.unlink()
            path.symlink_to(out)
            self.assertEqual(main(args), 1)
