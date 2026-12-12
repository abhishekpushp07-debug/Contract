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


class TimedBatches(unittest.TestCase):
    def test_ist_weekend_keeps_every_observation_but_counts_invitations_once(self):
        panel = fixture(5)
        batch = panel["batches"][0]
        register = batch["reference"]["invitations"]
        register[0]["lots"] = ["02"]
        register.extend([
            dict(id="F", published_at="2026-08-07T18:29:59.999999Z"),
            dict(id="S8", published_at="2026-08-10T03:29:59.987000+09:00", lots=["01"]),
        ])
        batch["collector"]["invitations"] = [dict(id="S8", published_at="2026-08-07T14:29:59-04:00")]
        original = deepcopy(panel)
        friday, weekend = baseline(panel)["windows"]
        self.assertEqual(panel, original)
        self.assertEqual(friday["missing"], ["F"])
        self.assertEqual(friday["collector_only"], ["S8"])
        self.assertEqual(weekend["missing"], ["S8"])
        self.assertEqual(weekend["invitations"], [dict(id="S8", lots=["01", "02"])])
        self.assertEqual(weekend["reference_count"], 1)
        self.assertEqual([item["published_at"] for item in weekend["reference_publications"]],
                         ["2026-08-07T18:30:00Z", "2026-08-10T03:29:59.987000+09:00"])

    def test_same_id_in_another_source_or_month_cannot_cover_an_omission(self):
        panel = fixture(6)
        batch = panel["batches"][0]
        other = dict(deepcopy(batch), source="hill")
        panel["batches"].append(other)
        batch["windows"].reverse()
        batch["collector"]["invitations"][1]["id"] = "M1"
        september, august, hill_august, hill_september = baseline(panel)["windows"]
        self.assertEqual(september["missing"], ["M2"])
        self.assertEqual(september["collector_only"], ["M1"])
        self.assertEqual(august["matched"], ["M1"])
        self.assertEqual(hill_august["matched"], ["M1"])
        self.assertEqual(hill_september["matched"], ["M2"])
        other["collector"]["citation"] = batch["reference"]["citation"]
        with self.assertRaises(ValueError):
            baseline(panel)

    def test_absent_snapshots_and_explicit_zero(self):
        panel = fixture(5)
        batch = panel["batches"][0]
        batch["collector"] = None
        friday, weekend = baseline(panel)["windows"]
        self.assertEqual(friday["reference_status"], "unconfirmed")
        self.assertEqual(weekend["reference_count"], 1)
        self.assertIsNone(weekend["collector_publications"])
        self.assertIsNone(weekend["missing"])
        batch["reference"].update(zero_confirmed=True, invitations=[])
        self.assertEqual([w["reference_count"] for w in baseline(panel)["windows"]], [0, 0])
        batch["reference"] = None
        self.assertIsNone(baseline(panel)["windows"][0]["reference_publications"])

    def test_bad_times_and_uncovered_dates_on_either_side_fail_closed(self):
        for side in ("reference", "collector"):
            panel = fixture(6)
            item = panel["batches"][0][side]["invitations"][0]
            for stamp in (None, "2026-08-01", "2026-08-31T23:59:59", "2026-08-31T18:30:00-00:00",
                          "2026-08-31T18:30:00+03:60", "2026-08-31T18:30:00+24:00",
                          "2026-08-31T18:29:59.9999999Z", "2026-09-31T12:00:00Z",
                          "2026-07-31T18:29:59Z", "2026-09-30T18:30:00Z"):
                item["published_at"] = stamp
                with self.subTest(side=side, stamp=stamp), self.assertRaises(ValueError):
                    baseline(panel)

    def test_overlaps_gaps_and_ambiguous_inputs_rejected(self):
        batch = fixture(6)["batches"][0]
        august, september = batch["windows"]
        for bad in (
            dict(batches=[]), dict(batches=[batch], windows=[]), dict(batches=[dict(batch, windows=[])]),
            dict(batches=[batch, dict(batch, windows=[dict(august, start="2026-08-02"), september])]),
            dict(batches=[dict(batch, windows=[august, dict(september, start="2026-08-31")])]),
            dict(batches=[dict(batch, windows=[august, dict(september, start="2026-09-02")])]),
            dict(batches=[dict(batch, reference=dict(batch["reference"], origin="collector"))]),
            dict(batches=[dict(batch, collector=dict(batch["collector"], invitations=["M1"]))]),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                baseline(bad)
