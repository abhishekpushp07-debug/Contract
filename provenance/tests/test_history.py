from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
from itertools import permutations
import json
from unittest import TestCase

from provenance import explain, parse_time
from provenance.fixtures import fixture


class ClockTests(TestCase):
    def test_unresolved_never_becomes_an_instant(self):
        for raw, reason in (
            ("", "missing_time"), ("  ", "missing_time"), ("2026-04-02", "missing_time"),
            ("29 February 17:00 IST", "missing_year"), ("09:31", "missing_date"),
            ("2026-03-04 17:00", "missing_timezone"), ("03/04/26", "ambiguous_date"),
            ("05/06/2026 11:30", "ambiguous_date"), ("2026-02-29 12:34 IST", "invalid_date"),
            ("31 April", "invalid_date"), ("2026-03-04T24:00Z", "invalid_time"),
            ("2026-03-04 17:00-00:00", "invalid_offset"), ("2026-03-04 17:00+05:60", "invalid_offset"),
            ("2026-03-04 17:00 UTC+24:00", "invalid_offset"), ("1st April", "unsupported_format"),
            ("2026-03-04 13:45:59.999Z", "unsupported_format"),
        ):
            with self.subTest(raw=raw):
                reading = parse_time(raw)
                self.assertEqual(reading["raw"], raw)
                self.assertEqual(reading["reason"], reason)
                self.assertIsNone(reading["utc"])

    def test_explicit_zone_wins_and_date_rollover_preserves_raw(self):
        default = fixture(4)["defaults"]["water"]
        for raw, expected in (
            (" 1 April 2026 01:15:20 IST ", "2026-03-31T19:45:20Z"),
            ("2026-03-31T23:10:15-03:00", "2026-04-01T02:10:15Z"),
            ("2026-03-31T00:00Z", "2026-03-31T00:00:00Z"),
            ("2026-03-31T17:00+05:30", "2026-03-31T11:30:00Z"),
        ):
            with self.subTest(raw=raw):
                reading = parse_time(raw, default_zone=default)
                self.assertEqual(reading["raw"], raw)
                self.assertEqual(reading["utc"], expected)
                self.assertEqual(reading["zone_origin"], "explicit")
                self.assertIsNone(reading["zone_evidence"])
        self.assertIsNone(parse_time("2026-03-31", default_zone=default)["utc"])

    def test_daylight_gaps_folds_and_seasons(self):
        default = fixture(4)["defaults"]["water"]
        default["name"] = "America/New_York"
        for value, expected, reason in (
            ("2026-03-08 02:30", None, "nonexistent_time"),
            ("2026-11-01 01:30", None, "ambiguous_time"),
            ("2026-07-01 17:00", "2026-07-01T21:00:00Z", None),
            ("2026-01-01 17:00", "2026-01-01T22:00:00Z", None),
        ):
            with self.subTest(value=value):
                result = parse_time(value, default_zone=default)
                self.assertEqual((result["utc"], result["reason"]), (expected, reason))

    def test_default_zone_requires_official_evidence_for_the_same_source(self):
        panel = fixture(4)
        entry = panel["observations"][0]
        panel["observations"].append(dict(entry, source_key="other", sequence=2))
        first, second = explain(panel)["fields"]["deadline"]["observations"]
        self.assertEqual(first["source_time"]["zone_evidence"], panel["defaults"]["water"]["evidence"])
        self.assertIsNone(second["source_time"]["utc"])
        for zone in (None, {}, {"name": "UTC"}, {"name": "UTC", "evidence": {}},
                     dict(panel["defaults"]["water"], name="Invalid/Place")):
            with self.subTest(zone=zone), self.assertRaises(ValueError):
                explain(dict(panel, defaults={"water": zone}))
        panel["defaults"]["water"]["evidence"]["kind"] = "third_party"
        with self.assertRaises(ValueError):
            explain(panel)


