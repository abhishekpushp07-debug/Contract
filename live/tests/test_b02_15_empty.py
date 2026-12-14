"""B02.15: zero results need positive structural proof: the control's results table, empty, with the
official marker inside it, on page 1 of 1, and a control capture that returns the known record."""
from hashlib import sha256
import unittest

from live.listing import Capture, confirm_empty, read_listing
from _b02_3_support import (HEADERS, KNOWN, Verdict, arm_tripwire, disarm_tripwire, empty_page, empty_table,
                            page, table, tripwire_is_armed)

CONTROL = "PWD/2026-27/001"
CONTROL_PAGE = table(["Tender ID", "Tender Reference Number", "Title"],
                     [["T-9", CONTROL, "Known record"], ["T-10", "PWD/2026-27/002", "Another"]])
TEMPLATE = ("Tender ID", "Tender Reference Number", "Title")
MARKER = empty_page(headers=TEMPLATE)


def setUpModule():
    arm_tripwire()


def tearDownModule():
    disarm_tripwire()


def cap(markup, number=1, tenant="delta", route="active", status=200):
    return Capture("src", tenant, route, status, page(markup), page=number)


def confirm(markup=MARKER, control=CONTROL_PAGE, reference=CONTROL, **over):
    return confirm_empty(cap(markup, **over), cap(control), reference)


def empty(before="", after="", headers=TEMPLATE, marker="No Results"):
    return empty_page(before, after, headers, marker)


