"""A page observation belongs to the independent register for one named window."""

from copy import deepcopy
import unittest

from audit import baseline
from audit.fixtures import fixture


def _row(number):
    return fixture(number)["snapshots"][0]


def _result(row):
    return baseline(dict(snapshots=[row]))["windows"][0]


class Snapshots(unittest.TestCase):
    def test_page_claims_are_independent_of_both_populations(self):
        row = _row(13)
        register = row["reference"]
        register.update(observed_at="2026-11-16T05:37:00Z", bulletin=dict(id="नगर  ०५", page=6))
        register["invitations"].append(dict(id="H1", lots=["01"]))
        original = deepcopy(row)
        window = _result(row)
        self.assertEqual(row, original)
        facts = window["reference_snapshot"]
        self.assertEqual(facts, dict(issuer_stated_total=dict(scope="active_notices", count=12),
                                     observed_at="2026-11-16T05:37:00Z", bulletin=dict(id="नगर  ०५", page=6)))
        self.assertEqual(window["reference_count"], 2)
        self.assertEqual(window["collector_ids"], ["H1"])
        self.assertEqual(window["matched"], ["H1"])
        self.assertEqual(window["missing"], ["H2"])
        row["collector"]["invitations"] = []
        self.assertEqual(_result(row)["missing"], ["H1", "H2"])
        row["collector"] = None
        missing = _result(row)
        self.assertEqual(missing["reference_snapshot"], facts)
        self.assertIsNone(missing["missing"])
        register["issuer_stated_total"]["count"] = 25
        register["bulletin"]["page"] = 2
        self.assertEqual(facts["issuer_stated_total"]["count"], 12)
        self.assertEqual(facts["bulletin"]["page"], 6)
        self.assertEqual(_result(row)["reference_snapshot"]["issuer_stated_total"]["count"], 25)

    def test_unknowns_and_zero_keep_distinct_meanings(self):
        row = _row(13)
        register = row["reference"]
        register["invitations"] = []
        for total in (None, dict(scope="active_notices", count=12), dict(scope="active_notices", count=0)):
            register["issuer_stated_total"] = total
            window = _result(row)
            self.assertEqual(window["reference_status"], "unconfirmed")
            self.assertIsNone(window["reference_count"])
            self.assertEqual(window["reference_snapshot"], dict(issuer_stated_total=total,
                                                                observed_at=None, bulletin=None))
            self.assertIsNone(window["collector_only"])
        register["zero_confirmed"] = True
        self.assertEqual(_result(row)["reference_count"], 0)
        row["reference"] = None
        window = _result(row)
        self.assertIsNone(window["reference_snapshot"])
        self.assertIsNone(window["reference_count"])
        self.assertEqual(window["collector_ids"], ["H1"])

    def test_capture_instants_use_the_ist_day_and_preserve_precision_and_offset(self):
        row = _row(14)
        for stamp in ("2026-11-16T18:30:00Z", "2026-11-17T11:07:00+05:30", "2026-11-17T18:29:59.999999Z"):
            row["reference"]["observed_at"] = stamp
            self.assertEqual(_result(row)["reference_snapshot"]["observed_at"], stamp)
        for stamp in ("2026-11-16T18:29:59.999999Z", "2026-11-17T18:30:00Z", "11:07 IST", "2026-11-17",
                      "2026-11-17T11:07:00", "2026-11-17T11:07:00-00:00", "2026-11-17T11:07:00.0000001Z",
                      "2026-11-17T11:07:00+05:60", "2026-11-31T11:07:00Z", False):
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                row["reference"]["observed_at"] = stamp
                _result(row)

    def test_reject_malformed_or_misplaced_claims(self):
        row = _row(15)
        register = row["reference"]
        bulletin = register["bulletin"]
        total = dict(scope="active_notices", count=12)
        for invalid in (
            *[dict(issuer_stated_total=value) for value in (
                12, {}, dict(count=12), dict(total, scope="awards"), dict(total, inferred=True),
                *(dict(total, count=value) for value in (-1, True, 1.0, "12", None)))],
            *[dict(bulletin=value) for value in (
                "page 4", {}, dict(page=4), dict(id="issue"), dict(bulletin, url="private"),
                *(dict(bulletin, page=page) for page in (-1, 0, False, 4.0, "4", None)),
                *(dict(bulletin, id=key) for key in (None, "", " issue", "a\tb", "a?token=x", "Bearer secret")))],
            dict(origin="collector"), dict(citation=""), dict(url="private"),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                _result(dict(row, reference=dict(register, **invalid)))
        for name in ("issuer_stated_total", "observed_at", "bulletin"):
            incomplete = dict(register)
            value = incomplete.pop(name)
            with self.assertRaises(ValueError):
                _result(dict(row, reference=incomplete))
            with self.assertRaises(ValueError):
                _result(dict(row, collector=dict(row["collector"], **{name: value})))

    def test_reject_overlaps_mixed_panels_and_reuse_of_source_evidence(self):
        first, later = _row(13), _row(15)
        for bad in (dict(snapshots=[]), dict(snapshots=[first], windows=[]),
                    dict(snapshots=[first, dict(later, start=first["end"])])):
            with self.assertRaises(ValueError):
                baseline(bad)
        for name in (later["reference"]["citation"], later["reference"]["bulletin"]["id"]):
            first["collector"]["citation"] = name
            with self.assertRaises(ValueError):
                baseline(dict(snapshots=[first, later]))
