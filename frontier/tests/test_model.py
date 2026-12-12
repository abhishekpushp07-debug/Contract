import json
import unittest

from frontier.model import parse_time, prepare, stamp, validate_result
from sources.onboarding import evaluate


JOB = dict(buyer="board", source_id="tenders", tenant="west", kind="detail",
           target="R1", entry="https://board.example/notices/R1", request="amendment",
           window="2026-01-01T00:00:00Z", expires="2026-01-04T00:00:00Z")


class Definitions(unittest.TestCase):
    def test_scope_matches_shadow_profile(self):
        candidate = dict(buyer="board", source_id="tenders", tenant="west",
                         selector="west", url="https://board.example")
        report = evaluate(dict(
            candidates=[dict(candidate, display_name="West")],
            links=[dict(candidate, evidence=dict(kind="official", source="Register",
                                                 observed_at=JOB["window"]))]))
        self.assertEqual(prepare(JOB)["source_key"], report["profiles"][0]["source_key"])
        self.assertFalse(report["fetch_allowed"])

    def test_distinct_scope_class_target_and_window(self):
        variants = [JOB, dict(JOB, tenant="east"), dict(JOB, buyer="agency"),
                    dict(JOB, source_id="register"), dict(JOB, kind="attachment"),
                    dict(JOB, target="R2"), dict(JOB, window="2026-01-02T00:00:00Z")]
        self.assertEqual(len(set(prepare(j)["key"] for j in variants)), len(variants))
        alias = dict(JOB, window="2026-01-01T05:30:00.0+05:30",
                     transient_url="https://temp.example/get?file=1")
        self.assertEqual(prepare(alias), prepare(JOB))
        self.assertNotIn("temp.example", json.dumps(prepare(alias)))

    def test_strict_interval_and_precision(self):
        self.assertEqual(stamp(parse_time("2025-12-31T19:00:00.000001-05:00")),
                         "2026-01-01T00:00:00.000001Z")
        for bad in (None, 1, "2026-01-01", "2026-01-01T00:00:00",
                    "2026-01-01T00:00:00+01:60", "2026-01-01T00:00:00-00:00",
                    "2026-01-01T00:00:00.1234567Z", "2026-02-29T09:00:00Z",
                    "2026-01-01T00:00:00+14:01", "0001-01-01T00:00:00+01:00"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                prepare(dict(JOB, window=bad))

    def test_bad_fields_or_unstable_reference(self):
        for override in (dict(entry="https://board.example?token=x"), dict(entry="http://a.example"),
                         dict(entry="https://a.example/%2e%2e"), dict(target=""), dict(tenant="a@b"),
                         dict(kind="binary"), dict(kind="other"), dict(request="drawing"),
                         dict(token="xyz"), dict(earliest="2025-12-30T00:00:00Z"),
                         dict(earliest=JOB["expires"]), dict(expires=JOB["window"])):
            with self.subTest(override=override), self.assertRaises(ValueError):
                prepare(dict(JOB, **override))
        for item in ({}, dict(kind="notice", entry=JOB["entry"], reference="A2"),
                     dict(kind="amendment", entry="https://elsewhere.example", reference="A2"),
                     dict(kind="amendment", entry=JOB["entry"], reference="https://x.example")):
            with self.assertRaises(ValueError):
                validate_result(prepare(JOB), item)
