"""Independent entry, row identity and decisions made against the manual source."""

from copy import deepcopy
import unittest

from audit import baseline
from audit.fixtures import fixture


def _window(number):
    return fixture(number)["transcriptions"][0]


def _result(window):
    return baseline(dict(transcriptions=[window]))["windows"][0]


class Transcriptions(unittest.TestCase):
    def test_disagreement_never_uses_the_export_to_break_a_tie(self):
        row = _window(16)
        for ids in ([], ["NIT-0017"], ["NIT-0019"], ["NIT-0017", "NIT-0019", "other"]):
            row["collector"]["invitations"] = ids + ["NIT-0022"]
            window = _result(row)
            entry = window["transcriptions"][0]
            self.assertEqual(entry["status"], "needs_independent_adjudication")
            self.assertIsNone(entry["confirmed_id"])
            self.assertIsNone(entry["decision"])
            self.assertEqual(window["reference_status"], "pending_adjudication")
            self.assertIsNone(window["reference_count"])
            self.assertIsNone(window["collector_only"])
            self.assertEqual(window["matched"], ["NIT-0022"])
            self.assertEqual(window["missing"], ["NIT-0026"])
        row["collector"] = None
        unavailable = _result(row)
        self.assertEqual(unavailable["transcriptions"], window["transcriptions"])
        self.assertIsNone(unavailable["matched"])
        self.assertIsNone(unavailable["missing"])

    def test_pending_only_empty_and_unavailable_are_distinct(self):
        row = _window(16)
        register = row["reference"]
        del register["rows"][1:]
        pending = _result(row)
        self.assertEqual(pending["reference_status"], "pending_adjudication")
        for field in ("reference_count", "invitations", "matched", "missing", "collector_only"):
            self.assertIsNone(pending[field])
        register["zero_confirmed"] = True
        with self.assertRaises(ValueError):
            _result(row)
        register["rows"].clear()
        self.assertEqual(_result(row)["reference_count"], 0)
        register["zero_confirmed"] = False
        self.assertEqual(_result(row)["reference_status"], "unconfirmed")
        self.assertIsNone(_result(row)["reference_count"])
        row["reference"] = None
        missing = _result(row)
        self.assertEqual(missing["reference_status"], "missing")
        self.assertIsNone(missing["transcriptions"])
        self.assertIsNone(missing["collector_only"])

    def test_original_readings_and_decision_survive_reordering_and_later_edits(self):
        row = _window(17)
        entries = row["reference"]["rows"]
        entries[0]["readings"].reverse()
        entries.reverse()
        original = deepcopy(row)
        result = _result(row)
        self.assertEqual(row, original)
        outcome = result["transcriptions"][1]
        self.assertEqual(outcome, dict(entries[1], status="adjudicated", confirmed_id="NIT  0043"))
        self.assertEqual(result["missing"], ["NIT  0043"])
        self.assertEqual(result["collector_only"], ["NIT  0034"])
        entries[1]["decision"]["id"] = "NIT  0034"
        self.assertEqual(_result(row)["matched"], ["NIT  0034", "NIT-0046"])
        entries[1]["readings"][1]["id"] = "edited"
        self.assertEqual(outcome["readings"][1]["id"], "NIT  0034")
        self.assertEqual(outcome["decision"]["id"], "NIT  0043")

    def test_only_exact_agreement_counts_and_repeated_ids_keep_each_row(self):
        row = _window(16)
        entries = row["reference"]["rows"]
        entries[0]["readings"][0]["id"] = "नगर  a/007"
        for other in ("नगर a/007", "नगर  A/007", "नगर  a/7", "नगर  a/００７"):
            entries[0]["readings"][1]["id"] = other
            outcome = _result(row)["transcriptions"][0]
            self.assertIsNone(outcome["confirmed_id"])
            self.assertEqual(outcome["readings"][1]["id"], other)
        entries[0]["readings"][1]["id"] = "नगर  a/007"
        entries.append(dict(entries[0], page=4))
        row["collector"]["invitations"] = ["नगर  a/007"]
        window = _result(row)
        self.assertEqual(window["matched"], ["नगर  a/007"])
        self.assertEqual(window["reference_count"], 3)
        self.assertEqual([(e["page"], e["row"]) for e in window["transcriptions"]],
                         [(3, 1), (3, 2), (3, 3), (4, 1)])

    def test_malformed_pairs_and_unsubstantiated_decisions_fail(self):
        row = _window(17)
        register = row["reference"]
        entry, agreed = register["rows"]
        first, second = entry["readings"]
        decision = entry["decision"]
        for bad in (
            {}, dict(entry, status="agreed"), dict(agreed, decision=decision),
            *(dict(entry, **{key: value}) for key in ("page", "row") for value in (None, 0, -1, 1.5, True, "1")),
            *(dict(entry, readings=value) for value in (None, [], [first], [first, second, first], [first, {}])),
            *(dict(entry, readings=[first, dict(second, transcriber=tag)]) for tag in ("t1", "T1", "Ｔ１", "", None)),
            *(dict(entry, readings=[dict(first, id=key), second]) for key in (34, "", " 0034", "a\nb", "id?key")),
            *(dict(entry, decision=value) for value in (
                {}, "NIT  0043", dict(decision, id="NIT 0043"), dict(decision, reason=" "),
                dict(decision, reason="https://example.invalid"), dict(decision, adjudicator="T1"),
                dict(decision, adjudicator="t2"), dict(decision, adjudicator=""), dict(decision, note="extra"))),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _result(dict(row, reference=dict(register, rows=[bad])))
        for bad in (dict(register, origin="collector"), dict(register, rows=None), dict(register, invitations=[]),
                    dict(register, rows=[entry, entry]), dict(register, zero_confirmed=True)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _result(dict(row, reference=bad))

    def test_cross_window_checks_for_row_identity_role_reuse_and_citations(self):
        first, second = _window(16), _window(17)
        reference = first["reference"]
        duplicate = dict(reference, citation=second["reference"]["citation"].upper())
        for panel in (
            dict(transcriptions=[]), dict(transcriptions=[first], windows=[]),
            dict(transcriptions=[first, dict(second, start=first["end"])]),
            dict(transcriptions=[dict(first, reference=duplicate), second]),
            dict(transcriptions=[dict(first, collector=dict(first["collector"], citation=duplicate["citation"])), second]),
        ):
            with self.subTest(panel=panel), self.assertRaises(ValueError):
                baseline(panel)
        reference["rows"][0]["readings"][0]["transcriber"] = "A3"
        for windows in ([first, second], [second, first]):
            with self.assertRaises(ValueError):
                baseline(dict(transcriptions=windows))
