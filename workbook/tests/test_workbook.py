"""Caller, boundary and replay checks with synthetic local inputs only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from identity.model import encode
from ingestion.fixtures import _compound
from inspection.fixtures import archive, workbook as sample
from workbook import inspect_sheets, replay, validate
from workbook.cli import CASES, REPORT, main
from workbook.fixtures import fixture, num, package, reviewed, row, sheet
from workbook.proofs import _mutate, prove


def raw(rows, **options):
    return package([("Works", "visible", sheet(rows))], **options)


def alter(data, path, before, after):
    with ZipFile(BytesIO(data)) as saved:
        entries = {name: saved.read(name) for name in saved.namelist()}
    assert before in entries[path]
    entries[path] = entries[path].replace(before, after)
    return archive(list(entries.items()), compress=True)


class Reading(TestCase):
    def test_hidden_and_absent(self):
        cover = sheet(row(1, '<c r="C1"><f>Extras!B3*2</f><v/></c>'))
        value = sheet(row(3, num("B3", 12)))
        for absolute in (False, True):
            source = package([("Index", "visible", cover), ("Extras", "hidden", value)], absolute=absolute)
            result = inspect_sheets(source)
            self.assertIsNone(result["source"])
            self.assertTrue(validate(source, result))
            self.assertFalse(result["formulas_executed"])
            first, second = result["sheets"]
            self.assertEqual(second["state"], "hidden")
            self.assertEqual(second["cells"]["B3"]["value"], 12)
            entry = first["cells"]["C1"]
            self.assertEqual(entry["formula"], "=Extras!B3*2")
            self.assertEqual(entry["cache"], "absent")
            self.assertFalse(entry["blank"])
            self.assertIsNone(entry["value"])
            self.assertEqual(entry["evidence"]["sha256"], sha256(source).hexdigest())

    def test_numeric_forms_dates_and_precision(self):
        values = row(8, num("B8", "0.0745", 1) + num("C8", 59, 2) + num("D8", 60, 2)
                     + num("E8", "61.5", 2) + num("F8", "1.000000000000001E+5"))
        result = inspect_sheets(raw(values))
        cells = result["sheets"][0]["cells"]
        self.assertEqual(cells["B8"]["display"], "7.5%")
        self.assertEqual(cells["C8"]["date"], "1900-02-28")
        self.assertIsNone(cells["D8"]["date"])
        self.assertIn("ambiguous_1900_serial", result["warnings"])
        self.assertEqual(cells["E8"]["date"], "1900-03-01")
        self.assertEqual(cells["F8"]["raw"], "1.000000000000001E+5")
        self.assertEqual(inspect_sheets(raw(row(1, num("A1", 0, 2)), epoch=True))
                         ["sheets"][0]["cells"]["A1"]["date"], "1904-01-01")

    def test_zero_boolean_empty_shared_error_and_text(self):
        source = raw(row(5, '<c r="A5"><f>1-1</f><v>0</v></c><c r="B5" t="b"><v>0</v></c>'
                            '<c r="C5" t="s"><v>0</v></c><c r="D5" t="e"><v>#DIV/0!</v></c>'
                            '<c r="E5" t="inlineStr"><is><t>=unchanged</t></is></c>'
                            '<c r="F5"><f t="shared" si="2"/></c><c r="G5"/>'),
                     strings='<si><t xml:space="preserve"> हिंदी  </t></si>')
        result = inspect_sheets(source)
        cells = result["sheets"][0]["cells"]
        self.assertEqual(cells["A5"]["cache"], "supplied")
        self.assertIs(type(cells["A5"]["value"]), int)
        self.assertIs(cells["B5"]["value"], False)
        self.assertEqual(cells["C5"]["value"], " हिंदी  ")
        self.assertEqual(cells["D5"]["value"], "#DIV/0!")
        self.assertEqual(cells["E5"]["value"], "=unchanged")
        self.assertIsNone(cells["E5"]["formula"])
        self.assertEqual(cells["F5"]["formula_attributes"]["si"], "2")
        self.assertFalse(cells["F5"]["blank"])
        self.assertTrue(cells["G5"]["blank"])
        self.assertNotIn("H5", cells)
        self.assertIn("formula_text_unavailable", result["warnings"])

    def test_spreadsheetml_strings_decode_once(self):
        spelling = "part_x005F_x0041_ _x000D_ _x005f_x000d_ _xD83D__xDE0A_"
        original = "part_x0041_ \r _x000d_ 😊"
        literal = "_X0041_ _x0G00_ __price_in_₹__"
        data = raw(row(1, '<c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>0</v></c>'
                          f'<c r="C1" t="inlineStr"><is><t>{spelling}</t></is></c>'
                          f'<c r="D1" t="inlineStr"><is><t>{literal}</t></is></c>'
                          '<c r="E1" t="inlineStr"><is><r><t>_x00</t></r><r><t>41_</t></r></is></c>'
                          '<c r="F1" t="s"><v>1</v></c>'),
                   strings=f'<si><r><t>{spelling}</t></r></si><si><t>{literal}</t></si>')
        for blob in (data, reviewed(data)):
            snapshot = inspect_sheets(blob)
            self.assertTrue(validate(blob, json.loads(encode(snapshot))))
            cells = snapshot["sheets"][0]["cells"]
            for ref in ("A1", "B1", "C1"):
                self.assertEqual(cells[ref]["value"], original)
                self.assertEqual(cells[ref]["escaped_text"], spelling)
                self.assertEqual(cells[ref]["raw"], None if ref == "C1" else "0")
            self.assertEqual(cells["A1"]["shared_index"], cells["B1"]["shared_index"])
            self.assertEqual(cells["D1"]["value"], literal)
            self.assertEqual(cells["F1"]["value"], literal)
            self.assertEqual(cells["E1"]["value"], "_x0041_")
            self.assertEqual(snapshot["sha256"], sha256(data).hexdigest())

    def test_reject_isolated_utf16_units(self):
        for text in ("_xD800_", "_xDABE_A", "_xdc00_"):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "text escape"):
                inspect_sheets(raw(row(1, f'<c r="A1" t="inlineStr"><is><t>{text}</t></is></c>')))

    def test_passive_parts_and_named_references(self):
        data = package([("O'Neil", "visible", sheet(row(5, num("D5", "2.35"))))],
                       names="""<definedName name="Totals" localSheetId="0">'O''Neil'!$D$5</definedName>
                                <definedName name="Deferred">OFFSET(D5,1,2)</definedName>""",
                       macro=True, embedding=True, external=True)
        with patch("socket.socket", side_effect=AssertionError), patch("subprocess.Popen", side_effect=AssertionError):
            result = inspect_sheets(data)
        mapped, unknown = result["defined_names"]
        self.assertEqual(mapped["scope"], "O'Neil")
        self.assertEqual(mapped["sheet"], "O'Neil")
        self.assertEqual(mapped["range"], "D5")
        self.assertIsNone(unknown["range"])
        self.assertEqual(len(result["objects"]), 2)
        self.assertFalse(result["network_started"])
        self.assertFalse(result["macros_executed"])
        self.assertFalse(result["external_relationships"][0]["retrieved"])

    def test_review_and_comparison(self):
        before = reviewed(sample(("First", "Last"), formula=True), "Custom.xlsx")
        after = reviewed(sample(("First", "Add")), "Custom.xlsx")
        pair = dict(before=before, after=after)
        result = replay(pair)
        self.assertEqual(result["added_sheets"], ["Add"])
        self.assertEqual(result["removed_sheets"], ["Last"])
        self.assertTrue(validate(pair, result))
        self.assertEqual(result["before"]["source"]["name"], "Custom.xlsx")
        after["file"]["name"] = "Elsewhere.xlsx"
        with self.assertRaises(ValueError):
            replay(pair)

    def test_review_failure(self):
        for action in ("stale", "wrong", "absent", "modified", "unscoped"):
            with self.subTest(action=action):
                data = reviewed(sample())
                grant = data["manifest"]["grants"][0]
                if action == "stale":
                    grant["expires"] = "2026-04-07T12:30:00Z"
                if action == "wrong":
                    grant["readers"] = ["pdf"]
                if action == "absent":
                    data["manifest"]["grants"] = []
                if action == "modified":
                    grant["sha256"] = "a" * 64
                if action == "unscoped":
                    data["tenant"] = "changed"
                with self.assertRaises(ValueError):
                    inspect_sheets(data)

    def test_missing_unknown_or_malformed(self):
        samples = [b"", b"not a sheet", bytes(4194305), _compound(False), _compound(True)[:50],
                   sample()[:-5], archive([("../bad", b"")]), archive([("a", b"a"), ("A", b"a")]),
                   archive([("xl/workbook.xml", bytes(4194305))], compress=True)]
        for bad in samples:
            with self.assertRaises(ValueError):
                inspect_sheets(bad)

    def test_xml_and_binding_failures(self):
        data = raw(row(3, num("D3", 1)))
        path = "xl/worksheets/sheet1.xml"
        rel = "xl/_rels/workbook.xml.rels"
        for member, old, new in [
                (path, b"<worksheet ", b'<?xml version="1.0" encoding="utf-16"?><worksheet '),
                (path, b"<sheetData>", b"<!DOCTYPE test><sheetData>"),
                (path, b"<sheetData>", b"<sheetData/><sheetData>"),
                (path, b"</row>", b'<c r="D3"/></row>'),
                (path, b"D3", b"D4"), (path, b"D3", b"XFE3"), (path, b's="0"', b's="400"'),
                (path, b"<v>1", b"<v>NaN"), (path, b"<v>1", b"<v>1e999999999"),
                (path, b"<v>1", b"<v>1</v><v>1"),
                (rel, b"worksheets/sheet1.xml", b"../other.xml"),
                (rel, b'Internal', b'External'),
                ("xl/workbook.xml", b'date1904="0"', b'date1904="maybe"')]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                inspect_sheets(alter(data, member, old, new))
        with self.assertRaises(ValueError):
            inspect_sheets(raw(row(1, '<c r="A1" t="s"><v>2</v></c>'), strings="<si><t>No</t></si>"))
        with self.assertRaises(ValueError):
            inspect_sheets(package([("BOQ", "visible", sheet("")), ("boq", "visible", sheet(""))]))

    def test_stream_failure_after_batch_and_bounds(self):
        rows = "".join(row(i, num(f"C{i}", i)) for i in range(1, 201))
        data = raw(rows)
        stream = inspect_sheets(data)["sheets"][0]["stream"]
        self.assertEqual(stream["checkpoints"][0]["last_row"], 200)
        self.assertEqual(stream["tail_rows"], 0)
        with self.assertRaises(ValueError):
            inspect_sheets(alter(data, "xl/worksheets/sheet1.xml", b"</worksheet>", b""))
        with self.assertRaisesRegex(ValueError, "Row limit"):
            inspect_sheets(raw("".join(row(i, "") for i in range(1, 20002))))
        with self.assertRaisesRegex(ValueError, "Expanded text limit"):
            inspect_sheets(raw("".join(row(i, f'<c r="A{i}" t="s"><v>0</v></c>') for i in range(1, 5001)),
                               strings="<si><t>" + "Z"*900 + "</t></si>"))


class Cases(TestCase):
    def test_ordered_cases_and_saved_replay(self):
        self.assertEqual(CASES["C055.07"], (7, 8))
        for n in range(1, 27):
            with self.subTest(n=n):
                record = prove(n)
                self.assertEqual(record["pocket"], f"C055.{n-int(n>7):02}")
                self.assertIn(n, CASES[record["pocket"]])
                self.assertEqual(record["input_sha256"], sha256(encode(record["fixture"]).encode()).hexdigest())
                saved = json.loads(encode(record))
                self.assertEqual(encode(replay(saved["fixture"])), encode(saved["decision"]))
                wrong = deepcopy(saved["decision"])
                _mutate(n, wrong)
                self.assertNotEqual(wrong, saved["decision"])

    def test_cli_and_concurrent_no_replace(self):
        with TemporaryDirectory() as where, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(where)
            args = ["workbook", "inspect-sheets", "--case", "C055.07", "--out", where]
            self.assertEqual(main(args), 0)
            for n in (7, 8):
                saved = json.loads((path / f"P055.{n:02}" / REPORT).read_text())
                self.assertTrue(validate(saved["fixture"], saved["decision"]))
            source = path / "review.json"
            source.write_text(encode(saved["fixture"]))
            args = ["workbook", "inspect-sheets", "--input", str(source), "--out", where]
            with ThreadPoolExecutor(2) as workers:
                self.assertEqual(sorted(workers.map(main, (args, args))), [0, 1])
            report = path / REPORT
            original = report.read_bytes()
            self.assertEqual(json.loads(original), saved["decision"])
            self.assertEqual(report.stat().st_mode & 0o077, 0)
            self.assertEqual(main(args), 1)
            self.assertEqual(original, report.read_bytes())
            source.write_text('{"file":{},"file":{},"manifest":{}}')
            self.assertEqual(main([*args[:-1], str(path / "other")]), 1)
            self.assertFalse((path / "other" / REPORT).exists())

    def test_exact_report(self):
        data = fixture(14)
        report = replay(data)
        report["sheets"][0]["cells"]["G5"]["value"] = False
        with self.assertRaisesRegex(ValueError, "G5.value"):
            validate(data, report)
