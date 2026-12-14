"""R33 group 4 (spreadsheet reading): A, B and A-prime runs on synthetic OOXML workbooks."""
import tempfile
import unittest
from pathlib import Path

from v3.r33 import fixtures as F
from v3.r33 import sheets as S
from v3.r33.core import Ledger, Rejected, digest


def checks(book, cells=(("B4", "=B2+B3", "12"), ("B5", "=B2*2", "10"))):
    return [F.verification(book["sha256"], cell, formula, cached) for cell, formula, cached in cells]


class TestR33_16(unittest.TestCase):
    """R33.16 Two schedules keep both sheet names and their own used ranges."""

    def test_a_original(self):
        got = S.used_ranges(S.read(F.two_schedules()))
        self.assertEqual([(s["name"], s["used"], s["cells"]) for s in got],
                         [("Schedule A", "A1:E3", 15), ("Schedule B", "A1:E2", 10)])

    def test_b_changed(self):
        base = S.used_ranges(S.read(F.two_schedules()))
        got = S.used_ranges(S.read(F.two_schedules(moved=True)))
        self.assertEqual([(s["name"], s["sheet_id"]) for s in got], [("Schedule A", 1), ("Schedule B", 2)])
        self.assertEqual((got[1]["used"], got[1]["declared"], got[1]["declared_matches"]), ("H20:L21", "A1:E3", False))
        self.assertEqual(got[1]["cells"], 10)
        self.assertEqual(got[0], base[0])

    def test_a_replay(self):
        first = S.used_ranges(S.read(F.two_schedules()))
        S.used_ranges(S.read(F.two_schedules(moved=True)))
        self.assertEqual(digest(S.used_ranges(S.read(F.two_schedules()))), digest(first))


class TestR33_17(unittest.TestCase):
    """R33.17 A hidden subtotal keeps its visibility flag and stays out of the priced items."""

    def test_a_original(self):
        got = S.row_kinds(S.read(F.subtotal_sheet()), "BOQ")
        self.assertEqual([(i["row"], i["amount"]) for i in got["items"]], [(2, "54000.00"), (4, "10800.00")])
        self.assertEqual([(s["row"], s["hidden"]) for s in got["subtotals"]], [(3, False), (5, False)])
        self.assertEqual(got["items_total"], "64800.00")

    def test_b_changed(self):
        base = S.row_kinds(S.read(F.subtotal_sheet()), "BOQ")
        got = S.row_kinds(S.read(F.subtotal_sheet(hide=True)), "BOQ")
        self.assertEqual([(s["row"], s["label"], s["hidden"], s["amount"]) for s in got["subtotals"]],
                         [(3, "Subtotal", True, "54000.00"), (5, "Total", False, "64800.00")])
        self.assertEqual((got["items"], got["items_total"], got["hidden_items"]), (base["items"], "64800.00", []))

    def test_a_replay(self):
        first = S.row_kinds(S.read(F.subtotal_sheet()), "BOQ")
        S.row_kinds(S.read(F.subtotal_sheet(hide=True)), "BOQ")
        self.assertEqual(digest(S.row_kinds(S.read(F.subtotal_sheet()), "BOQ")), digest(first))


