from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import json
from unittest import TestCase
from unittest.mock import patch

from nic import inspect
from nic.fixtures import fixture
from nic.reader import ListingReader


_TABLE = ("<table><tr><th>Tender ID</th><th>Title</th></tr>"
          "<tr><td>000A</td><td>Footbridge</td></tr></table>")


def _set(item, html):
    item["capture"]["body_b64"] = b64encode(html.encode()).decode()


def _read(html, **extra):
    panel = fixture(5)
    item = panel["tenants"][0]["pages"][0]
    item.update(extra)
    _set(item, html)
    return inspect(panel)["profiles"][0]["pages"][0]


class BindingTests(TestCase):
    def test_no_cross_tenant_source_or_route_fallback(self):
        for field, bad in (("source_key", fixture(1)["tenants"][1]["pages"][0]["capture"]["source_key"]),
                           ("url", "https://linden.example/works/home"), ("sha256", "5"*64),
                           ("processed_at", "2024-01-01T00:00:00Z")):
            panel = fixture(1)
            panel["tenants"][0]["pages"][0]["capture"][field] = bad
            with self.subTest(field=field), self.assertRaises(ValueError):
                inspect(panel)
        for route in ("home", "active", "search"):
            panel = fixture(15)
            panel["tenants"][0]["routes"][route]["evidence"]["kind"] = "third_party"
            with self.subTest(route=route), self.assertRaises(ValueError):
                inspect(panel)
        panel = fixture(15)
        panel["tenants"][0]["routes"]["search"]["url"] = "https://cedar.example/works/search"
        with self.assertRaises(ValueError):
            inspect(panel)

    def test_shared_directory_needs_unique_selection_and_blocks_ambiguous_links(self):
        panel = fixture(1)
        first, second = panel["tenants"]
        second["routes"] = deepcopy(first["routes"])
        second["pages"][0]["capture"]["url"] = first["pages"][0]["capture"]["url"]
        _set(first["pages"][0], _TABLE.replace("Footbridge", '<a href="entry">Water</a>'))
        report = inspect(panel)["profiles"]
        row = report[0]["pages"][0]["observations"][0]
        self.assertIsNone(row["detail_url"])
        self.assertNotEqual(report[0]["source_key"], report[1]["source_key"])
        second["selector"] = first["selector"]
        with self.assertRaises(ValueError):
            inspect(panel)

    def test_adapter_bounds_reject_before_parse(self):
        for change, reason in (({"max_bytes": 10}, "input_limit"), ({}, "missing_provenance")):
            panel = dict(fixture(5), **change)
            if not change:
                del panel["tenants"][0]["pages"][0]["capture"]["observed_at"]
            with patch.object(ListingReader, "parse", side_effect=AssertionError):
                page = inspect(panel)["profiles"][0]["pages"][0]
            self.assertEqual((page["status"], page["observations"]), (reason, []))
        for option in (dict(max_bytes=524289), dict(budget_ms=0), dict(max_bytes=True)):
            with self.assertRaises(ValueError):
                inspect(dict(fixture(5), **option))

    def test_shared_deadline_discards_all_rows(self):
        with patch.object(ListingReader, "parse", side_effect=TimeoutError):
            page = _read(_TABLE)
        self.assertEqual((page["status"], page["observations"]), ("timeout", []))

    def test_conflicting_routes_and_excess_pages_are_invalid(self):
        for extra in (dict(page=2, page_cap=1), dict(page_cap=True), dict(route="award"),
                      dict(http_status=200.0), dict(page=0), dict(allow_follow=True)):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                _read(_TABLE, **extra)
        panel = fixture(5)
        tenant = panel["tenants"][0]
        tenant["pages"].append(deepcopy(tenant["pages"][0]))
        with self.assertRaises(ValueError):
            inspect(panel)