class HistoryTests(TestCase):
    def test_permutations_republication_and_aliasing(self):
        panel = fixture(24)
        before = deepcopy(panel)
        expected = explain(panel)
        for order in permutations(panel["observations"]):
            self.assertEqual(explain(dict(panel, observations=list(order))), expected)
        self.assertEqual([e["sequences"] for e in expected["effective_order"]], [[1, 3], [2]])
        self.assertEqual(expected["fields"]["deadline"]["conflicts"], [])
        expected["effective_order"][0]["id"] = "edited"
        self.assertEqual(before, panel)
        panel["observations"][2]["event"]["valid_from"] = "2026-03-12T08:00:00Z"
        with self.assertRaises(ValueError):
            explain(panel)

    def test_comparable_precision_and_conflicting_dates(self):
        self.assertEqual(explain(fixture(26))["fields"]["deadline"]["conflicts"], [])
        panel = fixture(22)
        self.assertEqual(explain(panel)["fields"]["deadline"]["conflicts"][0]["sequences"], [1, 2])
        for entry, raw in zip(panel["observations"], ("2026-03-03 00:30 IST", "2026-03-02T19:00Z")):
            entry["fields"][0]["raw"] = raw
            entry["body_b64"] = b64encode(raw.encode()).decode()
        self.assertFalse(explain(panel)["fields"]["deadline"]["conflicts"])

    def test_inference_requires_known_cutoff_and_cannot_replace_declaration(self):
        panel = fixture(21)
        for clock, count in (("11:29:59", 0), ("11:30:00", 1)):
            panel["elapsed_status"]["as_of"] = f"2026-03-31T{clock}Z"
            report = explain(panel)
            self.assertEqual(report["fields"]["status"]["observations"][0]["raw"], "open")
            self.assertEqual(len(report["inferences"]), count)
        capture = panel["observations"][0]
        capture["event"] = dict(id="later", valid_from="2026-04-01T00:00:00Z")
        self.assertFalse(explain(panel)["inferences"])
        del capture["event"]
        capture["fields"][0]["raw"] = "2026-03-31"
        self.assertFalse(explain(panel)["inferences"])

    def test_negative_clock_skew_and_strict_pipeline_clocks(self):
        panel = fixture(12)
        capture = panel["observations"][0]
        capture["server_at"] = "2026-03-04T11:05:30Z"
        observation = explain(panel)["fields"]["deadline"]["observations"][0]
        self.assertEqual(observation["skew_seconds"], -90)
        for key, bad in (("processed_at", "2026-03-04T11:06:59Z"), ("observed_at", "2026-03-04"),
                         ("server_at", "2026-03-04T11:05:30"), ("fetched_at", "2026-02-29T11:00:00Z")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                explain(dict(panel, observations=[dict(capture, **{key: bad})]))

    def test_bytes_digest_and_no_unrelated_response_in_export(self):
        panel = fixture(3)
        capture = panel["observations"][0]
        body = b"unrelated material\n" + b64decode(capture["body_b64"])
        capture.update(body_b64=b64encode(body).decode(), sha256=sha256(body).hexdigest())
        output = explain(panel)
        self.assertEqual(output["fields"]["deadline"]["observations"][0]["evidence"]["sha256"],
                         capture["sha256"])
        self.assertNotIn("unrelated", json.dumps(output))
        self.assertNotIn(capture["body_b64"], json.dumps(output))
        capture["body_b64"] = b64encode(body+b".").decode()
        with self.assertRaises(ValueError):
            explain(panel)
        del capture["sha256"]
        capture["fields"][0]["raw"] = "missing"
        with self.assertRaises(ValueError):
            explain(panel)

    def test_invalid_entries_cannot_mask_or_duplicate_fields(self):
        panel = fixture(20)
        capture = panel["observations"][0]
        item = capture["fields"][0]
        for invalid in (dict(sequence=True), dict(sequence=0), dict(body_b64="!"), dict(body_b64=""),
                        dict(url="https://water.example/file?session=123"),
                        dict(url="https://user@water.example/file"), dict(parser_version=""),
                        dict(fields=[]), dict(fields=[item, item]), dict(fields=[dict(item, page=False)]),
                        dict(fields=[dict(item, cell=dict(item["cell"], column=0))]), dict(extra=True)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                explain(dict(panel, observations=[dict(capture, **invalid)]))
        with self.assertRaises(ValueError):
            explain(dict(panel, observations=[capture, capture]))
