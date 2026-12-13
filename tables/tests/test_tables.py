from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from identity.model import encode
from pdftext import Reader
from pdftext.fixtures import pdf, source
from tables import build_table, reopen, validate
from tables.cli import CASES, REPORT, main
from tables.fixtures import fixture, grid, request
from tables.proofs import prove


class ScheduleTests(unittest.TestCase):
    def test_two_pages_read_from_rules_even_with_reversed_text_order(self):
        merges = [(1, 1, 2, 1), (1, 2, 1, 2)]
        heading = [["Package", "Bid security", None], [None, "Unit", "Deposit"]]
        a = grid(heading+[["C-4", "INR", "₹1,325"], ["A-6", "USD", "12.50"]], merges=merges)
        b = grid(heading+[["C-1", "INR", "₹4,610"]], merges=merges, left=30, top=580,
                 widths=[115, 123, 180], above=["Continued from page 1"])
        b["runs"].reverse()
        data = request([a, b])
        original = deepcopy(data)
        decoded = build_table(data)
        self.assertEqual(original, data)
        manual = [(1, "C-4", "INR", "₹1,325"), (1, "A-6", "USD", "12.50"), (2, "C-1", "INR", "₹4,610")]
        self.assertEqual([(r["page"], r["package"], *r["values"][1:]) for r in decoded["rows"]], manual)
        self.assertEqual(decoded["preview"]["gaps"], [])
        self.assertEqual(len(decoded["headers"]), 1)
        self.assertEqual(decoded["headers"][0]["columns"][2]["parent"], "Bid security")
        last = decoded["cells"][decoded["rows"][2]["cells"][2]-1]
        opened = reopen(data, last["locator"])
        self.assertEqual((opened["page"], opened["box"], opened["text"]), (2, [268, 484, 448, 516], "₹4,610"))
        self.assertEqual(len(opened["runs"]), 2)
        self.assertFalse(decoded["publication_allowed"] or decoded["network_started"])
        wrong = deepcopy(decoded)
        wrong["rows"][0]["values"][2], wrong["rows"][2]["values"][2] = "₹4,610", "₹1,325"
        with self.assertRaisesRegex(ValueError, "rows.0.values.2"):
            validate(data, wrong)

    def test_title_and_package_heading_inside_frame(self):
        def schedule(code, deposit):
            return grid([["Schedule IX", None], [f"Lot {code}", None], ["Item", "Deposit"], ["X", deposit]],
                        merges=[(1, 1, 1, 2), (2, 1, 1, 2)])

        r = build_table(request([schedule("S-8", "200"), schedule("B-9", "710")]))
        self.assertEqual([row["package"] for row in r["rows"]], ["S-8", "B-9"])
        self.assertEqual([h["columns"][1]["label"] for h in r["headers"]], ["Deposit", "Deposit"])
        self.assertEqual(r["titles"][1]["text"], "Schedule IX")
        self.assertEqual(r["warnings"][0]["reason"], "inferred_continuation")
        changed = grid([["Item", "Deposit"], ["Y", "810"]], above=["continued from 1"])
        with self.assertRaisesRegex(ValueError, "Unconfirmed page"):
            build_table(request([schedule("S-8", "200"), changed]))

    def test_merged_ledger_does_not_propagate_beyond_its_cells(self):
        d = grid([["Lot", "EMD"], ["A.1", "10"], [None, "20"], [None, "30"], ["B", "40"]],
                 merges=[(2, 1, 2, 1)])
        report = build_table(request([d]))
        self.assertEqual([r["package"] for r in report["rows"]], ["A.1", "A.1", None, "B"])
        self.assertEqual(report["preview"]["gaps"], [3])
        with self.assertRaisesRegex(ValueError, "V1"):
            build_table(request([d], schema="V1"))

    def test_shifted_and_missing_fields(self):
        d = grid([["Lot", "Amount", "EMD"], ["A", "80", None], ["B", None, "20"]],
                 merges=[(2, 2, 2, 1)])
        report = build_table(request([d]))
        self.assertEqual(report["rows"][1]["values"], ["B", None, "20"])
        self.assertIn("ambiguous_row_span", report["rows"][1]["issues"])
        self.assertIn("missing_deposit", report["rows"][0]["issues"])
        self.assertEqual(report["preview"]["included"], [])

    def test_reject_contradictory_notes_and_mismatched_headings(self):
        a = grid([["Item", "Rate"], ["S", "460"]], above=["Schedule IV"])
        for b in (grid([["Item", "Rate"], ["B", "4"]], above=["continued from 2"]),
                  grid([["Rate", "Item"], ["4", "B"]], above=["continued from 1"]),
                  grid([["Item", "Rate"], ["B", "4"]], above=["Schedule V"])):
            with self.assertRaises(ValueError):
                build_table(request([a, b]))

    def test_reject_unsafe_body_and_sliced_regions(self):
        for bad in ([0, 2, 640, 680], [120, 614, 542, 682], [60, 648, 60, 650], [True, 2, 10, 12]):
            data = fixture(1)
            data["regions"][0]["box"] = bad
            with self.assertRaises(ValueError):
                build_table(data)
        d = grid([["Item", "Fee"], ["Pipe", "123"]])
        d["runs"].append(dict(x=304, y=630, text="456", hidden=True))
        with self.assertRaisesRegex(ValueError, "Unsafe text"):
            build_table(request([d]))

    def test_reject_ragged_unruled_and_broken_grid(self):
        matrix = [["Item", "Qty"], ["P", "40"], ["Q", "11"]]
        d = grid(matrix)
        d["lines"][1] = (300, 680, 300, 590)
        for page in (d, grid(matrix, ruled=False, offsets={(3, 2): -21})):
            with self.assertRaises(ValueError):
                build_table(request([page]))

    def test_duplicate_marker_or_serial_and_missing_footnote(self):
        for below in ([], ["* Conditional", "* Unrelated"]):
            page = grid([["Sr.No", "Deposit"], ["02", "40*"], ["02", "62"]], below=below)
            r = build_table(request([page]))
            self.assertIn("ambiguous_footnote", r["rows"][0]["issues"])
            self.assertIn("duplicate_serial", r["rows"][1]["issues"])
            self.assertEqual(r["cells"][3]["text"], "40*")
            self.assertIsNone(r["cells"][3]["value"])
            self.assertEqual(r["preview"]["gaps"], [1, 2])

    def test_split_requires_serial_match_cue_package_and_no_new_amount(self):
        head = ["Sr.No", "Package", "Description", "Rate"]
        first = grid([head, ["7", "C", "Earth...", "69"]])
        for serial, package, rate, cue in (("8", "C", None, True), ("7", "B", None, True),
                                            ("7", "C", "70", True), ("7", "C", None, False)):
            second = grid([head, [serial+" (cont.)", package, "work", rate]],
                          above=["continued from 1"] if cue else [])
            r = build_table(request([first, second]))
            self.assertEqual(len(r["rows"]), 2)
            self.assertEqual(r["rows"][0]["issues"], ["split_row"])
            self.assertEqual(r["rows"][1]["issues"], ["unconfirmed_fragment"])

    def test_package_conflict_is_visible_and_does_not_pick_one(self):
        page = grid([["Lot S8", None], ["Package", "Deposit"], ["T8", "920"]], merges=[(1, 1, 1, 2)])
        row = build_table(request([page]))["rows"][0]
        self.assertIsNone(row["package"])
        self.assertEqual(row["issues"], ["conflicting_package"])

    def test_region_binding_and_grants(self):
        request1 = fixture(3)
        locator = build_table(request1)["cells"][2]["locator"]
        for field, value in (("page", True), ("scope_id", "wrong"), ("box", [0, 0, 612, 792])):
            with self.assertRaises(ValueError):
                reopen(request1, dict(locator, **{field: value}))
        with self.assertRaises(ValueError):
            reopen(fixture(5), locator)
        altered = deepcopy(request1)
        altered["regions"][0]["box"][0] -= 1
        with self.assertRaises(ValueError):
            reopen(altered, locator)
        for change in ({"hash": "0"*64}, {"schema": "V3"}, {"verified": True},
                       {"regions": request1["regions"]*2}, {"regions": []}):
            with self.assertRaises(ValueError):
                build_table(dict(request1, **change))
        for what in ("grants", "terminal"):
            altered = deepcopy(request1)
            altered["source"]["manifest"][what].clear()
            with self.assertRaises(ValueError):
                build_table(altered)

    def test_invalid_ocr_claims(self):
        data = fixture(20)
        for k, v in (("scope_id", "bad"), ("box", [0, 0, 5, 5]), ("span", 124), ("text", "2410")):
            with self.assertRaises(ValueError):
                build_table(dict(data, ocr=[dict(data["ocr"][0], **{k: v})]))
        with self.assertRaises(ValueError):
            build_table(dict(data, ocr=data["ocr"]*2))
        drawing = grid([["Item", "EMD"], ["D", "200"]])
        evidence = source(pdf([drawing]), readers=("pdf", "review"))
        reader = Reader(evidence)
        page = reader.extract_page(reader.sha256, 1)
        claim = dict(page=1, scope_id=page["scope_id"], span=4, text="200", box=page["spans"][3]["box"])
        with self.assertRaisesRegex(ValueError, "OCR grant"):
            build_table(dict(source=evidence, hash=reader.sha256, ocr=[claim],
                             regions=[dict(page=1, box=drawing["box"])]))

    def test_stale_or_unattributed_review(self):
        data = fixture(25)
        for key, value in (("at", "2026-04-07T15:01:00Z"), ("reviewer", ""), ("before", "50"),
                           ("reason", "  "), ("after", "57"), ("after", "51\n99")):
            with self.assertRaises(ValueError):
                build_table(dict(data, edits=[dict(data["edits"][0], **{key: value})]))
        with self.assertRaises(ValueError):
            build_table(dict(data, edits=data["edits"]*2))

    def test_versioned_saved_inputs(self):
        data = fixture(24)
        both = build_table(data)
        prior = json.loads(encode(both["previous"]))
        self.assertNotIn("row_span", prior["cells"][0])
        self.assertTrue(validate(dict(data, schema="V1", compare_v1=False), prior))
        self.assertNotEqual(prior["selection"], both["selection"])