class EmptyTests(unittest.TestCase):
    def test_tripwire_is_armed(self):
        self.assertTrue(tripwire_is_armed())

    def test_fixed_input_exact_result_and_binding(self):
        outcome = confirm()
        self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows),
                         ("empty_confirmed", ("official_marker", "template_matched", "pagination_complete",
                                              "control_passed"), ()))
        self.assertEqual((outcome.source_key, outcome.tenant, outcome.route),
                         ("src", "delta", "active"))
        self.assertEqual(outcome.body_sha256, sha256(MARKER.encode()).hexdigest())
        self.assertEqual(confirm(empty(before="Page 1 of 1")).coverage, "empty_confirmed")
        by_reference = confirm(empty(headers=("Tender Reference Number", "Title")),
                               control=table(["Tender Reference Number", "Title"], [[CONTROL, "t"]]))
        self.assertEqual(by_reference.coverage, "empty_confirmed")

    def test_read_listing_never_confirms_empty(self):
        for markup, reason in ((MARKER, "unreadable"), ("<html><body><p>No Results</p></body></html>",
                                                        "empty_unproven")):
            outcome = read_listing(cap(markup))
            self.assertEqual(outcome, read_listing(cap(markup)))
            self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", (reason,)))
            self.assertEqual(outcome.body_sha256, sha256(markup.encode()).hexdigest())

    def test_the_template_is_the_controls_header_row(self):
        cases = {
            "no table at all": ("<html><body><p>No Results</p></body></html>", "template_missing"),
            "other header labels": (empty(headers=("Tender ID", "Subject", "Value")), "template_missing"),
            "labels in another order": (empty(headers=("Title", "Tender ID", "Tender Reference Number")),
                                        "template_missing"),
            "extra header column": (empty(headers=TEMPLATE + ("Closing",)), "template_missing"),
            "marker only in a paragraph": ("<html><body><table><tr><th>Tender ID</th><th>Tender Reference "
                                           "Number</th><th>Title</th></tr></table><p>No Results</p></body></html>",
                                           "marker_outside_results"),
            "marker in another table": ("<html><body><table><tr><th>Tender ID</th><th>Tender Reference Number"
                                        "</th><th>Title</th></tr></table>" + empty_table(("Notice",)) + "</body></html>",
                                        "marker_outside_results"),
            "marker before the header row": ("<html><body><table><tr><td colspan=3>No Results</td></tr><tr><th>Tender ID</th>"
                                             "<th>Tender Reference Number</th><th>Title</th></tr></table></body></html>",
                                             "template_missing"),
            "a data row beside the marker": ("<html><body><table><tr><th>Tender ID</th><th>Tender Reference Number</th>"
                                             "<th>Title</th></tr><tr><td colspan=3>No Results</td></tr>"
                                             "<tr><td>T-1</td><td>R</td><td>Work</td></tr></table></body></html>",
                                             "template_missing"),
            "header row mixed with data cells": ("<html><body><table><tr><th>Tender ID</th><th>Tender Reference Number</th>"
                                                 "<th>Title</th><td>extra</td></tr><tr><td colspan=3>No Results</td></tr></table></body></html>",
                                                 "template_missing"),
            "two matching tables": (empty().replace("</body>", empty_table(TEMPLATE) + "</body>"), "template_missing"),
            "wrong marker wording": (empty(marker="No records to display"), "template_missing"),
            "marker with other words": (empty(marker="No Results found for your session"), "template_missing"),
        }
        for name, (markup, reason) in cases.items():
            with self.subTest(name):
                outcome = confirm(markup)
                self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows),
                                 ("unknown", (reason,), ()), name)

    HEAD = "<tr><th>Tender ID</th><th>Tender Reference Number</th><th>Title</th></tr>"

    def around(self, inner, wrap="{}"):
        return "<html><body>" + wrap.format("<table>" + self.HEAD + inner + "</table>") + "</body></html>"

    def test_a_marker_that_does_not_render_is_not_a_marker(self):
        row = "<tr{}><td colspan=3>No Results</td></tr>"
        hidden = ("style=display:none", "hidden", "aria-hidden='true'", "class='d-none'",
                  "style='visibility:hidden'", "style='display: none !important'")
        cases = {f"row {attrs}": self.around(row.format(" " + attrs)) for attrs in hidden}
        cases.update({f"cell {attrs}": self.around(f"<tr><td {attrs} colspan=3>No Results</td></tr>")
                      for attrs in hidden})
        cases["ancestor div"] = self.around("<tr><td colspan=3><div style=display:none>No Results</div></td></tr>")
        cases["hidden tbody"] = self.around("<tbody style=display:none><tr><td colspan=3>No Results</td></tr></tbody>")
        for tag in ("script", "style", "noscript", "template", "textarea"):
            cases[f"marker in {tag}"] = self.around(f"<tr><td colspan=3><{tag}>No Results</{tag}></td></tr>")
        for name, markup in cases.items():
            with self.subTest(name):
                outcome = confirm(markup)
                self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows),
                                 ("unknown", ("marker_outside_results",), ()), name)
        inert_table = {
            "table in noscript": "<noscript>{}</noscript>", "table in template": "<template>{}</template>",
            "table in display:none div": "<div style=display:none>{}</div>",
            "table in aria-hidden div": "<div aria-hidden='true'>{}</div>",
        }
        for name, wrap in inert_table.items():
            with self.subTest(name):
                outcome = confirm(self.around("<tr><td colspan=3>No Results</td></tr>", wrap))
                self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows),
                                 ("unknown", ("empty_shell",), ()), name)  # the reader sees no table at all
        self.assertEqual(confirm(self.around("<tr><td colspan=3>No Results</td></tr>")).coverage, "empty_confirmed")

    def test_challenge_and_interstitial_wording_is_an_access_prompt(self):
        for text in ("<p>Enter the characters shown</p><img src='c.png'>", "<p>I am not a robot</p>",
                     "<p>Security check</p>", "<p>Please verify you are human</p>", "<p>Type the characters shown below</p>",
                     "<p>Click to continue</p>", "<p>Click here to continue</p>", "<p>Continue to site</p>",
                     "<p>Enter the verification code</p>", "<div class='g-recaptcha'></div>"):
            outcome = confirm(empty(before="<div class='topbar'><a href='/l'>Sign In</a></div>" + text))
            self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()), text)
            self.assertIn(outcome.reasons, (("access_prompt",), ("access_limited",), ("captcha_prompt",)), text)
            outcome = confirm(empty(before=text))
            self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()), text)
        nav = "<div class='nav'><a href='/l'>Login</a></div>"
        self.assertEqual(confirm(empty(before=nav)).coverage, "empty_confirmed")

    def test_a_page_cut_off_before_the_closing_html_tag_cannot_confirm(self):
        whole = MARKER
        cut = whole[:whole.index("</body>")]
        for name, markup in {"no closing body or html": cut, "no closing html": whole.replace("</html>", ""),
                             "cut after the table": "<html><body>" + empty_table(TEMPLATE)}.items():
            outcome = confirm(markup)
            self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows),
                             ("unknown", ("malformed_markup",), ()), name)
        for tail in ("", "\n", "<!-- end -->", " <!-- a --> <!-- b -->\n"):
            self.assertEqual(confirm(whole + tail).coverage, "empty_confirmed", repr(tail))
        self.assertEqual(confirm(whole.replace("</html>", "</HTML>")).coverage, "empty_confirmed")

    def test_bytes_are_decoded_strictly_and_never_lossily(self):
        latin = ("<html><body>" + empty_table(TEMPLATE) + "<p>Caf\xe9</p></body></html>").encode("latin-1")
        outcome = confirm_empty(Capture("src", "delta", "active", 200, latin), cap(CONTROL_PAGE), CONTROL)
        self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows), ("unknown", ("undecodable",), ()))
        self.assertEqual(read_listing(Capture("src", "delta", "active", 200, latin)).reasons, ("undecodable",))
        declared = latin.replace(b"<html>", b"<html><head><meta charset='windows-1252'></head>")
        self.assertEqual(read_listing(Capture("src", "delta", "active", 200, declared)).reasons,
                         ("unsupported_charset",))
        utf8 = empty(before="<meta charset='utf-8'>").replace("<meta", "<head><meta", 1).replace(
            "'>", "'></head>", 1).encode("utf-8")
        good = Capture("src", "delta", "active", 200, utf8)
        self.assertEqual(confirm_empty(good, cap(CONTROL_PAGE), CONTROL).coverage, "empty_confirmed")
        with_cafe = Capture("src", "delta", "active", 200,
                            empty(after="<p>Caf\xe9 \u0938\u0921\u093c\u0915</p>").encode("utf-8"))
        self.assertEqual(confirm_empty(with_cafe, cap(CONTROL_PAGE), CONTROL).coverage, "empty_confirmed")

    def test_a_hidden_duplicate_table_is_ignored(self):
        hidden = "<div hidden>" + empty_table(TEMPLATE) + "</div>"
        outcome = confirm(empty(after=hidden))
        self.assertEqual((outcome.coverage, outcome.reasons[0]), ("empty_confirmed", "official_marker"))

    def test_an_unclosed_or_truncated_page_cannot_confirm(self):
        for name, markup in {
            "no closing tags": "<html><body><table>" + self.HEAD + "<tr><td colspan=3>No Results",
            "row closed, table open": "<html><body><table>" + self.HEAD + "<tr><td colspan=3>No Results</td></tr>",
            "cut inside the marker cell": "<html><body><table>" + self.HEAD + "<tr><td colspan=3>No Res",
        }.items():
            with self.subTest(name):
                outcome = confirm(markup)
                self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows),
                                 ("unknown", ("malformed_markup",), ()), name)

    def test_interrupted_pages_with_the_template_are_unknown(self):
        for text in ("<p>Request failed. Please try again.</p>", "<p>Loading...</p>",
                     "<p>An error occurred while processing your request</p>",
                     "<p>Your session is no longer active</p>", "<p>Session closed due to inactivity</p>",
                     "<meta http-equiv='refresh' content='0;url=/sso/login'>"):
            for markup in (empty(before=text), empty(after=text)):
                with self.subTest(text):
                    outcome = confirm(markup)
                    self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows),
                                     ("unknown", ("access_prompt",), ()), text)

    def test_the_real_reader_still_judges_the_rest_of_the_page(self):
        marker = "<tr><td colspan=3>No Results</td></tr>"
        cases = {
            "script in the table": "<html><body><table>" + self.HEAD + "<script>x=1</script>" + marker
                                   + "</table></body></html>",
            "base url": "<html><head><base href='/x/'></head><body><table>" + self.HEAD + marker
                        + "</table></body></html>",
            "hidden element in the table": "<html><body><table>" + self.HEAD + "<tr><td hidden>x</td></tr>" + marker
                                           + "</table></body></html>",
            "a second table": "<html><body><table>" + self.HEAD + marker + "</table><table><tr><th>X</th></tr>"
                              "</table></body></html>",
        }
        for name, markup in cases.items():
            with self.subTest(name):
                outcome = confirm(markup)
                self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows),
                                 ("unknown", ("unreadable",), ()), name)

    def test_too_many_tables_or_rows_cannot_confirm(self):
        marker = "<tr><td colspan=3>No Results</td></tr>"
        many_rows = "<html><body><table>" + self.HEAD + marker + "<tr></tr>" * 20_001 + "</table></body></html>"
        many_tables = "<table></table>" * 257 + MARKER
        for name, markup in {"rows": many_rows, "tables": many_tables}.items():
            with self.subTest(name):
                outcome = confirm(markup)
                self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows),
                                 ("unknown", ("malformed_markup",), ()), name)
        self.assertEqual(confirm("<html><body>" + "<table></table>" * 20 + empty_table(TEMPLATE)
                                 + "</body></html>").reasons, ("unreadable",))  # the reader rejects a second table

    def test_a_marker_in_a_nested_table_never_counts_for_the_outer_template(self):
        inner = "<table><tr><th>Notice</th></tr><tr><td>No Results</td></tr></table>"
        outer = self.around("<tr><td colspan=3>" + inner + "</td></tr>")
        outcome = confirm(outer)
        self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", ("marker_outside_results",)))
        same_header = ("<table>" + self.HEAD + "<tr><td colspan=3>No Results</td></tr></table>")
        outcome = confirm(self.around("<tr><td colspan=3>" + same_header + "</td></tr>"))
        self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", ("template_missing",)))

    def test_label_comparison_ignores_case_spacing_and_compatibility_forms(self):
        for headers in (("TENDER ID", "tender  reference\n number", "Title"),
                        ("Tender ID", "Tender Reference Number", "TITLE"),
                        ("Ｔender ID", "Tender Reference Number", "Title")):
            with self.subTest(headers):
                self.assertEqual(confirm(empty(headers=headers)).coverage, "empty_confirmed")

    def test_session_stubs_and_login_walls_with_the_marker_are_unknown(self):
        stub = ("<p>Your session in the client area has expired. A session will time out after 20 minutes "
                "of inactivity.</p>")
        nav = "<div class='nav'><a href='/nicgep/app?page=Home'>Home</a> | <a href='/nicgep/app?page=Login'>Login</a></div>"
        for name, markup in {
            "stub beside a bare marker": "<html><body>" + nav + stub + "<p>No results</p></body></html>",
            "stub without nav": "<html><body>" + stub + "<p>No results</p></body></html>",
            "login form beside a bare marker": "<html><body><form><input name=user><input type=password></form>"
                                               "<p>No results</p></body></html>",
            "otp wall": "<html><body><input type=tel>Send OTP<p>No results</p></body></html>",
            "stub plus a real empty table": empty(before=nav + stub),
            "stub hidden in script plus table": empty(after="<script>var m='Your session has ended'</script>"),
            "please login link plus table": empty(before="<p>Please <a href='/l'>Login</a> again.</p>"),
            "session timeout heading plus table": empty(before="<h3>Session Timeout</h3>"),
        }.items():
            with self.subTest(name):
                outcome = confirm(markup)
                self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()), name)
                self.assertNotEqual(outcome.reasons, ())

    def test_malformed_or_junk_markup_cannot_confirm(self):
        for name, markup in {
            "ends inside a tag": MARKER.replace("</html>", "<div class='x"),
            "unterminated comment": MARKER.replace("</body>", "<!-- never closed</body>"),
            "unterminated script": MARKER.replace("</body>", "<script>var a=1;</body>"),
            "mostly junk": MARKER + "�" * (len(MARKER) * 2),
        }.items():
            with self.subTest(name):
                outcome = confirm(markup)
                self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", ("malformed_markup",)), name)
        self.assertEqual(confirm(MARKER.replace("</body>", "<!-- closed --><script>1</script></body>")).coverage,
                         "empty_confirmed")
        self.assertEqual(confirm(MARKER + "\n<!-- end -->  \n").coverage, "empty_confirmed")

    def test_pagination_must_be_exactly_page_one_of_one(self):
        nxt = "<a rel='next' href='list?p=2' data-page='2'>Next</a>"
        cases = {
            "page 3": dict(number=3),
            "page 2": dict(number=2),
            "next link": dict(markup=empty(after=nxt)),
            "1 of 2": dict(markup=empty(before="Page 1 of 2")),
            "3 of 3 printed": dict(markup=empty(before="Page 3 of 3")),
            "1/4 printed": dict(markup=empty(before="Page 1/4")),
            "2 / 2 on page 1": dict(markup=empty(before="Page 2 / 2")),
        }
        for name, over in cases.items():
            with self.subTest(name):
                outcome = confirm(**over)
                self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()))
                self.assertIn("pagination_incomplete", outcome.reasons)
        beyond = confirm(empty(before="Page 1 of 1"), number=2)
        self.assertEqual(beyond.reasons, ("page_beyond_total",))
        self.assertEqual(read_listing(cap(empty(before="Page 3 of 2"), number=3)).reasons,
                         ("page_beyond_total",))

    def test_any_printed_pager_beyond_one_page_refuses_empty(self):
        for text in ("1 - 10 of 57", "Showing 1 to 10 of 57 entries", "Page: 1 / 5", "Pg 1 of 5",
                     "Page No. 1 of 5", "Page 1 of 2", "page1of3", "Showing 1 of 2", "Page 2 / 2",
                     "Page 7 of 7"):
            with self.subTest(text):
                outcome = confirm(empty(before="<div>" + text + "</div>"))
                self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", ("pagination_incomplete",)))
        for text in ("Page 1 of 1", "Pg 1/1", "Showing 0 of 0 entries", "Page No. 1 of 1"):
            outcome = confirm(empty(before="<div>" + text + "</div>"))
            self.assertEqual(outcome.coverage, "empty_confirmed", text)

    def test_hindi_pager_forms_refuse_empty(self):
        page_word = "पृष्ठ"
        of_word = "का"
        for text in (f"{page_word} 1 / 5", f"{page_word} 2 {of_word} 5", f"{page_word} 1 {of_word} 3",
                     f"{page_word}: 3 / 9", f"{page_word} 1/2", f"{page_word} 3 / 3"):
            outcome = confirm(empty(before="<div>" + text + "</div>"))
            self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", ("pagination_incomplete",)), text)
        for text in (f"{page_word} 1 / 1", f"{page_word} 1 {of_word} 1"):
            self.assertEqual(confirm(empty(before="<div>" + text + "</div>")).coverage, "empty_confirmed", text)
        beyond = confirm(empty(before=f"{page_word} 2 {of_word} 1"), number=2)
        self.assertEqual(beyond.reasons, ("page_beyond_total",))

    def test_any_next_page_control_refuses_empty_even_hidden_or_without_rel(self):
        controls = (
            "<a href='list?x=1'>Next</a>", "<a href='#'>  next </a>", "<a href='#'>›</a>",
            "<a href='#'>»</a>", "<a href='#'>अगला</a>", "<span>Next</span>",
            "<li><a href='#'><span>Next</span></a></li>", "<button>›</button>",
            "<a href='/list?page=2'>2</a>", "<a href='/list?PageNo=2'>2</a>",
            "<a href=\"javascript:__doPostBack('pager','Page$Next')\">x</a>",
            "<a href='#' onclick=\"go('next')\">x</a>", "<a class='pager-next' href='#'>x</a>",
            "<input type=submit value=Next>", "<a hidden href='?p=2'>Next</a>",
            "<div style='display:none'><a href='#' id='lnk_next'>x</a></div>",
            "<a rel='next' href='?p=2'>x</a>", "<a data-next='1'>x</a>",
        )
        for control in controls:
            with self.subTest(control):
                outcome = confirm(empty(after=control))
                self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()))
                self.assertIn(outcome.reasons[0], ("pagination_incomplete", "access_prompt", "unreadable"))
        for control in ("<a href='/help'>Next steps</a>", "<div class='context nextgen'>x</div>",
                        "<a href='/contact'>Contact</a>"):
            self.assertEqual(confirm(empty(after=control)).coverage, "empty_confirmed", control)
        self.assertEqual(confirm(empty(after="<a href='?p=2'>Next</a>")).reasons, ("pagination_incomplete",))

    def test_the_control_must_return_the_exact_known_record(self):
        cases = {
            "other record": (CONTROL_PAGE, "PWD/2026-27/003"),
            "lowercase": (CONTROL_PAGE, CONTROL.lower()),
            "padded": (CONTROL_PAGE, " " + CONTROL + " "),
            "prefix only": (CONTROL_PAGE, CONTROL[:-1]),
            "control is empty": (MARKER, CONTROL),
            "control is a login page": ("<form><input type=password></form>", CONTROL),
            "control is a shell": ("<div id=app></div>", CONTROL),
        }
        for name, (control, reference) in cases.items():
            with self.subTest(name):
                outcome = confirm(control=control, reference=reference)
                self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", ("control_failed",)))
        for reference in ("", "   "):
            self.assertEqual(confirm(reference=reference).reasons, ("control_missing",))
        for key, other in (("tenant", "cedar"), ("route", "latest")):
            mismatch = confirm_empty(cap(MARKER), cap(CONTROL_PAGE, **{key: other}), CONTROL)
            self.assertEqual(mismatch.reasons, ("control_mismatch",))
        self.assertEqual(confirm_empty(cap(MARKER), Capture("other", "delta", "active", 200,
                                                           page(CONTROL_PAGE)), CONTROL).reasons,
                         ("control_mismatch",))

    def test_mutation_failed_page_never_confirms_and_bad_arguments_are_refused(self):
        self.assertEqual(confirm(empty(before="<form><input type=password></form>")).reasons, ("login_form",))
        self.assertEqual(confirm(empty(after="<script>'Session expired'</script>")).reasons,
                         ("access_prompt",))
        self.assertEqual(confirm_empty(cap(MARKER, status=503), cap(CONTROL_PAGE), CONTROL).reasons,
                         ("http_status",))
        self.assertEqual(confirm(CONTROL_PAGE).coverage, "rows")
        for args in ((cap(MARKER), page(CONTROL_PAGE), CONTROL), (cap(MARKER), cap(CONTROL_PAGE), None),
                     (cap(MARKER), cap(CONTROL_PAGE), b"x")):
            with self.assertRaises(ValueError):
                confirm_empty(*args)
        with self.assertRaises(ValueError):
            confirm(number=0)

    def test_replay_is_byte_identical(self):
        self.assertEqual(repr(confirm()).encode(), repr(confirm()).encode())
        self.assertEqual(repr(confirm(number=3)).encode(), repr(confirm(number=3)).encode())


if __name__ == "__main__":
    unittest.main()
