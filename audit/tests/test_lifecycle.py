"""Evidence and identity boundaries in named invitation samples."""

from copy import deepcopy
import unittest

from audit import baseline
from audit.fixtures import fixture


def _window(number):
    return fixture(number)["lifecycles"][0]


def _result(window):
    return baseline(dict(lifecycles=[window]))["windows"][0]


class Lifecycle(unittest.TestCase):
    def test_missing_notice_and_unknown_status_are_different(self):
        window = _window(7)
        window["collector"]["invitations"][0]["status"] = "unknown"  # A3
        row = _result(window)
        self.assertEqual(row["missing"], ["A4"])
        self.assertEqual(row["reference_count"], 5)
        life = row["lifecycle"]
        self.assertEqual(life["reference"]["open"], ["A1", "A2", "A3", "A4"])
        self.assertEqual(life["reference"]["closed"], ["A5"])
        self.assertEqual(life["collector"]["unknown"], ["A3"])
        self.assertEqual(life["open"], dict(matched=["A1", "A2"], missing=["A4"],
                                            collector_only=[], unresolved=["A3"]))

    def test_unavailable_unconfirmed_and_empty_populations(self):
        window = _window(8)
        for side in ("reference", "collector"):
            life = _result(dict(window, **{side: None}))["lifecycle"]
            self.assertIsNone(life[side])
            self.assertIsNone(life["open"]["missing"])
            self.assertIsNone(life["events"]["missing"])
        window["reference"].update(invitations=[], events=[])
        self.assertIsNone(_result(window)["lifecycle"]["reference"])
        window["reference"]["zero_confirmed"] = True
        life = _result(window)["lifecycle"]
        self.assertEqual(life["reference"]["open"], [])
        self.assertEqual(life["open"]["collector_only"], ["B2"])
        self.assertEqual(life["events"]["missing"], [])

    def test_event_omission_is_independent_of_invitation_match(self):
        window = _window(8)
        event, = window["reference"]["events"]
        row = _result(window)
        self.assertEqual(row["matched"], ["B2"])
        self.assertEqual(row["lifecycle"]["reference"]["cancellations"], [event])
        self.assertEqual(row["lifecycle"]["events"]["missing"], [event])
        window["collector"]["events"] = None
        life = _result(window)["lifecycle"]
        self.assertIsNone(life["collector"]["cancellations"])
        self.assertIsNone(life["events"]["missing"])
        self.assertEqual(life["reference"]["cancellations"][0]["raw"], "Order  8 · Tender cancelled")

    def test_multiple_revisions_lots_repeats_and_input_order(self):
        window = _window(9)
        observations = window["reference"]["events"]
        observations.insert(0, dict(observations[0], id="BOQ-3", raw=" Revised  BOQ · ३ "))
        window["collector"]["events"] = [dict(observations[1], published_at="2026-10-09T10:00:00+05:30")]
        original = deepcopy(window)
        row = _result(window)
        self.assertEqual(window, original)
        self.assertEqual(row["invitations"], [dict(id="NIT-6", lots=["01", "02"])])
        life = row["lifecycle"]
        self.assertEqual(life["reference"]["observations"], observations)
        self.assertEqual(life["reference"]["updates"], [observations[1], observations[0]])
        self.assertEqual(life["events"]["matched"], [observations[1]])
        self.assertEqual(life["events"]["missing"], [observations[0]])

    def test_same_id_alone_cannot_match_across_populations(self):
        for change in (dict(id="BOQ-3"), dict(invitation="other"), dict(kind="cancellation"),
                       dict(raw="Different evidence"), dict(published_at="2026-10-09T04:31:00Z")):
            with self.subTest(change=change):
                window = _window(9)
                original = window["reference"]["events"][0]
                other = dict(original, **change)
                window["collector"]["invitations"] = [dict(id=other["invitation"], status="closed")]
                window["collector"]["events"] = [other]
                life = _result(window)["lifecycle"]
                self.assertEqual(life["events"], dict(matched=[], missing=[original], collector_only=[other]))

    def test_separate_sources_and_windows_cannot_cover_a_missing_event(self):
        window = _window(9)
        other = dict(deepcopy(window), source="another")
        other["collector"]["events"] = [other["reference"]["events"][0]]
        first, second = baseline(dict(lifecycles=[window, other]))["windows"]
        self.assertEqual(len(first["lifecycle"]["events"]["missing"]), 1)
        self.assertEqual(len(second["lifecycle"]["events"]["matched"]), 1)
        other["source"] = window["source"]
        other["end"] = "2026-10-30"
        with self.assertRaises(ValueError):
            baseline(dict(lifecycles=[window, other]))

    def test_award_requires_closed_status_and_strictly_later_instant_on_either_side(self):
        window = _window(10)
        event, = window["reference"]["events"]
        life = _result(window)["lifecycle"]
        self.assertEqual(life["reference"]["outcomes"], [event])
        self.assertEqual(life["events"]["matched"], [event])
        for side in ("reference", "collector"):
            for change in (dict(status="closed"), dict(status="open"), dict(status="unknown"),
                           dict(status="closed", closed_at="2026-09-30T18:30:00Z"),
                           dict(status="closed", closed_at="2026-09-30T18:30:00.000001Z")):
                bad = deepcopy(window)
                bad[side]["invitations"] = [dict(id="D4", **change)]
                with self.subTest(side=side, change=change), self.assertRaises(ValueError):
                    _result(bad)

    def test_conflicting_duplicated_and_ambiguous_evidence_fails_closed(self):
        window = _window(8)
        reference = window["reference"]
        event, = reference["events"]
        invalid = [
            dict(reference, origin="collector"), dict(reference, citation=window["collector"]["citation"]),
            dict(reference, invitations=[dict(id="B2", status="open")]),
            dict(reference, invitations=[dict(id="B2")]),
            dict(reference, invitations=[*reference["invitations"], dict(id="B2", status="unknown")]),
            dict(reference, events=[event, dict(event, raw="Another order")]),
            dict(reference, events=[event, dict(event, kind="boq_revision")]),
            dict(reference, events=[event, dict(event, published_at="2026-10-09T01:00:00Z")]),
            *(dict(reference, events=[dict(event, **change)]) for change in (
                dict(raw=" "), dict(raw="bad\u0000value"), dict(id=""), dict(invitation="other"),
                dict(kind="other"), dict(published_at="2026-10-08T12:00:00-00:00"),
                dict(published_at="2026-09-30T18:29:59Z"), dict(published_at="2026-10-31T18:30:00Z"))),
        ]
        for case in invalid:
            with self.subTest(case=case), self.assertRaises(ValueError):
                _result(dict(window, reference=case))
        with self.assertRaises(ValueError):
            baseline(dict(lifecycles=[window], windows=[]))
