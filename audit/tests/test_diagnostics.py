"""Require evidence on the exact source row or public file in the declared window."""

from copy import deepcopy
import unittest

from audit import baseline
from audit.fixtures import fixture


def _window(number):
    return fixture(number)["diagnostics"][0]


def _result(window):
    return baseline(dict(diagnostics=[window]))["windows"][0]


class Diagnostics(unittest.TestCase):
    def test_classify_each_missing_row_only_from_its_own_trace(self):
        row = _window(18)
        row["reference"]["invitations"].append(dict(id="NIT  007", row_id="p2r4"))
        traces = row["collector"]["row_traces"]
        traces.extend(dict(row_id=k, fetched=True, id_parse="failed") for k in ("p2r1", "P2R4"))
        original = deepcopy(row)
        result = _result(row)
        self.assertEqual(row, original)
        self.assertEqual(result["matched"], ["W8"])
        self.assertEqual(result["missing"], ["NIT  007", "W10", "W9"])
        self.assertEqual(result["misses"], [
            dict(id="W9", row_id="p2r2", classification="parsing"),
            dict(id="W10", row_id="p2r3", classification="discovery"),
            dict(id="NIT  007", row_id="p2r4", classification="unknown"),
        ])
        traces[1]["id_parse"] = "succeeded"
        self.assertEqual(result["row_traces"], original["collector"]["row_traces"])
        self.assertEqual(_result(row)["misses"][0]["classification"], "unknown")
        row["collector"]["invitations"].append("W9")
        self.assertEqual([m["id"] for m in _result(row)["misses"]], ["W10", "NIT  007"])

    def test_repeated_invitation_counts_once_but_keeps_both_rows(self):
        row = _window(18)
        row["reference"]["invitations"][2]["id"] = "W9"
        result = _result(row)
        self.assertEqual(result["missing"], ["W9"])
        self.assertEqual(result["reference_count"], 2)
        self.assertEqual(result["misses"], [
            dict(id="W9", row_id="p2r2", classification="parsing"),
            dict(id="W9", row_id="p2r3", classification="discovery"),
        ])

    def test_missing_trace_or_snapshot_never_implies_discovery(self):
        row = _window(18)
        for traces in (None, [], [dict(row_id="p2r2", fetched=True, id_parse=None)],
                       [dict(row_id="p2r2", fetched=None, id_parse=None)]):
            row["collector"]["row_traces"] = traces
            result = _result(row)
            self.assertEqual(result["row_traces"], traces)
            self.assertEqual([m["classification"] for m in result["misses"]], ["unknown", "unknown"])
        for side in ("reference", "collector"):
            result = _result(dict(row, **{side: None}))
            self.assertIsNone(result["missing"])
            self.assertIsNone(result["misses"])

    def test_same_row_key_is_local_to_a_source_and_window(self):
        first, other = _window(18), _window(18)
        other.update(source="other", collector=dict(other["collector"], row_traces=[]))
        later = dict(other, source=first["source"], start="2026-11-22", end="2026-11-22")
        one, two, three = baseline(dict(diagnostics=[first, other, later]))["windows"]
        self.assertEqual(one["misses"][0]["classification"], "parsing")
        for result in (two, three):
            self.assertEqual(result["misses"][0]["classification"], "unknown")
        later["start"] = first["end"]
        with self.assertRaises(ValueError):
            baseline(dict(diagnostics=[first, later]))

    def test_refuse_ambiguous_or_impossible_evidence(self):
        row = _window(18)
        register, export = row["reference"], row["collector"]
        item = register["invitations"][0]
        trace = export["row_traces"][1]
        for bad in ([trace, trace], [dict(trace, fetched=False)], [dict(trace, fetched=None)],
                    [dict(trace, fetched=1)], [dict(trace, id_parse=True)], [dict(trace, row_id=" ")],
                    [dict(trace, classification="parsing")], [dict(trace, id_parse="unknown")], {}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _result(dict(row, collector=dict(export, row_traces=bad)))
        for bad in (dict(register, origin="collector"), dict(register, citation=export["citation"].upper()),
                    dict(register, invitations=[item, dict(item, id="other")]),
                    dict(register, invitations=[dict(item, row_id="https://private.invalid")])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _result(dict(row, reference=bad))

    def test_distinguish_a_missing_boq_from_a_broken_link_on_another_lot(self):
        row = _window(19)
        broken, listed = row["reference"]["files"]
        row["collector"]["files"] = []
        files = _result(row)["files"]
        self.assertEqual(files["reference"], [broken, listed])
        self.assertEqual(files["missing"], [listed])
        self.assertEqual(files["availability"], [
            dict(broken, classification="referenced_inaccessible_file"),
            dict(listed, http_status=None, classification="unknown"),
        ])
        row["collector"]["files"] = [dict(listed, lot="01")]
        matched = _result(row)["files"]
        self.assertEqual(matched["availability"], files["availability"])
        self.assertEqual(matched["matched"], [broken])
        self.assertEqual(matched["missing"], [listed])
        row["collector"]["files"] = None
        unknown = _result(row)["files"]
        self.assertEqual(unknown["availability"], files["availability"])
        self.assertIsNone(unknown["missing"])
        row["reference"]["files"] = None
        self.assertIsNone(_result(row)["files"]["availability"])

    def test_only_a_public_reference_with_observed_404_gets_the_classification(self):
        row = _window(19)
        broken, listed = row["reference"]["files"]
        for code in (None, 200, 403, 500):
            row["reference"]["files"] = [dict(broken, http_status=code), dict(listed, status="bidder_only")]
            availability, = _result(row)["files"]["availability"]
            self.assertEqual(availability["classification"], "unknown")
            self.assertEqual(availability["http_status"], code)
        for bad in ([broken, dict(broken, http_status=200)], [dict(broken, status="bidder_only")],
                    [dict(broken, lot="03")], [dict(broken, invitation="other")],
                    *([dict(broken, http_status=v)] for v in (404.0, "404", True, 99, 600, {}))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _result(dict(row, reference=dict(row["reference"], files=bad)))
        with self.assertRaises(ValueError):
            _result(dict(row, collector=dict(row["collector"], files=[broken])))
