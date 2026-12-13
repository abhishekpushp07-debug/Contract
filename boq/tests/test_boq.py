from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from decimal import Decimal, localcontext
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tables import reopen
from boq import read_items, validate
from boq.cli import CASES, REPORT, main
from boq.fixtures import HEAD, book, edition, fixture, line, schedule, table


def first(report):
    return report["editions"][0]["files"][0]["packages"][0]


def read(file, complete=True):
    return first(read_items(schedule(edition(file, complete=complete))))


class Reading(TestCase):
    def test_adjustment_and_separate_cover(self):
        data = [line("a", "L/7", qty="4.50", rate=10, amount="45.00"),
                line("b", "L/8", qty=2, rate="1.25", amount="2.50"),
                [None, None, "Subtotal", None, None, None, "47.50"],
                [None, None, "Adjustment", None, None, None, "-3.25"]]
        package = read(book(data, name="Bill", cover=["Labour", 1, "Job", "44.25"]))
        self.assertEqual(package["cover"]["preview"], "Labour | 1 Job | 44.25")
        self.assertEqual(package["totals"]["item_count"], 2)
        self.assertEqual(package["totals"]["before_adjustment"], "47.50")
        self.assertEqual(package["totals"]["after_adjustment"], "44.25")
        wrong = read(book(data, cover=["Labour", 1, "Job", "91.75"]))
        self.assertEqual(wrong["totals"]["warnings"], ["cover_mismatch"])
        self.assertIsNone(wrong["totals"]["after_adjustment"])

    def test_separate_packages_and_lot(self):
        w = book([line()+["Bridge"], line(rate=14)+["Culvert"]], header=HEAD+["Package"])
        result = read_items(schedule(edition(w)))
        a, b = result["editions"][0]["files"][0]["packages"]
        self.assertEqual((a["lot"], b["lot"]), ("A", "A"))
        self.assertEqual((a["package"], b["package"]), ("Bridge", "Culvert"))
        self.assertEqual((a["totals"]["after_adjustment"], b["totals"]["after_adjustment"]), ("16", "28"))
        with self.assertRaises(ValueError):
            read(book([line()+["B"]], header=HEAD+["Lot"]))
        with self.assertRaises(ValueError):
            read(book([line()+["North"]], header=HEAD+["Package"], cover=["Work", 1, "Job", 16, "South"]))

    def test_actual_pdf_evidence(self):
        file = table([["G7", "Flashing", "m", "8.10", "2", "16.20"]])
        row, = read(file)["rows"]
        found = reopen(file["pdf"], row["cells"]["quantity"]["locator"])
        self.assertEqual(found["text"], "8.10")
        self.assertEqual(row["computed"], "16.20")
        file["pdf"]["hash"] = "a"*64
        with self.assertRaises(ValueError):
            read(file)

    def test_printed_pdf_lot_inside_and_outside_selection(self):
        data = [["13", "Surfacing", "m", "4", "16", "64"]]
        matching = table(data, above=["Schedule of Quantities for Lot A"])
        self.assertEqual(read(matching)["totals"]["after_adjustment"], "64")
        matching["pdf"]["regions"][0]["box"][3] = 682
        partial = read_items(schedule(edition(matching)))["editions"][0]
        self.assertFalse(partial["inventory_complete"])
        self.assertIsNone(partial["files"][0]["packages"][0]["totals"]["after_adjustment"])
        for title in ("Schedule of Quantities for Lot B", "Table for LOT No. B", "Lot B",
                      "Schedule for Lots A and B", "Schedule for Lot A / B"):
            with self.subTest(title=title):
                conflict = table(data, above=[title])
                with self.assertRaisesRegex(ValueError, "printed lot"):
                    read(conflict)
                conflict["pdf"]["regions"][0]["box"][3] = 682
                with self.assertRaisesRegex(ValueError, "printed lot"):
                    read(conflict)

    def test_printed_workbook_lot_in_name_cover_preamble_or_body(self):
        good = book([line()], name="Lot A", cover=["Schedule for Lot A", 1, "Job", 16])
        self.assertEqual(read(good)["totals"]["after_adjustment"], "16")
        for request in (
            book([line()], name="Lot B"),
            book([line()], name="Schedule LOT-B"),
            book([line()], cover=["Work in Lot B", 1, "Job", 16]),
            book([line()], preamble=[["Schedule of quantities for Lot", "B"]], start=2),
            book([line(desc="Stone facing for Lot B")]),
        ):
            with self.assertRaisesRegex(ValueError, "printed lot"):
                read(request)

    def test_printed_attachment_lot(self):
        data = [["07", "Valve", "m", "8", "4", "32"]]
        for request in (book([line()], filename="Rates-Lot-A.xlsx"),
                        table(data, filename="Rates-Lot_A.pdf")):
            self.assertEqual(read(request)["lot"], "A")
        for request in (book([line()], filename="Rates-Lot-B.xlsx"),
                        table(data, filename="Rates-Lot_B.pdf")):
            with self.assertRaisesRegex(ValueError, "printed lot"):
                read(request)

    def test_formula_cache_never_sets_rate(self):
        xml = ('<row r="2"><c r="A2"><v>3</v></c><c r="C2" t="str"><v>Grout</v></c>'
               '<c r="D2" t="str"><v>kg</v></c><c r="E2"><v>8</v></c>'
               '<c r="F2"><f>1+1</f><v>2</v></c></row>')
        package = read(book([], tail=xml))
        row, = package["rows"]
        self.assertEqual(row["cells"]["rate"]["cache"], "supplied")
        self.assertEqual(row["quote"], "unknown")
        self.assertIsNone(row["computed"])
        self.assertIsNone(package["totals"]["after_adjustment"])

    def test_missing_blank_zero_and_bad_rate(self):
        for value, state, total in ((line()[:5], "unknown", None), (line(rate=None), "unquoted", None),
                                    (line(rate=0), "quoted", "0"), (line(rate="free"), "unknown", None)):
            with self.subTest(state=state):
                result = read(book([value]))
                self.assertEqual(result["rows"][0]["quote"], state)
                self.assertEqual(result["totals"]["after_adjustment"], total)

    def test_exact_arithmetic_and_unsupported_rounding(self):
        with localcontext() as ctx:
            ctx.prec = 3
            item = read(book([line(qty="4.123456", rate="1.5")]))
            self.assertEqual(item["totals"]["after_adjustment"], "6.1851840")
        for row in (line(qty=Decimal("1.0009")), line(rate=20, amount=37), line(unit="bundle?")):
            self.assertIsNone(read(book([row]))["totals"]["after_adjustment"])

    def test_ambiguous_links_never_create_charge(self):
        a = line("Q")
        b = line("R", "L/5")+["Q"]
        p = read(book([a, a, b], header=HEAD+["Alternative to"]))
        self.assertIn("ambiguous_alternative", p["rows"][2]["issues"])
        self.assertIsNone(p["totals"]["after_adjustment"])
        p = read(book([b], header=HEAD+["GST"]))
        self.assertIn("unresolved_tax_basis", p["rows"][0]["issues"])

    def test_malformed_scope_or_header(self):
        f = book([line()])
        with self.assertRaises(ValueError):
            read_items(schedule(edition(f, f)))
        with self.assertRaises(ValueError):
            read_items(schedule(edition(f, book([line()], lot="B", reference="Other-7"))))
        with self.assertRaises(ValueError):
            read(book([line()], header=HEAD+["Rate"]))
        with self.assertRaises(ValueError):
            read(book([line()], suffix='<mergeCells count="1"><mergeCell ref="C2:D2"/></mergeCells>'))
        with self.assertRaises(ValueError):
            read(dict(f, sha256="0"*64))
        f["workbook"]["manifest"]["grants"].clear()
        with self.assertRaises(ValueError):
            read(f)

    def test_unknown_revisions_and_partial_removal(self):
        data = fixture(21)
        data["editions"][1]["complete"] = False
        result = read_items(data)
        self.assertEqual(result["comparisons"][0]["changes"][0]["kind"], "unresolved")
        with self.assertRaises(ValueError):
            read_items(dict(data, effective_revision="latest"))
        with self.assertRaises(ValueError):
            read_items(dict(data, editions=data["editions"]*2))

    def test_no_ordinal_join(self):
        a, b = line("4", "R/13"), line("5", "G/72")
        c = line("7", "H/7", "Deck")
        request = schedule(edition(book([a, b])),
                           edition(book([b, c, line("9", "R/13", qty=5)]), revision="R2"))
        changes = read_items(request)["comparisons"][0]["changes"]
        self.assertEqual([c["kind"] for c in changes], ["changed", "added"])
        self.assertEqual(changes[0]["fields"], ["serial", "quantity"])
        self.assertEqual(changes[0]["quantity_delta"], "+3")
        self.assertEqual(changes[1]["new_serial"], ["7"])

    def test_nonunique_code_and_dimension_change(self):
        base = edition(book([line()]))
        pair = schedule(base, edition(book([line("3"), line("4")]), revision="R2"))
        self.assertEqual(read_items(pair)["comparisons"][0]["changes"][0]["kind"], "unresolved")
        pair = schedule(base, edition(book([line(unit="m", qty=3)]), revision="R3"))
        self.assertIsNone(read_items(pair)["comparisons"][0]["changes"][0]["quantity_delta"])

    def test_detached_and_type_strict(self):
        panel = fixture(3)
        before = deepcopy(panel)
        report = read_items(panel)
        self.assertEqual(panel, before)
        first(report)["rows"][0]["scale"] = False
        with self.assertRaisesRegex(ValueError, "rows.0.scale"):
            validate(panel, report)
        with self.assertRaises(ValueError):
            read_items({"x": "a"*(4*1024*1024)})


