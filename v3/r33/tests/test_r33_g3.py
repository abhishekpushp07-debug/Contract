"""R33 group 3 (table recovery): A, B and A-prime runs on synthetic PDF schedules."""
from decimal import Decimal
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from v3.r33 import fixtures as F
from v3.r33 import recovery as T
from v3.r33.core import Ledger, digest


def texts(table, *cols):
    return [tuple(r["cells"][c]["text"] if r["cells"][c] else None for c in cols) for r in table["rows"]]


def joined(**options):
    _, pages, boxes = F.split_table(**options)
    return pages, [T.columns(p, b) for p, b in zip(pages, boxes)]


class TestR33_11(unittest.TestCase):
    """R33.11 Adjacent quantities and rates stay in separate columns when the gutter narrows."""

    def run_table(self, width=80):
        _, pages, boxes = F.narrow_table(width)
        return T.columns(pages[0], boxes[0])

    def test_a_original(self):
        got = self.run_table()
        self.assertEqual(len(got["bounds"]), 5)
        self.assertEqual(texts(got, 3, 4)[1:], [("1,250.000", "450.00"), ("8,000.000", "62.50"), ("450.000", "5,200.00")])
        self.assertEqual(got["issues"], [])

    def test_b_changed(self):
        base = self.run_table()
        got = self.run_table(57)
        self.assertEqual(len(got["bounds"]), 5)
        self.assertEqual(got["bounds"][4][0] - got["bounds"][3][1], 3.0)   # a three-point gutter
        self.assertEqual(texts(got, 3, 4), texts(base, 3, 4))
        self.assertEqual(got["issues"], [])
        self.assertEqual((got["bounds"][:3], texts(got, 0, 1, 2)), (base["bounds"][:3], texts(base, 0, 1, 2)))
        with mock.patch.object(T, "GUTTER", 6.0):  # contrast: a 6 pt minimum gutter merges qty and rate
            merged = self.run_table(57)
        self.assertEqual((len(merged["bounds"]), merged["bounds"][3]), (4, [243.0, 348.0]))
        self.assertEqual([i["issue"] for i in merged["issues"]], ["column_collision"] * 4)

    def test_a_replay(self):
        first = self.run_table()
        self.run_table(57)
        self.assertEqual(digest(self.run_table()), digest(first))


class TestR33_12(unittest.TestCase):
    """R33.12 A merged tax heading applies only to the leaf columns inside its span."""

    def run_table(self, span=3):
        _, pages, boxes = F.tax_table(span)
        return T.header_spans(pages[0], boxes[0])

    def test_a_original(self):
        got = self.run_table()
        self.assertEqual([(c["label"], c["parent"]) for c in got],
                         [("Item", None), ("Qty", None), ("CGST", "Tax"), ("SGST", "Tax"), ("Cess", "Tax"), ("Total", None)])
        self.assertEqual(got[2]["span"], [180, 648, 390, 680])

    def test_b_changed(self):
        base = self.run_table()
        got = self.run_table(2)
        self.assertEqual([(c["label"], c["parent"]) for c in got[2:5]], [("CGST", "Tax"), ("SGST", "Tax"), ("Cess", None)])
        self.assertEqual(got[2]["span"], [180, 648, 320, 680])
        self.assertEqual([got[i] for i in (0, 1, 5)], [base[i] for i in (0, 1, 5)])

    def test_a_replay(self):
        first = self.run_table()
        self.run_table(2)
        self.assertEqual(digest(self.run_table()), digest(first))


class TestR33_13(unittest.TestCase):
    """R33.13 A row split across pages counts once and the repeated heading is dropped."""

    def test_a_original(self):
        _, tables = joined()
        got = T.join_pages(tables)
        self.assertEqual((got["priced"], got["count"], got["headers_dropped"], got["review"]), (["1", "2", "3", "4"], 4, 1, []))
        three = got["items"][2]
        self.assertEqual(three["values"]["description"], "Excavation in hard rock including disposal")
        self.assertEqual([(f["item"]["page"], f["item"]["row"]) for f in three["fragments"]], [(1, 4), (2, 2)])

    def test_b_changed(self):
        _, base = joined()
        base = T.join_pages(base)
        _, tables = joined(continuation_item="7")
        got = T.join_pages(tables)
        self.assertEqual([r["reason"] for r in got["review"]], ["item_identity_mismatch"])
        self.assertEqual((got["items"][2]["item"], got["items"][2]["open"]), ("3", True))
        self.assertEqual(got["priced"], ["1", "2", "7", "4"])
        self.assertEqual([digest(got["items"][i]) for i in (0, 1)], [digest(base["items"][i]) for i in (0, 1)])
        self.assertEqual(got["items"][4]["values"], base["items"][3]["values"])

    def test_a_replay(self):
        first = T.join_pages(joined()[1])
        T.join_pages(joined(continuation_item="7")[1])
        again = T.join_pages(joined()[1])
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again["count"], 4)


