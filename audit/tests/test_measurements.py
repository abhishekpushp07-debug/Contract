"""Exercise the independent populations, including empty and unavailable evidence."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from audit import baseline
from audit.fixtures import fixture
from audit.proofs import corrupt, prove, verify


def measure(window):
    return baseline(dict(measurements=[window]))["windows"][0]


class Measurements(unittest.TestCase):
    def test_notices_ignore_duplicates_extra_ids_and_other_windows(self):
        panel = fixture(20)
        row, = panel["measurements"]
        row["reference"]["invitations"].append(dict(id="N03", lots=["03"]))
        other = deepcopy(row)
        other["source"] = "another"
        other["collector"]["invitations"] = ["N19", "N20"]
        panel["measurements"].append(other)
        first, second = baseline(panel)["windows"]
        self.assertEqual(first["missing"], ["N19", "N20"])
        self.assertEqual(first["collector_only"], ["N30"])
        self.assertEqual(first["metrics"]["notice_recall"]["rate"], 0.9)
        self.assertEqual(second["metrics"]["notice_recall"]["rate"], 0.1)
        other["source"] = row["source"]
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            baseline(panel)
        other["source"] = "another"
        other["collector"]["citation"] = row["reference"]["citation"].upper().replace(" ", "  ")
        with self.assertRaisesRegex(ValueError, "separate"):
            baseline(panel)

    def test_amendments_match_exact_text_time_kind_and_parent(self):
        row, = fixture(21)["measurements"]
        entries = row["collector"]["amendments"]
        entries[0]["published_at"] = "2026-11-24T07:30:00+05:30"
        entries[1]["raw"] += " corrected"
        row["collector"]["invitations"].append("T7")
        entries[2]["invitation"] = "T7"
        entries[3]["kind"] = "boq_revision"
        result = measure(row)
        self.assertEqual(result["metrics"]["amendment_recall"]["rate"], 3 / 8)
        self.assertEqual([a["id"] for a in result["amendments"]["matched"]], ["M2", "M5", "M6"])
        self.assertEqual(len(result["amendments"]["collector_only"]), 3)
        self.assertEqual(result["metrics"]["notice_recall"]["denominator"], 1)
        for change in (dict(raw="Other"), dict(invitation="T0"), dict(kind="award"),
                       dict(published_at="2026-11-24T18:30:00Z")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                measure(dict(row, collector=dict(row["collector"], amendments=[*entries, dict(entries[0], **change)])))

    def test_only_confirmed_public_files_count_lot_by_lot(self):
        row, = fixture(22)["measurements"]
        reference = row["reference"]["files"]
        reference.append(dict(reference[0]))
        found = row["collector"]["found_files"]
        found[0]["lot"] = "02"
        found.append(dict(found[1], id="I"))
        result = measure(row)
        self.assertEqual(result["metrics"]["attachment_completeness"]["rate"], 4 / 6)
        self.assertEqual([item["id"] for item in result["files"]["missing"]], ["D", "F"])
        self.assertEqual(result["files"]["collector_only"], [found[0]])
        for item in (dict(reference[0], accessible=False), dict(reference[0], lot="02"),
                     dict(reference[0], accessible=1), dict(reference[0], status="bidder_only"),
                     dict(found[1]), dict(reference[0], id="file://secret"), dict(reference[0], http_status=200)):
            with self.subTest(item=item), self.assertRaises(ValueError):
                measure(dict(row, reference=dict(row["reference"], files=[*reference, item])))
        for item in (reference[0], dict(found[0], status="bidder_only")):
            with self.subTest(item=item), self.assertRaises(ValueError):
                measure(dict(row, collector=dict(row["collector"], found_files=[item])))

    def test_small_samples_include_uncertainty_even_at_extremes(self):
        row, = fixture(23)["measurements"]
        for ids, rate, limits in (([], 0, (0.0, 0.561497)), (["K1", "K2"], 2 / 3, (0.20766, 0.938508)),
                                  (["K1", "K2", "K3"], 1, (0.438503, 1.0))):
            row["collector"]["invitations"] = ids
            result = measure(row)["metrics"]["notice_recall"]
            self.assertEqual(result["rate"], rate)
            self.assertEqual(result["uncertainty"], dict(method="Wilson", confidence=0.95, sample_size=3,
                                                         lower=limits[0], upper=limits[1]))

    def test_no_rate_for_unavailable_or_empty_comparison(self):
        row, = fixture(22)["measurements"]
        row["collector"]["found_files"] = None
        result = measure(row)
        self.assertEqual(len(result["files"]["reference"]), 9)
        self.assertIsNone(result["metrics"]["attachment_completeness"]["rate"])
        row["reference"].update(invitations=[], amendments=[], files=[], zero_confirmed=True)
        row["collector"].update(invitations=[], amendments=[], found_files=[])
        for metric in measure(row)["metrics"].values():
            self.assertEqual(metric, dict(status="empty", numerator=0, denominator=0, rate=None, uncertainty=None))
        row["reference"]["zero_confirmed"] = False
        for metric in measure(row)["metrics"].values():
            self.assertEqual(metric, dict(status="unmeasured", numerator=None, denominator=None,
                                          rate=None, uncertainty=None))

    def test_mutations_retain_input_and_controls_must_fail(self):
        for n in (20, 21, 22, 23):
            with self.subTest(number=n):
                report = prove(n)
                original = report["decision"]
                wrong = corrupt(n, original)
                metrics = wrong["windows"][0]["metrics"]
                if n == 22:
                    score = metrics["attachment_completeness"]
                    self.assertEqual((score["numerator"], score["denominator"], score["rate"]), (5, 5, 1.0))
                    self.assertEqual(score["uncertainty"]["sample_size"], 5)
                    self.assertEqual(wrong["windows"][0]["files"], original["windows"][0]["files"])
                elif n == 23:
                    self.assertNotIn("uncertainty", metrics["notice_recall"])
                else:
                    self.assertNotIn("notice_recall" if n == 20 else "amendment_recall", metrics)
                self.assertEqual(original, baseline(fixture(n)))
                self.assertEqual(report["fixture"], fixture(n))
                with self.assertRaises(AssertionError):
                    verify(n, wrong)
                with patch("audit.proofs.corrupt", return_value=original), self.assertRaisesRegex(
                        AssertionError, "Undetected"):
                    prove(n)
                altered = fixture(n)
                altered["measurements"][0]["reference"]["citation"] = "Altered register"
                with patch("audit.proofs.fixture", return_value=altered), self.assertRaises(AssertionError):
                    prove(n)


class Reconciliation(unittest.TestCase):
    def test_gaps_preserve_observations_and_never_imply_zero(self):
        gap, = fixture(24)["measurements"]
        observed, = fixture(23)["measurements"]
        unavailable = dict(observed, collector=None, gap_reason="Collector log lost")
        report = baseline(dict(measurements=[gap, unavailable], export=True))
        first, second = report["windows"]
        self.assertEqual(first["collector_ids"], ["V6"])
        self.assertEqual(second["reference_count"], 3)
        self.assertIsNone(first["reference_count"])
        for w in (first, second):
            self.assertTrue(w["gap_reason"])
            for metric in w["metrics"].values():
                self.assertEqual(metric, dict(status="unmeasured", numerator=None, denominator=None,
                                              rate=None, uncertainty=None))
            self.assertEqual(w["reconciliation"], dict(notices=None, amendments=None, files=None))
        no_reason = gap.copy()
        del no_reason["gap_reason"]
        for bad in (no_reason, dict(gap, gap_reason="  "), dict(gap, gap_reason="see https://private.invalid"),
                    dict(observed, gap_reason="No gap")):
            with self.subTest(row=bad), self.assertRaises(ValueError):
                measure(bad)
        for value in (1, "true", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                baseline(dict(measurements=[observed], export=value))

    def test_export_keeps_each_amendment_and_eligible_file(self):
        panel = dict(measurements=[fixture(n)["measurements"][0] for n in (21, 22)], export=True)
        one, two = baseline(panel)["windows"]
        expected = ["matched"] * 6 + ["missing"] * 2
        self.assertEqual([r["outcome"] for r in one["reconciliation"]["amendments"]], expected)
        rows = two["reconciliation"]["files"]
        self.assertEqual([r["id"] for r in rows], list("ABCDEF"))
        self.assertEqual([r["outcome"] for r in rows], ["matched"] * 5 + ["missing"])
        self.assertEqual(rows[-1]["lot"], "01")

    def test_gap_and_export_controls_change_only_the_target(self):
        for n in (24, 25):
            report = prove(n)
            correct = report["decision"]
            expected = deepcopy(correct)
            row, = expected["windows"]
            if n == 24:
                row["metrics"]["notice_recall"]["rate"] = 0.0
            else:
                self.assertEqual(row["reconciliation"]["notices"].pop(1), dict(id="V8", outcome="missing"))
            wrong = corrupt(n, correct)
            self.assertEqual(wrong, expected)
            self.assertEqual(correct, baseline(fixture(n)))
            with self.assertRaises(AssertionError):
                verify(n, wrong)
            with patch("audit.proofs.corrupt", return_value=correct), self.assertRaisesRegex(
                    AssertionError, "Undetected"):
                prove(n)


class PhaseExit(unittest.TestCase):
    def test_hide_an_invitation_and_a_boq_then_substitute_the_collector(self):
        panel = fixture(25)
        window, = panel["measurements"]
        collector = window["collector"]
        collector["invitations"].append("V8")
        collector["found_files"].append(dict(invitation="V7", id="Rates", kind="boq", status="public"))
        complete = baseline(panel)["windows"][0]
        self.assertEqual(complete["missing"], [])
        self.assertEqual(complete["files"]["missing"], [])

        collector["invitations"].remove("V8")
        collector["found_files"].pop()
        decision = baseline(panel)
        verify(25, decision)
        result, = decision["windows"]
        self.assertEqual(decision["coverage"], "unknown")
        self.assertEqual(result["missing"], ["V8"])
        self.assertEqual(result["files"]["missing"], [
            dict(invitation="V7", id="Rates", kind="boq", status="public", accessible=True)])
        self.assertEqual(result["invitations"], complete["invitations"])
        self.assertEqual(result["files"]["reference"], complete["files"]["reference"])

        # A straightforward swap is invalid. Rewriting it to look manual still fails the known omissions.
        window["reference"] = deepcopy(collector)
        with self.assertRaises(ValueError):
            baseline(panel)
        window["reference"] = dict(origin="manual", citation=collector["citation"],
                                   invitations=[dict(id=k) for k in collector["invitations"]],
                                   files=[dict(item, accessible=True) for item in collector["found_files"]],
                                   amendments=None)
        with self.assertRaisesRegex(ValueError, "separate"):
            baseline(panel)
        window["reference"]["citation"] = complete["reference_citation"]
        false_result = baseline(panel)
        self.assertEqual(false_result["windows"][0]["missing"], [])
        self.assertEqual(false_result["windows"][0]["files"]["missing"], [])
        with self.assertRaises(AssertionError):
            verify(25, false_result)