class Command(TestCase):
    def test_all_case_ids_and_disk_replay(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            args = ["boq", "read-items", "--case", "all", "--out", tmp]
            self.assertEqual(main(args), 0)
            self.assertEqual(len(list(Path(tmp).glob("*/*.json"))), 26)
            for n in range(1, 27):
                pid, pocket = f"P056.{n:02}", f"C056.{n-int(n>6):02}"
                self.assertIn(n, CASES[pocket])
                report = json.loads((Path(tmp)/pid/REPORT).read_bytes(),
                                    object_pairs_hook=lambda pairs: dict(reversed(pairs)))
                self.assertEqual((report["case"], report["pocket"]), (pid, pocket))
                self.assertTrue(validate(report["fixture"], report["decision"]))
                self.assertTrue(report["mutation_detected"].startswith("BOQ mismatch at decision."))
            self.assertEqual(main(args), 1)

    def test_private_caller_and_no_overwrite(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(tmp)/"input.json"
            args = ["boq", "read-items", "--input", str(path), "--out", tmp]
            path.write_text('{"bad":1,"bad":2}')
            self.assertEqual(main(args), 1)
            panel = fixture(4)
            path.write_text(json.dumps(panel))
            self.assertEqual(main(args), 0)
            output = Path(tmp)/REPORT
            saved = output.read_bytes()
            self.assertEqual(output.stat().st_mode & 0o077, 0)
            self.assertTrue(validate(panel, json.loads(saved)))
            self.assertEqual(main(args), 1)
            self.assertEqual(output.read_bytes(), saved)