class Listings(TestCase):
    def test_twelve_saved_tenders_with_only_five_highlights(self):
        panel = fixture(24)
        frozen = json.dumps(panel, sort_keys=True)
        with patch("socket.socket", side_effect=AssertionError), patch("socket.getaddrinfo", side_effect=AssertionError):
            report = inspect(panel)
        profile = report["profiles"][0]
        latest, active = profile["pages"]
        self.assertEqual(profile["selected_route"], "active")
        self.assertTrue(profile["ticker_truncated"])
        expected = [(f"LN_{n:04}/A", "linden") for n in range(1, 13)]
        for page, ids in ((latest, expected[:5]), (active, expected)):
            self.assertEqual([(row["raw_id"], row["tenant"]) for row in page["observations"]], ids)
            self.assertFalse(page["fetch_allowed"])
            self.assertFalse(page["withdrawals"])
        self.assertEqual(profile["active_ids"], [key for key, _ in expected])
        self.assertEqual(json.dumps(panel, sort_keys=True), frozen)
        self.assertEqual(inspect(json.loads(frozen)), report)

    def test_ticker_cannot_demonstrate_completeness_or_replace_active(self):
        panel = fixture(17)
        latest, active = panel["tenants"][0]["pages"]
        latest["closing_filter"] = "Tomorrow"
        self.assertIsNone(inspect(panel)["profiles"][0]["ticker_truncated"])
        del latest["closing_filter"]
        latest["capture"]["observed_at"] = "2026-07-13T01:00:00Z"
        self.assertIsNone(inspect(panel)["profiles"][0]["ticker_truncated"])
        _set(active, "<p>Session expired</p>")
        profile = inspect(panel)["profiles"][0]
        self.assertIsNone(profile["selected_route"])
        self.assertFalse(profile["active_ids"])
        self.assertEqual(profile["pages"][0]["coverage"], "partial")

    def test_reordered_multilingual_rows_and_pending_identifiers(self):
        html = ("<table><tr><th>Reference</th><th>  Name of Work </th><th> Tender ID </th>"
                "<th>Bid Submission End Date</th></tr>"
                "<tr><td>FY/05</td><td>  जल &amp; ऊर्जा  </td><td>٠٠1/Ab </td><td>30 Nov</td></tr>"
                "<tr><td>FY/06</td><td>Canal</td><td> </td><td></td></tr>"
                "<tr><td>FY/07</td><td>Plant</td><td>—</td><td>N/A</td></tr></table>")
        page = _read(html)
        first, *pending = page["observations"]
        self.assertEqual(page["source"]["sha256"], sha256(html.encode()).hexdigest())
        self.assertEqual(first["raw_id"], "٠٠1/Ab ")
        self.assertEqual(first["title"], "  जल & ऊर्जा  ")
        self.assertEqual(first["closing"], "30 Nov")
        self.assertEqual(first["fields"][2]["cell"], dict(table="nic-active", row=2, column=3))
        for index, row in enumerate(pending, 6):
            self.assertEqual(row["identifier_status"], "pending")
            self.assertIsNone(row["raw_id"])
            self.assertIsNone(row["identity"])
            self.assertIsNone(row["closing"])
            self.assertEqual(row["tender_reference"], f"FY/0{index}")
        self.assertEqual(len({r["reference"] for r in page["observations"]}), 3)

    def test_supplementary_columns_keep_original_positions_and_detail_mapping(self):
        html = ("<table><tr><th> Name of Work </th><th> Accounting circle </th>"
                "<th>Tender ID</th><th>Accounting circle</th><th>Tender Details</th>"
                "<th>Reference</th><th>Organisation Chain</th>"
                "<th>Closing Date</th><th>Bid Opening Date</th></tr>"
                "<tr><td>River walk</td><td>  05 </td><td>012/b</td><td>06</td>"
                "<td><a href='notice/012'>View</a></td><td>24/25/10</td>"
                "<td>Basin || Works</td><td>3 July</td><td>4 July</td></tr></table>")
        page = _read(html)
        self.assertEqual(page["status"], "parsed")
        row, = page["observations"]
        self.assertEqual((row["title"], row["raw_id"], row["tender_reference"]),
                         ("River walk", "012/b", "24/25/10"))
        self.assertEqual((row["organisation"], row["closing"], row["opening"]),
                         ("Basin || Works", "3 July", "4 July"))
        self.assertEqual(row["detail_url"], "https://linden.example/works/notice/012")
        self.assertEqual(row["fields"][4]["name"], "detail")
        self.assertEqual(len(page["warnings"]), 2)
        for i, (column, label, raw) in enumerate(((2, " Accounting circle ", "  05 "),
                                                 (4, "Accounting circle", "06"))):
            location = dict(table="nic-active", row=2, column=column)
            self.assertEqual(row["fields"][column - 1], dict(name=None, label=label, raw=raw, cell=location))
            self.assertEqual(page["warnings"][i],
                             dict(code="unknown_column", field=None, label=label, cell=location))

    def test_drift_and_conflicting_aliases_are_held_even_with_extra_columns(self):
        html = ("<table><tr><th>Title</th><th>Cost centre</th><th>Tender ID</th><th>Tender Details</th></tr>"
                "<tr><td>Bridge</td><td>East</td><td>007</td><td>Form</td></tr></table>")
        for old, renamed in (("Title", "Local summary"), ("Tender ID", "Local key"),
                             ("Cost centre", "Tender Identifier"), ("Tender Details", "Name of Work")):
            with self.subTest(old=old, renamed=renamed):
                page = _read(html.replace(old, renamed))
                self.assertEqual((page["status"], page["observations"]), ("parser_review", []))
                self.assertIn(renamed, page["headings"])

    def test_structure_and_unsupported_required_columns_are_held(self):
        for html in (_TABLE[:-3], _TABLE + _TABLE, _TABLE + "<p>No results</p>",
                     _TABLE.replace("Title", "Tender Identifier"), _TABLE.replace("Title", "Scope"),
                     _TABLE.replace("<td>", "<td hidden>"), _TABLE.replace("000A", ""),
                     _TABLE.replace("000A", "000<br>A"),
                     "<base href='/different/'>" + _TABLE, _TABLE.replace("<td>", "<td colspan='2'>")):
            with self.subTest(html=html):
                page = _read(html)
                self.assertEqual((page["status"], page["observations"]), ("parser_review", []))

    def test_nonextension_amendment_is_unresolved(self):
        page = _read(_TABLE.replace("</th></tr>", "</th><th>Corrigendum</th></tr>").replace(
            "</td></tr>", "</td><td>Cancellation of extension</td></tr>"))
        row = page["observations"][0]
        self.assertEqual(row["amendment"], "Cancellation of extension")
        self.assertIsNone(row["extension"])

    def test_inert_and_contradictory_empties_are_unreliable(self):
        for html in ("<p hidden>No results</p>", "<template><p>No results</p></template>",
                     "<p>No results</p><div>Loading...</div>", "<h2>Maintenance</h2><p>No results</p>",
                     "<p>No tenders found</p><a href='2' rel='next'>Next</a>"):
            with self.subTest(html=html):
                self.assertEqual(_read(html)["status"], "parser_review")
        self.assertEqual(_read("<p>No <strong>results</strong></p>")["status"], "empty")

    def test_protected_or_stale_content_overrides_old_rows_and_zero_message(self):
        for prefix, status in (("<span>Session expired. Please log in to continue.</span>", "stale_session"),
                               ("<img alt='Captcha'>", "access_limited"),
                               ("<iframe src='/captcha'></iframe>", "access_limited"),
                               ("<input name='verifyCaptcha'>", "access_limited"),
                               ("<p>Enter <b>CAPTCHA</b></p>", "access_limited"),
                               ("<form><input type=password></form>", "access_limited"),
                               ("<h1>Login required</h1>", "access_limited")):
            for body in (_TABLE, "<p>No results</p>"):
                with self.subTest(prefix=prefix):
                    page = _read(prefix + body)
                    self.assertEqual((page["status"], page["observations"]), (status, []))
                    self.assertEqual(page["coverage"], "unknown")
        for code, expected in ((403, "access_limited"), (429, "access_limited"), (503, "http_error")):
            self.assertEqual(_read(_TABLE, http_status=code)["status"], expected)

    def test_challenge_in_layout_table_is_distinct_from_a_listing_title(self):
        for message, expected in (
                ("Please enter CAPTCHA to search for tenders", "access_limited"),
                ("Please sign in to search", "access_limited"),
                ("Your session has <b>expired</b>. Please log in again.", "stale_session")):
            prompt = f"<table><tr><td>{message}</td></tr></table>"
            for html in (prompt, f"<form>{prompt}</form>", _TABLE + prompt):
                with self.subTest(html=html):
                    page = _read(html)
                    self.assertEqual((page["status"], page["observations"]), (expected, []))
                    self.assertEqual(page["coverage"], "unknown")
        for title in ("CAPTCHA services", "Improve session expired notice", "Login required signage"):
            page = _read(_TABLE.replace("Footbridge", title))
            self.assertEqual(page["observations"][0]["title"], title)

    def test_public_navigation_and_hidden_or_inert_prompts(self):
        for prefix in ("<header><a href='/login'>Login</a></header>",
                       "<p>Sign in to receive alerts</p>", "<div hidden>CAPTCHA</div>",
                       "<script>const notice = 'session expired'</script>"):
            with self.subTest(prefix=prefix):
                page = _read(prefix + _TABLE.replace("Footbridge", "CAPTCHA support"))
                self.assertEqual(page["status"], "parsed")

    def test_unsafe_detail_links_are_suppressed(self):
        for href in ("../sibling/099", "//other.example/detail", "https://cedar.example/works/099",
                     "detail?session=private", "javascript:void(0)", "http://linden.example/works/099"):
            with self.subTest(href=href):
                page = _read(_TABLE.replace("Footbridge", f'<a href="{href}">Footbridge</a>'))
                self.assertIsNone(page["observations"][0]["detail_url"])
                self.assertTrue(page["warnings"])
                self.assertNotIn(href, json.dumps(page))

    def test_offline_url_policy_checks_unjoined_links_and_routes_without_requests(self):
        html = _TABLE.replace("Footbridge", "<a href='register/../entry'>Bridge</a>")
        html += '<a rel="next" data-page="2" href="more//rows">Next</a>'
        with patch("network.retrieve", side_effect=AssertionError), patch("socket.socket", side_effect=AssertionError), \
                patch("socket.getaddrinfo", side_effect=AssertionError):
            page = _read(html)
            self.assertEqual(page["status"], "parsed")
            self.assertIsNone(page["observations"][0]["detail_url"])
            self.assertIsNone(page["next_page"])
            self.assertFalse(page["fetch_allowed"])
            self.assertEqual([w["code"] for w in page["warnings"]].count("unsupported_link"), 2)
            self.assertNotIn("register/../entry", json.dumps(page))
            self.assertNotIn("more//rows", json.dumps(page))
            for path in ("/test//item", "/test/../item", "/test?session=expired", "/" + "x"*2048):
                panel = fixture(15)
                panel["tenants"][0]["routes"]["search"]["url"] = "https://linden.example" + path
                with self.assertRaises(ValueError):
                    inspect(panel)

    def test_pagination_is_an_intent_only_and_honours_the_cap(self):
        html = _TABLE + '<a rel="next" data-page="3" href="next">Next</a>'
        page = _read(html, page=2, page_cap=3)
        self.assertEqual(page["next_page"]["page"], 3)
        self.assertFalse(page["fetch_allowed"])
        for version in (html, html.replace('data-page="3"', ''), html.replace('data-page="3"', 'data-page="5"')):
            page = _read(version, page=2, page_cap=2)
            self.assertEqual((page["coverage"], page["next_page"]), ("capped", None))
