from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import stat
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import warnings
from zipfile import ZipFile

from drawings import inspect_members, save_checkpoint, validate
from drawings.cli import CASES, REPORT, main
from drawings.fixtures import dxf, fixture, png, synthetic_editions
from identity.model import encode
from inspection.fixtures import archive, panel, pdf, workbook
from transfers.fixtures import add, panel as transfer_panel, response


def inspect(data, **options):
    options.setdefault("verify", "all")
    return inspect_members(panel(data, "set.zip", **options))


class Drawings(unittest.TestCase):
    def test_cases_replay_from_disk(self):
        self.assertEqual(CASES["C059.01"], (1,))
        self.assertEqual(CASES["C059.02"], (2, 3))
        self.assertEqual(CASES["C059.03"], (4,))
        self.assertEqual(CASES["C059.25"], (26,))
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            self.assertEqual(main(["drawings", "inspect-members", "--case", "all", "--out", directory]), 0)
            for n in range(1, 27):
                case = f"P059.{n:02}"
                record = json.loads((Path(directory)/case/REPORT).read_text())
                self.assertEqual(record["case"], case)
                self.assertEqual(record["pocket"], f"C059.{n-int(n>2):02}")
                self.assertEqual(record["result"], "pass")
                self.assertEqual(record["replay"], "pass")
                raw = encode(record["fixture"]).encode()
                self.assertEqual(sha256(raw).hexdigest(), record["input_sha256"])
                self.assertEqual(encode(inspect_members(record["fixture"])), encode(record["decision"]))
                self.assertTrue(record["mutation_detected"].startswith("Changed archive."))

    def test_mixed_evidence(self):
        reports = [inspect_members(saved) for saved in synthetic_editions()]
        self.assertEqual([r["inventory"]["entries"] for r in reports], [30, 72])
        rows = [row for report in reports for row in report["members"]]
        self.assertEqual(len({row["reference"] for row in rows}), 102)
        verified = [r for r in rows if r["verified"]]
        self.assertEqual(len(verified), 13)
        self.assertTrue(all(r["kind"] == "workbook" and r["workbook"]["sheets"] and
                            not r["workbook"]["formulas_executed"] for r in verified))
        self.assertEqual(sum(r["state"] == "inventory_only" and "sha256" not in r for r in rows), 89)
        self.assertTrue(all(r["state"] == "partial" for r in reports))

    def test_exact_duplicates_and_same_bytes_across_lots(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            data = archive([("zone/é.pdf", pdf()), ("zone/é.pdf", pdf())])
        reports = []
        for lot in ("1", "2"):
            transfer = transfer_panel("zip", lot)
            add(transfer, response(data, mime="application/zip"))
            reports.append(inspect_members(dict(transfer=transfer, name="package.zip", verify=[2])))
        first, second = reports[0]["members"]
        self.assertEqual(first["path"], second["path"])
        self.assertNotEqual(first["offset"], second["offset"])
        self.assertEqual(reports[0]["collisions"], [[1, 2]])
        self.assertEqual(first["state"], "inventory_only")
        self.assertTrue(second["verified"])
        self.assertEqual(len({r["reference"] for report in reports for r in report["members"]}), 4)

    def test_inventory_reads_no_contents(self):
        with patch("drawings.reader._expand", side_effect=AssertionError):
            self.assertEqual(inspect_members(fixture(9))["inventory"]["inventory_only"], 2)
            self.assertEqual(inspect_members(fixture(4))["used"]["expanded_bytes"], 0)
            self.assertEqual(inspect_members(fixture(8))["inventory"]["gated"], 1)

    def test_refuse_unknown_selector_and_unavailable_source(self):
        for choice in ([True], [1, 1], [0], [2], "1", None):
            with self.assertRaises(ValueError):
                inspect_members(dict(fixture(2), verify=choice))
        for reason in (dict(metadata=False), dict(collection=False), dict(binding="other")):
            saved = fixture(1)
            saved["transfer"]["grant"].update(reason)
            with self.assertRaises(ValueError):
                inspect_members(saved)
        for limits in (dict(depth=3), dict(pixels=True), dict(ratio=101), dict(expanded_bytes=20_000_001)):
            with self.assertRaises(ValueError):
                inspect_members(dict(fixture(1), limits=limits))

    def test_final_206_requires_matching_bytes(self):
        data = archive([("sheet.pdf", pdf())])
        transfer = transfer_panel("zip")
        add(transfer, response(data, cut=50, mime="application/zip"))
        add(transfer, response(data, offset=50, mime="application/zip"))
        saved = dict(name="package.zip", transfer=transfer, verify=[1])
        with self.assertRaises(ValueError):
            inspect_members(saved)
        with self.assertRaises(ValueError):
            inspect_members(dict(saved, body_b64=b64encode(data[1:]).decode()))
        saved["body_b64"] = b64encode(data).decode()
        decision = inspect_members(saved)
        self.assertEqual(decision["inventory"]["available"], 1)
        self.assertTrue(validate(saved, decision))
        decision["source"]["route"]["scope"]["source_key"] = "different"
        with self.assertRaisesRegex(ValueError, "source_key"):
            validate(saved, decision)

    def test_partial_and_ambiguous_workbooks(self):
        with ZipFile(BytesIO(workbook())) as source:
            parts = [(name, source.read(name)) for name in source.namelist()]
        partial = archive([(path, data) for path, data in parts if "sheet1.xml" not in path])
        bad = archive([(path, data.replace(b'Id="rId1"', b'Id="other"')) for path, data in parts])
        report = inspect(archive([("rates.xlsx", partial), ("bid.xlsx", bad),
                                  ("real.bin", workbook(formula=True, macro=True))]))
        self.assertEqual(report["inventory"]["verified_workbooks"], 1)
        self.assertEqual(report["members"][0]["warnings"], ["missing_or_duplicate_sheet"])
        self.assertEqual(report["members"][1]["warnings"], ["unknown_sheet"])
        book = report["members"][2]["workbook"]
        self.assertEqual(book["formula_count"], 1)
        self.assertFalse(book["macros_executed"])

    def test_canonical_ooxml_targets(self):
        with ZipFile(BytesIO(workbook(("West", "East")))) as source:
            parts = [(name, source.read(name)) for name in source.namelist()]

        def changed(target, mode=b"Internal"):
            rebuilt = []
            for name, data in parts:
                if name == "_rels/.rels":
                    data = data.replace(b'"xl/workbook.xml"', b'"/xl/workbook.xml"')
                if name == "xl/_rels/workbook.xml.rels":
                    data = data.replace(b'Target="worksheets/sheet2.xml"',
                                        b'Target="' + target + b'" TargetMode="' + mode + b'"')
                rebuilt.append((name, data))
            return archive(rebuilt)

        valid = changed(b"/xl/worksheets/sheet2.xml")
        duplicate = changed(b"/xl/worksheets/sheet1.xml")
        external = changed(b"/xl/worksheets/sheet2.xml", b"External")
        report = inspect(archive([("mixed.xlsx", valid), ("duplicate.xlsx", duplicate),
                                  ("external.xlsx", external)]))
        self.assertEqual(report["inventory"]["verified_workbooks"], 1)
        mixed, repeated, remote = report["members"]
        self.assertEqual(mixed["workbook"]["sheets"], ["West", "East"])
        self.assertEqual(repeated["warnings"], ["missing_or_duplicate_sheet"])
        self.assertEqual(remote["warnings"], ["unknown_sheet"])
        invalid = [b"//xl/worksheets/sheet2.xml", b"https://board.example/worksheets/sheet2.xml",
                   b"/xl/worksheets/../worksheets/sheet2.xml", b"worksheets/./sheet2.xml",
                   b"worksheets/%2e%2e/sheet2.xml", b"worksheets//sheet2.xml",
                   b"worksheets/sheet2.xml?x=.xml", b"worksheets/sheet2.xml#fragment.xml",
                   b"worksheets\\sheet2.xml"]
        bad = inspect(archive([(f"{i}.xlsx", changed(target)) for i, target in enumerate(invalid)]))
        self.assertEqual(bad["inventory"]["verified_workbooks"], 0)
        for row in bad["members"]:
            self.assertEqual(row["warnings"], ["invalid_sheet_target"])

    def test_nested_budgets_and_failures(self):
        child = archive([("inside.pdf", pdf())])
        parent = archive([("inner.zip", child), ("outside.pdf", pdf())])
        report = inspect(parent, limits=dict(expanded_bytes=len(child)+len(pdf())))
        self.assertEqual(report["members"][0]["state"], "available")
        self.assertEqual(report["members"][1]["warnings"], ["expanded_bytes_limit"])
        report = inspect(parent, limits=dict(members=2))
        self.assertEqual(report["members"][0]["warnings"], ["members_limit"])
        self.assertEqual(report["members"][1]["state"], "available")
        report = inspect(archive([("child.zip", archive([("big", bytes(4200))], compress=True))]))
        self.assertEqual(report["members"][0]["archive"]["members"][0]["warnings"], ["ratio_limit"])
        data = bytearray(archive([("bad.pdf", pdf()), ("good.pdf", pdf())]))
        data[data.index(pdf())+1] ^= 1
        report = inspect(bytes(data), limits=dict(expanded_bytes=len(pdf())))
        self.assertEqual(report["members"][0]["warnings"], ["invalid_crc"])
        self.assertEqual(report["members"][1]["warnings"], ["expanded_bytes_limit"])
        self.assertEqual(report["used"]["expanded_bytes"], len(pdf()))

    def test_forged_sizes_and_offset(self):
        bad = bytearray(archive([("x", bytes(4200))], compress=True))
        directory = bad.index(b"PK\x01\x02")
        for offset in (22, directory+24):
            struct.pack_into("<I", bad, offset, 100)
        report = inspect(bytes(bad))
        self.assertEqual(report["members"][0]["state"], "upstream_integrity_failure")
        self.assertFalse(report["members"][0]["verified"])
        self.assertEqual(report["used"]["expanded_bytes"], 100)
        struct.pack_into("<I", bad, directory+42, 5)
        report = inspect(bytes(bad))
        self.assertIsNone(report["inventory"])
        self.assertIsNone(report["members"])

    def test_no_guessing_from_paths_or_titles(self):
        data = archive([("index", b"DRAWING INDEX\nBOQ ITEM 05 CITES A/14\n"),
                        ("A14.dxf", dxf("DRAWING A/14")),
                        ("extra.dxf", dxf("DRAWING A/14")), ("false.dxf", pdf()),
                        ("bad.dxf", dxf("DRAWING A/16", "REVISION A", "REVISION C SUPERSEDES B")),
                        ("alias.png", png(8))])
        report = inspect(data, limits=dict(pixels=3))
        index, _, _, false, bad, image = report["members"]
        edge = index["citations"][0]
        self.assertIsNone(edge["target"])
        self.assertEqual(edge["item"], "05")
        self.assertEqual(edge["status"], "ambiguous")
        self.assertEqual(false["kind"], "pdf")
        self.assertEqual(bad["warnings"], ["ambiguous_revision"])
        self.assertNotIn("drawing", bad)
        self.assertEqual(image["raster"]["target_width"], 1)

    def test_prefix_survives_process_exit_without_recounting(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "prefix.json"
            code = ("from drawings import save_checkpoint; from drawings.fixtures import fixture; "
                    "import os,sys; save_checkpoint(fixture(1), 1, sys.argv[1]); os._exit(17)")
            stopped = subprocess.run([sys.executable, "-B", "-c", code, str(path)], check=False)
            self.assertEqual(stopped.returncode, 17)
            original = fixture(1)
            prefix = json.loads(path.read_text())
            saved = dict(original, resume=prefix)
            resumed = inspect_members(saved)
            self.assertEqual(resumed.pop("resumed"), 1)
            fresh = inspect_members(original)
            fresh.pop("resumed")
            self.assertEqual(resumed, fresh)
            with self.assertRaises(FileExistsError):
                save_checkpoint(original, 1, path)
            for key, value in (("verify", [1]), ("name", "other.zip")):
                with self.assertRaises(ValueError):
                    inspect_members(dict(saved, **{key: value}))
            for key in ("offset", "path", "sha256"):
                forged = deepcopy(saved)
                forged["resume"]["members"][0][key] = None
                with self.assertRaises(ValueError):
                    inspect_members(forged)

    def test_private_cli(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(directory)
            path = root / "input.json"
            args = ["drawings", "inspect-members", "--input", str(path), "--out", str(root/"out")]
            output = root/"out"/REPORT
            for bad in ('{"name":"x","name":"y"}', ("x" * (4*1024*1024+1))):
                path.write_text(bad)
                self.assertEqual(main(args), 1)
                self.assertFalse(output.exists())
            saved = fixture(3)
            path.write_text(encode(saved))
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(main, [args, args])), [0, 1])
            self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
            self.assertTrue(validate(saved, json.loads(output.read_text())))
            before = output.read_bytes()
            self.assertEqual(main(args), 1)
            self.assertEqual(before, output.read_bytes())


if __name__ == "__main__":
    unittest.main()