class TestR33_14(unittest.TestCase):
    """R33.14 A cubic metre quantity keeps its own unit when its neighbour switches to kilograms."""

    def run_tables(self, unit="m3"):
        _, pages, boxes = F.unit_tables(unit)
        return [T.bind_units(T.columns(p, b)) for p, b in zip(pages, boxes)]

    def test_a_original(self):
        table, headed = self.run_tables()
        self.assertEqual([(u["item"], u["unit"], u["unit_source"]["row"]) for u in table],
                         [("1", "m³", 2), ("2", "m³", 3), ("3", "kg", 4)])
        self.assertEqual((headed[0]["unit"], headed[0]["unit_source"]["text"]), ("m³", "Qty (cum)"))

    def test_b_changed(self):
        base_table, base_headed = self.run_tables()
        table, headed = self.run_tables("kg")
        self.assertEqual([(u["item"], u["quantity"], u["unit"]) for u in table],
                         [("1", "120", "m³"), ("2", "60", "kg"), ("3", "15", "kg")])
        self.assertEqual(table[0]["unit_source"], base_table[0]["unit_source"])
        self.assertEqual(table[0]["unit_source"]["box"], [323.0, 627.0, 335.0, 637.0])
        self.assertEqual(digest(headed), digest(base_headed))

    def test_a_replay(self):
        first = self.run_tables()
        self.run_tables("kg")
        self.assertEqual(digest(self.run_tables()), digest(first))


class TestR33_15(unittest.TestCase):
    """R33.15 Each recovered rate points to its own row on the original page, even after sorting."""

    def test_a_original(self):
        pages, tables = joined()
        values = T.rates(tables)
        ranked = sorted(values, key=lambda v: Decimal(v["text"]), reverse=True)
        got = T.verify_rates(ranked, pages)
        self.assertEqual(got["held"], [])
        self.assertEqual([(v["item"], v["page"], v["row"]) for v in got["values"]],
                         [("4", 2, 3), ("1", 1, 2), ("3", 2, 2), ("2", 1, 3)])

    def test_b_changed(self):
        pages, tables = joined()
        base = T.verify_rates(T.rates(tables), pages)["values"]
        values = T.rates(tables)
        values[1] = {k: v for k, v in values[1].items() if k != "row"}
        got = T.verify_rates(values, pages)
        self.assertEqual([(h["item"], h["status"], h["reason"]) for h in got["held"]], [("2", "held", "missing_row_ordinal")])
        self.assertEqual([got["values"][i] for i in (0, 2, 3)], [base[i] for i in (0, 2, 3)])

    def test_a_replay(self):
        pages, tables = joined()
        first = T.verify_rates(T.rates(tables), pages)
        broken = T.rates(tables)
        broken[1].pop("row")
        T.verify_rates(broken, pages)
        again = T.verify_rates(T.rates(joined()[1]), joined()[0])
        self.assertEqual(again["digest"], first["digest"])


class TestGroupR33_3(unittest.TestCase):
    """R33-3 Repeated table headings never become priced line items; replay is unchanged."""

    def scenario(self, ledger):
        pages, tables = joined(repeat_mid=True)
        result = T.join_pages(tables)
        checked = T.verify_rates(T.rates(tables), pages)
        units = T.bind_units(tables[1])
        for item in result["items"]:
            ledger.record("line_item", f"{item['fragments'][0]['item']['page']}:{item['item']}", item["values"])
        return result, checked, units

    def test_group_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "items.jsonl")
            result, checked, units = self.scenario(ledger)
            self.assertEqual((result["priced"], result["count"], result["headers_dropped"]), (["1", "2", "3", "4"], 4, 2))
            self.assertNotIn("Item", [i["item"] for i in result["items"]])
            self.assertNotIn("Rate", [i["values"].get("rate") for i in result["items"]])
            self.assertEqual((checked["held"], [u["unit"] for u in units]), ([], ["m³", "m³"]))
            rows = ledger.rows()
            self.assertEqual(len(rows), 4)
            again, _, _ = self.scenario(ledger)
            diff = 0 if digest(again) == digest(result) else 1
            (Path(tmp) / "r33-3-review.json").write_text(f'{{"check": "R33-3", "diff": {diff}}}', encoding="utf-8")
            self.assertEqual((diff, ledger.rows()), (0, rows))


if __name__ == "__main__":
    unittest.main()
