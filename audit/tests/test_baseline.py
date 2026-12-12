"""Invitation identity, source scope and independent evidence."""

from copy import deepcopy
import unittest

from audit import baseline
from audit.fixtures import fixture


class Baseline(unittest.TestCase):
    def test_repeated_rows_and_lots_count_once(self):
        panel = fixture(1)
        register = panel["windows"][0]["reference"]["invitations"]
        register.append(dict(id="R7", lots=["east", "east", "south"]))
        original = deepcopy(panel)
        decision = baseline(panel)
        self.assertEqual(panel, original)
        self.assertEqual((decision["unit"], decision["coverage"]), ("invitation", "unknown"))
        row, = decision["windows"]
        self.assertEqual(row["reference_count"], 1)
        self.assertEqual(row["invitations"], [dict(id="R7", lots=["east", "north", "south", "west"])])
        self.assertEqual(row["collector_ids"], ["R7"])
        self.assertEqual(row["matched"], ["R7"])

    def test_same_id_cannot_cover_another_source_or_period(self):
        panel = fixture(2)
        state, district = panel["windows"]
        later = dict(deepcopy(state), start="2026-06-01", end="2026-06-30", label="June")
        later["collector"]["invitations"] = ["C"]
        later["reference"]["invitations"] = [dict(id="C")]
        panel["windows"].append(later)
        rows = baseline(panel)["windows"]
        self.assertEqual([(r["source"], r["stratum"], r["start"], r["end"]) for r in rows],
                         [(r["source"], r["stratum"], r["start"], r["end"]) for r in panel["windows"]])
        self.assertEqual(rows[0]["missing"], ["C"])
        self.assertEqual([r["matched"] for r in rows[1:]], [["C"], ["C"]])
        self.assertNotEqual(rows[0]["stratum"], rows[1]["stratum"])

    def test_collector_changes_leave_reference_and_label_intact(self):
        panel = fixture(3)
        row = panel["windows"][0]
        row["label"] = "  Busy  week · मार्ग  "
        original = baseline(panel)["windows"][0]
        self.assertEqual(original["label"], row["label"])
        self.assertEqual(original["missing"], ["W2"])
        self.assertEqual(original["collector_only"], ["W8"])
        row["collector"]["invitations"] = []
        omitted = baseline(panel)["windows"][0]
        self.assertEqual(omitted["invitations"], original["invitations"])
        self.assertEqual(omitted["missing"], ["W1", "W2", "W3", "W4", "W5", "W6"])
        row["collector"] = None
        unknown = baseline(panel)["windows"][0]
        self.assertIsNone(unknown["collector_ids"])
        self.assertIsNone(unknown["missing"])
        self.assertEqual(unknown["reference_count"], 6)

    def test_missing_unconfirmed_and_confirmed_zero_are_distinct(self):
        panel = fixture(4)
        quiet, absent = baseline(panel)["windows"]
        self.assertEqual((quiet["reference_status"], quiet["reference_count"]), ("confirmed_zero", 0))
        self.assertEqual(quiet["missing"], [])
        self.assertEqual((absent["reference_status"], absent["reference_count"]), ("missing", None))
        self.assertIsNone(absent["missing"])
        row = panel["windows"][0]
        row["collector"]["invitations"] = ["EX"]
        self.assertEqual(baseline(panel)["windows"][0]["collector_only"], ["EX"])
        del row["reference"]["zero_confirmed"]
        empty = baseline(panel)["windows"][0]
        self.assertEqual((empty["reference_status"], empty["reference_count"]), ("unconfirmed", None))
        self.assertEqual(empty["reference_citation"], quiet["reference_citation"])
        self.assertEqual(empty["collector_ids"], ["EX"])
        self.assertIsNone(empty["collector_only"])

    def test_ambiguous_or_invalid_input_fails(self):
        row = fixture(1)["windows"][0]
        reference = row["reference"]
        bad = [
            dict(row, start="2026-02-29"), dict(row, start="20260401"), dict(row, end="2026-03-31"),
            dict(row, label="  "), dict(row, source="a\tb"), dict(row, stratum="a\nb"),
            dict(row, reference=dict(reference, origin="collector")),
            dict(row, reference=dict(reference, citation=row["collector"]["citation"])),
            dict(row, reference=dict(reference, citation="a\u200bb")),
            dict(row, reference=dict(reference, zero_confirmed=True)),
            dict(row, reference=dict(reference, zero_confirmed=0)),
            dict(row, reference=dict(reference, invitations=[dict(id="A\x00B")])),
            dict(row, reference=dict(reference, invitations=[dict(id="A", lots=[False])])),
            dict(row, collector=dict(citation="a", invitations=["A\u200bB"])),
            dict(row, collector=dict(citation="", invitations=[])),
        ]
        for panel in [None, {}, dict(windows=[]), dict(windows=[row, dict(row, label="Again")]),
                      *(dict(windows=[item]) for item in bad)]:
            with self.subTest(panel=panel), self.assertRaises(ValueError):
                baseline(panel)
        panel = fixture(2)
        state, district = panel["windows"]
        state["reference"]["citation"] = district["collector"]["citation"]
        with self.assertRaises(ValueError):
            baseline(panel)