class TestR33_18(unittest.TestCase):
    """R33.18 A formula without a verified cached result stays unresolved; nothing is executed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "formulas.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def run_book(self, cache=True):
        book = S.read(F.formula_sheet(cache))
        return S.formula_results(book, checks(book), self.ledger)

    def test_a_original(self):
        got = self.run_book()
        self.assertEqual([(c["cell"], c["state"], c["value"]) for c in got["cells"]],
                         [("B4", "resolved", "12"), ("B5", "resolved", "10")])
        self.assertFalse(got["executed"])
        self.assertEqual(self.ledger.rows(), [])

    def test_b_changed(self):
        base = self.run_book()
        got = self.run_book(cache=False)
        self.assertEqual(got["cells"][0], {"sheet": "Calc", "cell": "B4", "formula": "=B2+B3", "state": "unresolved",
                                           "value": None, "reason": "cache_absent"})
        self.assertEqual(got["cells"][1], base["cells"][1])
        self.assertFalse(got["executed"])
        unverified = S.formula_results(S.read(F.formula_sheet()), [])
        self.assertEqual({c["reason"] for c in unverified["cells"]}, {"cache_unverified"})
        self.assertEqual(len(self.ledger.rows()), 1)

    def test_a_replay(self):
        first = self.run_book()
        self.run_book(cache=False)
        self.run_book(cache=False)
        again = self.run_book()
        self.assertEqual(again["digest"], first["digest"])
        self.assertEqual(len(self.ledger.rows()), 1)


class TestR33_19(unittest.TestCase):
    """R33.19 ₹1.20 lakh keeps its two decimals and its stated scale before conversion."""

    def test_a_original(self):
        civil, electrical = S.scaled_amounts(S.read(F.scaled_sheet()), "Estimate")
        self.assertEqual((civil["coefficient"], civil["places"], civil["currency"], civil["scale"], civil["rupees"]),
                         ("1.20", 2, "INR", "lakh", "120000.00"))
        self.assertEqual((electrical["rupees"], civil["status"]), ("345000.00", "read"))

    def test_b_changed(self):
        base = S.scaled_amounts(S.read(F.scaled_sheet()), "Estimate")
        civil, electrical = S.scaled_amounts(S.read(F.scaled_sheet("₹1.20")), "Estimate")
        self.assertEqual((civil["coefficient"], civil["places"], civil["scale"], civil["rupees"]), ("1.20", 2, None, "1.20"))
        self.assertEqual((civil["status"], civil["reason"]), ("review", "scale_absent_in_scaled_column"))
        self.assertEqual(electrical, base[1])

    def test_a_replay(self):
        first = S.scaled_amounts(S.read(F.scaled_sheet()), "Estimate")
        S.scaled_amounts(S.read(F.scaled_sheet("₹1.20")), "Estimate")
        self.assertEqual(digest(S.scaled_amounts(S.read(F.scaled_sheet()), "Estimate")), digest(first))


class TestR33_20(unittest.TestCase):
    """R33.20 Cell D8 on two worksheets yields two independently identifiable source locations."""

    def test_a_original(self):
        blob = F.twin_d8()
        rates, summary = S.cell_locators(S.read(blob))
        self.assertEqual([(l["sheet"], l["sheet_id"], l["cell"]) for l in (rates, summary)],
                         [("Rates", 1, "D8"), ("Summary", 2, "D8")])
        self.assertNotEqual(digest(rates), digest(summary))
        self.assertEqual([S.reopen(blob, l) for l in (rates, summary)], ["43.75", "43.75"])

    def test_b_changed(self):
        old_blob = F.twin_d8()
        old = S.cell_locators(S.read(old_blob))
        blob = F.twin_d8("50.00")
        rates, summary = S.cell_locators(S.read(blob))
        self.assertEqual([S.reopen(blob, l) for l in (rates, summary)], ["43.75", "50.00"])
        self.assertEqual((rates["part_sha256"], rates["value"]), (old[0]["part_sha256"], old[0]["value"]))
        self.assertNotEqual(summary["part_sha256"], old[1]["part_sha256"])
        with self.assertRaises(Rejected) as refused:
            S.reopen(blob, old[1])
        self.assertEqual(refused.exception.reason, "workbook_changed")

    def test_a_replay(self):
        first = S.cell_locators(S.read(F.twin_d8()))
        S.cell_locators(S.read(F.twin_d8("50.00")))
        self.assertEqual(digest(S.cell_locators(S.read(F.twin_d8()))), digest(first))


class TestGroupR33_4(unittest.TestCase):
    """R33-4 A formula without a verified result stays unresolved across a replay."""

    def scenario(self, ledger):
        blob = F.formula_sheet(cache_b4=False)
        book = S.read(blob)
        results = S.formula_results(book, checks(book, (("B5", "=B2*2", "10"),)), ledger)
        ranges = S.used_ranges(book)
        kinds = S.row_kinds(book, "Calc", item="A", label="A", amount="B")
        located = {l["cell"]: l for l in S.cell_locators(book)}
        scaled = S.scaled_amounts(S.read(F.scaled_sheet()), "Estimate")
        return {"results": results["cells"], "executed": results["executed"], "used": ranges[0]["used"],
                "items_total": kinds["items_total"], "b4": located["B4"]["value"], "rupees": scaled[0]["rupees"],
                "b5": S.reopen(blob, located["B5"])}

    def test_group_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "formulas.jsonl")
            first = self.scenario(ledger)
            self.assertEqual([(c["cell"], c["state"], c["reason"]) for c in first["results"]],
                             [("B4", "unresolved", "cache_absent"), ("B5", "resolved", None)])
            self.assertEqual((first["executed"], first["used"], first["b5"]), (False, "A1:B5", 10))
            self.assertIsNone(first["b4"])    # the formula cell is located but carries no value
            self.assertEqual(first["rupees"], "120000.00")
            unverified = S.formula_results(S.read(F.formula_sheet()), [])
            self.assertEqual([c["state"] for c in unverified["cells"]], ["unresolved", "unresolved"])
            rows = ledger.rows()
            self.assertEqual(len(rows), 1)
            again = self.scenario(ledger)
            diff = 0 if digest(again) == digest(first) else 1
            (Path(tmp) / "r33-4-review.json").write_text(f'{{"check": "R33-4", "diff": {diff}}}', encoding="utf-8")
            self.assertEqual((diff, ledger.rows()), (0, rows))


if __name__ == "__main__":
    unittest.main()