class PersistenceTests(unittest.TestCase):
    def test_stored_json_all_cases(self):
        self.assertEqual(CASES["C054.05"], (5, 6))
        self.assertEqual([n for i in range(1, 26) for n in CASES[f"C054.{i:02}"]], list(range(1, 27)))
        with TemporaryDirectory() as temp:
            for n in CASES["all"]:
                with self.subTest(n=n):
                    record = prove(n)
                    path = Path(temp)/record["case"]
                    path.write_text(encode(record), encoding="utf8")
                    saved = json.loads(path.read_bytes(), object_pairs_hook=lambda kv: dict(reversed(kv)))
                    self.assertEqual(encode(build_table(saved["fixture"])), encode(saved["decision"]))

    def test_private_cli_no_clobber_and_failures(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
            root = Path(temp)
            data = fixture(7)
            source = root/"input"
            source.write_text(encode(data), encoding="utf8")
            args = ["tables", "build-table", "--input", str(source), "--out"]
            output = root/"saved"
            self.assertEqual(main(args+[str(output)]), 0)
            path = output/REPORT
            raw = path.read_bytes()
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            self.assertTrue(validate(data, json.loads(raw)))
            self.assertEqual(main(args+[str(output)]), 1)
            self.assertEqual(raw, path.read_bytes())
            for content in (b'{"secret-name": 5, "secret-name": 9}', b"[", b"x"*4194305):
                source.write_bytes(content)
                self.assertEqual(main(args+[str(root/"bad")]), 1)
            self.assertFalse((root/"bad"/REPORT).exists())
            self.assertNotIn("secret-name", errors.getvalue())
