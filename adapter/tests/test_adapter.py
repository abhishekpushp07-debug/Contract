from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
from itertools import count
import json
from unittest import TestCase
from unittest.mock import patch

from adapter import Cell, Page, Row, TableReader, amendments_for, decode_v1, replay
from adapter.fixtures import fixture
from adapter.oracle import expectation
from provenance import explain


def _with(panel, html):
    panel["capture"]["body_b64"] = b64encode(html.encode()).decode()
    return panel


def _table(labels, values):
    header = "".join(f"<th>{v}</th>" for v in labels)
    cells = "".join(f"<td>{v}</td>" for v in values)
    return f"<table><tr>{header}</tr><tr>{cells}</tr></table>"


class BindingTests(TestCase):
    def test_reader_receives_independently_bound_context(self):
        # Example of a non-HTML source with its own vocabulary and layout.
        contexts = []

        class PipeReader:
            name, release, mime = "pipe", 3, "text/plain"
            operations, pagination = ("detail",), False

            def parse(self, body, *, context, checkpoint):
                checkpoint()
                contexts.append(context)
                code, work = body.decode().split("|")
                row = Row(1, (Cell("Code", code, "raw_id"), Cell("Work", work, "title")))
                return Page((row,), "pipe")

        for panel in fixture(2):
            panel["capture"]["mime"] = "text/plain"
            panel["request"].update(operation="detail", official_id="037")
            result = replay(_with(panel, "037|Weir repairs"), reader=PipeReader())
            self.assertEqual(result["source"]["parser_version"], "pipe-3")
            self.assertEqual(result["observations"][0]["title"], "Weir repairs")
            self.assertEqual(contexts[-1].source_key, panel["capture"]["source_key"])
            self.assertEqual(contexts[-1].selector, panel["request"]["selector"])
        self.assertEqual([c.tenant for c in contexts], ["east", "west"])

    def test_shared_homepage_does_not_identify_tenant(self):
        east, west = fixture(2)
        for key, wrong in (("capture", west["capture"]), ("request", west["request"]),
                           ("request", dict(east["request"], selector="zone-west"))):
            with self.subTest(key=key), self.assertRaises(ValueError):
                replay({**east, key: wrong})
        for field, value in (("url", "https://works.example/new"), ("source_key", "spoofed"),
                             ("sha256", "0" * 64), ("observed_at", "2026-02-02"),
                             ("processed_at", "2020-05-03T11:59:16Z"), ("body_b64", "ZX!")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                replay(dict(east, capture={**east["capture"], field: value}))
        east["identity"]["links"][0]["evidence"]["kind"] = "third_party"
        with self.assertRaises(ValueError):
            replay(east)

    def test_unsupported_request_never_reads_bytes(self):
        panel = fixture(25)
        panel["capture"] = None
        with patch("adapter.contract._body", side_effect=AssertionError):
            self.assertEqual(replay(panel)["status"], "unsupported_operation")
            panel["request"]["operation"] = "detail"
            self.assertEqual(replay(panel)["status"], "missing_official_id")

    def test_byte_and_clock_limits_are_inclusive_at_their_boundaries(self):
        panel = fixture(1)
        size = len(b64decode(panel["capture"]["body_b64"]))
        self.assertEqual(replay(dict(panel, max_bytes=size))["status"], "parsed")
        with patch.object(TableReader, "parse", side_effect=AssertionError):
            self.assertEqual(replay(dict(panel, max_bytes=size-1))["status"], "input_limit")
        for options in (dict(max_bytes=True), dict(max_bytes=524289), dict(budget_ms=False),
                        dict(budget_ms=0), dict(budget_ms=5001)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                replay(dict(panel, **options))
        timed = replay(fixture(22), clock_ns=count(0, 1_000_000).__next__)
        self.assertEqual((timed["status"], timed["observations"]), ("timeout", []))
        self.assertEqual(len(replay(fixture(22), clock_ns=lambda: 0)["observations"]), 32)

    def test_projection_timeout_does_not_export_a_partial_result(self):
        class TimedReader(TableReader):
            def parse(self, body, **options):
                page = super().parse(body, **options)
                self.projecting = True
                return page

        reader = TimedReader()
        reader.projecting = False
        clock = count(0, 1_000_000)
        result = replay(dict(fixture(5), budget_ms=4), reader=reader,
                        clock_ns=lambda: next(clock) if reader.projecting else 0)
        self.assertEqual((result["status"], result["observations"]), ("timeout", []))

    def test_detail_matches_native_identifier_and_exact_lot(self):
        panel = fixture(7)
        result = replay(panel)
        key = panel["capture"]["source_key"]
        self.assertEqual(len(amendments_for(result, key, "008", "4")), 1)
        for args in ((key, "8", "4"), (key, "008", "04"), ("other", "008", "4")):
            self.assertFalse(amendments_for(result, *args))
        panel["request"]["official_id"] = "8"
        self.assertEqual(replay(panel)["status"], "unparseable")


class ReadingTests(TestCase):
    def test_missing_ambiguous_and_malformed_are_never_empty(self):
        table = _table(["Tender ID", "Title"], ["006", "Canal"])
        bad = [table[:-8], table + table, table + "<p>No results</p>",
               table.replace("<td>006</td>", ""), "<p>Maintenance</p>", "<table></table>",
               _table(["Reference", "Title", "Tender ID"], ["006", "Canal", "007"]),
               table.replace("<td>", "<td colspan='2'>"),
               table + '<a rel="next" href="2">2</a><a rel="next" href="3">3</a>',
               '<base href="https://other.example/">' + table,
               '<template><p>No results</p></template>']
        for page in bad:
            with self.subTest(page=page):
                report = replay(_with(fixture(1), page))
                self.assertEqual(report["status"], "unparseable")
                self.assertEqual((report["observations"], report["withdrawals"]), ([], []))
        self.assertEqual(replay(fixture(19))["status"], "empty")

    def test_login_and_wrong_mime_do_not_emit_rows(self):
        for prefix in ('<form id="login">', '<input TYPE="password">', '<title>Portal login</title>'):
            page = prefix + _table(["Tender ID", "Title"], ["010", "Road"])
            report = replay(_with(fixture(1), page))
            self.assertEqual(report["status"], "unexpected_content")
            self.assertFalse(report["observations"])
        panel = fixture(1)
        panel["capture"]["mime"] = "application/pdf"
        self.assertEqual(replay(panel)["status"], "unexpected_content")

    def test_subject_and_optional_login_prompt_do_not_hide_register(self):
        table = _table(["Reference", "Title"], ["0031", "Bridge maintenance"])
        for prefix in ("<title>Road maintenance tenders</title>", "<h1>Road maintenance</h1>",
                       "<p>Click to log in to receive announcements</p>",
                       "<div hidden><p>No results</p><input type='password'></div>"):
            with self.subTest(prefix=prefix):
                result = replay(_with(fixture(1), prefix + table))
                self.assertEqual(result["status"], "parsed")
                self.assertEqual(result["observations"][0]["raw_id"], "0031")

    def test_login_and_maintenance_messages_override_stale_table(self):
        table = _table(["Tender ID", "Title"], ["005", "Roads"])
        for prefix, status in (("<title>Maintenance</title>", "unparseable"),
                               ("<h1>Site under maintenance</h1>", "unparseable"),
                               ("<p>Scheduled maintenance in progress.</p>", "unparseable"),
                               ("<p>Please log in to continue.</p>", "unexpected_content"),
                               ("<h1>Sign in</h1>", "unexpected_content")):
            with self.subTest(prefix=prefix):
                report = replay(_with(fixture(1), prefix + table))
                self.assertEqual(report["status"], status)
                self.assertFalse(report["observations"])

    def test_hidden_and_inert_markers_never_confirm_zero(self):
        for marker in ("<p hidden>No results</p>", "<div hidden><p>No results</p></div>",
                       "<p aria-hidden='true'>No tenders found</p>",
                       "<div style='color:gray; DISPLAY : none !important;'><p>No results</p></div>",
                       "<p style='visibility:hidden'>No results</p>",
                       "<div class='d-none'><section><p>No results</p></section></div>",
                       "<noscript><p>No results</p></noscript>"):
            with self.subTest(marker=marker):
                result = replay(_with(fixture(1), marker + "<p>Loading register...</p>"))
                self.assertEqual(result["status"], "unparseable")
                self.assertFalse(result["withdrawals"])
        visible = "<div hidden><p>Loading</p></div><p>No <strong>results</strong></p>"
        self.assertEqual(replay(_with(fixture(1), visible))["status"], "empty")

    def test_repeated_unfamiliar_columns_retain_coordinates_and_literals(self):
        page = _table(["Reference", "Subject", "Area", "Area", " Duty "],
                      ["٠٠٤", "  Earth &amp; <b>stone</b> ", "01", "02", ""])
        report = replay(_with(fixture(1), page))
        row = report["observations"][0]
        self.assertEqual((row["raw_id"], row["title"]), ("٠٠٤", "Earth & stone"))
        self.assertEqual([f["raw"] for f in row["fields"]],
                         ["٠٠٤", "  Earth & stone ", "01", "02", ""])
        self.assertEqual([w["cell"]["column"] for w in report["warnings"]], [3, 4, 5])
        self.assertEqual(row["fields"][-1]["label"], " Duty ")

    def test_money_zero_is_known_but_malformed_amount_is_unresolved(self):
        page = _table(["Reference", "Subject", "EMD", "Amount"], ["1", "Path", "INR 0", "1.234"])
        report = replay(_with(fixture(1), page))
        row = report["observations"][0]
        self.assertEqual(row["emd"], dict(currency="INR", paise=0))
        self.assertIsNone(row["amount"])
        self.assertEqual(report["warnings"][0]["cell"]["column"], 4)

    def test_link_context_and_redaction(self):
        links = ('<a href="../annex/1.pdf">SBD</a>'
                 '<a href="https://outside.example/spec.pdf">Spec</a>'
                 '<a href="./plans?private=hidden">Plans</a>')
        page = _table(["Reference", "Subject", "File"], ["001", "X", links])
        report = replay(_with(fixture(1), page + '<a rel="next" href="//outside.example/2">Next</a>'))
        first, second, third = report["observations"][0]["documents"]
        self.assertTrue(first["anchor"]["url"].endswith("/board/2026/annex/1.pdf"))
        self.assertIsNone(second["anchor"]["url"])
        self.assertIsNone(third["anchor"]["url"])
        self.assertNotIn("hidden", json.dumps(report))
        self.assertIsNone(report["next_page"])

    def test_same_capture_is_replayable_and_joins_field_provenance(self):
        panel = fixture(23)
        frozen = deepcopy(panel)
        result = replay(panel)
        self.assertEqual(result, replay(json.loads(json.dumps(panel))))
        self.assertEqual(panel, frozen)
        source = result["source"]
        item = result["observations"][0]
        names = ("source_key", "url", "observed_at", "fetched_at", "processed_at",
                 "parser_version", "normalization_version", "sha256")
        entry = {name: source[name] for name in names}
        entry.update(sequence=1, body_b64=panel["capture"]["body_b64"], fields=[
            dict(name=f["name"], raw=f["raw"], kind="text", cell=f["cell"])
            for f in item["fields"] if f["name"]])
        facts = explain(dict(record_id=item["reference"], observations=[entry]))
        title = facts["fields"]["title"]["observations"][0]
        self.assertEqual(title["raw"], "Pump & motor")
        self.assertEqual(title["evidence"]["sha256"], sha256(b64decode(entry["body_b64"])).hexdigest())
        self.assertNotIn("body_b64", json.dumps(result))

    def test_old_consumer_and_versioned_expectations_fail_closed(self):
        result = replay(fixture(26))
        item = result["observations"][0]
        self.assertEqual(decode_v1(dict(item, future=123)), decode_v1(item))
        with self.assertRaises(ValueError):
            decode_v1(dict(item, raw_id=None))
        digest = result["source"]["sha256"]
        self.assertIsNone(expectation(digest, "flat-register-1")["amount"])
        self.assertEqual(expectation(digest, "flat-register-2")["amount"], item["amount"])
        with self.assertRaises(ValueError):
            expectation(digest, "flat-register-3")
