"""B02.11: login pages, empty shells and expired sessions leave coverage unknown."""
import time
import unittest
from unittest import mock

from adapter import Page

from live.listing import (BUDGET_NS, CHUNK, MAX_BODY, Capture, _access_prompt, _scan, confirm_empty,
                          read_listing)
from _b02_3_support import Verdict, empty_page, empty_table, arm_tripwire, disarm_tripwire, page, table, tripwire_is_armed


def setUpModule():
    arm_tripwire()


def tearDownModule():
    disarm_tripwire()


def prompt(markup):
    checkpoint = lambda: None
    return _access_prompt(_scan(markup, checkpoint), checkpoint)


def capture(markup, status=200, route="active"):
    return Capture("src-delta", "delta", route, status, page(markup))


LOGIN = "<html><body><form action='/auth'><input type='password' name='p'></form></body></html>"
CAPTCHA = "<html><body><div class='captcha'>Enter the code</div></body></html>"
EXPIRED = "<html><body><p>Your session has expired.</p></body></html>"
SHELL = "<html><body><div id='app'></div><script src='/app.js'></script></body></html>"
GOOD = table(["Tender ID", "Tender Title"], [["D/1", "Dock one"]])


class InconclusiveTests(unittest.TestCase):
    def test_tripwire_is_armed(self):
        self.assertTrue(tripwire_is_armed())

    def test_fixed_inputs_with_exact_results(self):
        for markup, reason in ((LOGIN, "login_form"), (CAPTCHA, "captcha_prompt"),
                               (EXPIRED, "session_expired"), (SHELL, "empty_shell"),
                               ("", "empty_shell")):
            with self.subTest(reason=reason):
                self.assertEqual(read_listing(capture(markup)), Verdict("unknown", (reason,), ()))

    def test_non_200_and_garbage_are_unknown(self):
        self.assertEqual(read_listing(capture(GOOD, status=503)).reasons, ("http_status",))
        self.assertEqual(read_listing(Capture("k", "t", "active", 200, b"\xff\xfe<p>")).reasons,
                         ("undecodable",))

    def test_mutation_login_form_over_real_table_is_refused(self):
        # Domain mutation: a good listing gains a password input; it must stop being trusted.
        mutated = GOOD.replace("<table>", "<form><input type='password'></form><table>")
        self.assertEqual(read_listing(capture(mutated)), Verdict("unknown", ("login_form",), ()))
        for bad in (Capture("k", "t", "nowhere", 200, b""), Capture("k", "t", "active", 200, "x"),
                    Capture("", "t", "active", 200, b""), Capture("k", "t", "active", 99, b"")):
            with self.assertRaises(ValueError):
                read_listing(bad)

    def test_access_prompt_beside_the_marker_is_never_an_empty_result(self):
        marker = "<p>No Results</p>"
        repros = (
            "<input type=tel name=n>Send OTP", "<h2>Bidder Login</h2><input name=mobile>",
            "<img alt='Enter security code'><input name=code>",
            "<script>var m='Your session has expired'</script>",
            "<div hidden>Your session has expired</div>",
            "<p>Your session has ended. Please login again.</p>",
            "<p>Invalid session. Please login again.</p>",
            "<input type=email>", "<input type=number>", "<input id=UserName>",
            "<p>Unauthorised</p>", "<p>Access Denied</p>", "<p>Enter the verification code</p>",
            "<p>One Time Password</p>", "<a title='Sign in'>x</a>",
        )
        for extra in repros:
            with self.subTest(extra=extra):
                outcome = read_listing(capture("<html><body>" + marker + extra + "</body></html>"))
                self.assertEqual(outcome.coverage, "unknown")
                self.assertIn(outcome.reasons[0], ("access_prompt", "access_limited", "session_expired",
                                                   "login_form", "captcha_prompt"))
        for extra in repros[:8]:  # these the reader cannot see: only the new scan stops them
            outcome = read_listing(capture("<html><body>" + marker + extra + "</body></html>"))
            self.assertEqual(outcome.reasons, ("access_prompt",), extra)

    def test_rows_page_mentioning_login_stays_rows(self):
        markup = table(["Tender ID", "Title"], [["D/1", "Supply of login terminals and OTP tokens"]])
        self.assertEqual(read_listing(capture(markup)).coverage, "rows")

    def test_body_limit_is_exactly_the_adapter_limit(self):
        base = table(["Tender ID", "Title"], [["D/1", "Dock one"]])
        pad = lambda n: base + "<!--" + "x" * (n - len(base) - 7) + "-->"
        self.assertEqual(len(pad(MAX_BODY)), MAX_BODY)
        self.assertEqual(MAX_BODY, 512 * 1024)
        self.assertEqual(read_listing(capture(pad(MAX_BODY))).coverage, "rows")
        self.assertEqual(read_listing(capture(pad(MAX_BODY + 1))),
                         Verdict("unknown", ("oversize",), ()))

    def test_deadline_uses_the_injected_clock(self):
        ticks = iter(range(0, 10**12, 3_000_000_000))  # 3 s per checkpoint, budget 5 s
        outcome = read_listing(capture(GOOD), clock_ns=lambda: next(ticks))
        self.assertEqual(outcome, Verdict("unknown", ("timeout",), ()))
        self.assertEqual(read_listing(capture(GOOD), clock_ns=lambda: 0).coverage, "rows")

    def test_non_utf8_declarations_are_unsupported(self):
        for head in ("<meta charset='windows-1252'>", "<meta charset=iso-8859-1>",
                     "<meta http-equiv='Content-Type' content='text/html; charset=utf-16'>",
                     "<?xml version='1.0' encoding='latin-1'?>"):
            with self.subTest(head=head):
                outcome = read_listing(capture(head + GOOD))
                self.assertEqual(outcome, Verdict("unknown", ("unsupported_charset",), ()))
        for head in ("<meta charset='UTF-8'>", "<meta charset=utf8>"):
            self.assertEqual(read_listing(capture(head + GOOD)).coverage, "rows")

    def test_regex_floods_finish_fast_and_stay_unknown(self):
        floods = ("<?xml ", "<meta charset=", "<meta content='charset=", "<input name=", "page ",
                  "page" + " " * 50, "session ", "session" + " " * 20, "log ", "of ", "one ", "<a href='?a&",
                  "<!-- ", "<![CDATA[", "&", " ", "\u0932\u0949 ")
        for unit in floods:
            body = (unit * (MAX_BODY // len(unit) + 1)).encode()[:MAX_BODY]
            for prefix in (b"", b"<p>No Results</p>"):
                item = Capture("src-delta", "delta", "active", 200, (prefix + body)[:MAX_BODY])
                started = time.monotonic()
                outcome = read_listing(item)
                both = confirm_empty(item, item, "X")
                elapsed = time.monotonic() - started
                self.assertLess(elapsed, 2.0, (unit, prefix))
                self.assertEqual((outcome.coverage, both.coverage), ("unknown", "unknown"), unit)

    def test_xml_declaration_counts_only_at_the_document_start(self):
        self.assertEqual(read_listing(capture("<?xml version='1.0' encoding='latin-1'?>" + GOOD)).reasons,
                         ("unsupported_charset",))
        self.assertEqual(read_listing(capture("\ufeff <?xml version='1.0' encoding='latin-1'?>" + GOOD)).reasons,
                         ("unsupported_charset",))
        self.assertEqual(read_listing(capture(GOOD + "<?xml version='1.0' encoding='latin-1'?>")).coverage,
                         "rows")  # not a declaration: it is not at the start

    def test_every_pre_scan_checks_the_deadline_each_chunk(self):
        calls = []
        padded = "<html><body><p>No Results</p><!--" + "x" * (MAX_BODY - 60) + "--></body></html>"
        chunks = -(-len(padded) // CHUNK)

        class Silent:  # the reader makes no checks, so only the pre-scans are counted
            def __init__(self, route, status):
                self.reason = None

            def parse(self, body, *, context, checkpoint):
                return Page((), "x", True)
        with mock.patch("live.listing.ListingReader", Silent):
            outcome = read_listing(capture(padded), clock_ns=lambda: calls.append(1) or 0)
        self.assertEqual(outcome.reasons, ("empty_unproven",))
        # scan, pager search, next-page search and access scan each take one check per chunk
        self.assertGreaterEqual(len(calls), 4 * chunks)

    def test_the_deadline_starts_before_any_pre_scan(self):
        ticks = iter([0] + [10**12] * 100)
        self.assertEqual(read_listing(capture(GOOD), clock_ns=lambda: next(ticks)),
                         Verdict("unknown", ("timeout",)))

    def test_confirm_empty_shares_one_deadline_across_both_parses(self):
        marker = empty_page()
        rows = "".join(f"<tr><td>T-{i}</td><td>Known {i}</td></tr>" for i in range(5))
        known = ("<html><body><table><tr><th>Tender ID</th><th>Title</th></tr>" + rows
                 + "</table><!--" + "x" * 300_000 + "--></body></html>")

        def calls_of(item):
            box = []
            read_listing(item, clock_ns=lambda: box.append(1) or 0)
            return len(box)
        page_calls, control_calls = calls_of(capture(marker)), calls_of(capture(known))
        self.assertGreater(control_calls, 5 * page_calls)
        # The control alone fits the budget; page plus control together do not.
        step = int(5_000_000_000 / (control_calls + page_calls / 2))

        def stepped():
            stepped.now += step
            return stepped.now
        stepped.now = 0
        outcome = confirm_empty(capture(marker), capture(known), "T-3", clock_ns=stepped)
        self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", ("timeout",)))
        self.assertEqual(confirm_empty(capture(marker), capture(known), "T-3").coverage, "empty_confirmed")

    NAV = "<div class='nav'><a href='/login'>Bidder Login</a> <a href='/signin'>Sign in</a></div>"

    def test_a_login_link_in_site_chrome_is_not_a_prompt(self):
        known = table(["Tender ID", "Title"], [["T-9", "Known"]])
        page_ok = empty_page(before=self.NAV)
        self.assertEqual(confirm_empty(capture(page_ok), capture(known), "T-9").coverage, "empty_confirmed")
        form = empty_page(before=self.NAV, after="<form action='/auth'><input name=user><input type=password></form>")
        self.assertEqual(confirm_empty(capture(form), capture(known), "T-9").coverage, "unknown")
        long_label = page_ok.replace("Bidder Login</a> <a", "Bidder Login " + "x " * 50 + "</a> <a")
        self.assertEqual(confirm_empty(capture(long_label), capture(known), "T-9").reasons, ("access_prompt",))
        in_script = empty_page(before=self.NAV, after="<script>var m='Bidder Login'</script>")
        self.assertEqual(confirm_empty(capture(in_script), capture(known), "T-9").reasons, ("access_prompt",))
        in_attr = page_ok.replace("class='nav'", "class='nav' title='Please sign in'")
        self.assertEqual(confirm_empty(capture(in_attr), capture(known), "T-9").reasons, ("access_prompt",))
        marker = "<html><body>" + self.NAV + "<p>No Results</p></body></html>"
        unclosed = "<html><body><a href='/x'>Your session has expired<p>No Results</p></body></html>"
        self.assertEqual(read_listing(capture(unclosed)).coverage, "unknown")
        self.assertEqual(read_listing(capture(marker)).reasons, ("empty_unproven",))

    def test_only_exact_chrome_labels_are_skipped(self):
        repros = (
            "<a>Your session has ended. Login again</a>", "<a>You have been logged out. Sign in</a>",
            "<a>Session is no longer valid</a>", "<a>Invalid session - click to re-login</a>",
            "<a>Enter OTP to continue</a>", "<a>\u0938\u0924\u094d\u0930 \u0938\u092e\u093e\u092a\u094d\u0924, "
            "\u092a\u0941\u0928\u0903 \u0932\u0949\u0917\u093f\u0928 \u0915\u0930\u0947\u0902</a>",
            "<div id=content><a>Your session has ended. Login again</a></div>",
            "<a href='#'><script>var m='Your session has ended'</script></a>",
            "<a href='#'><script>Bidder Login</script></a>", "<a>Login to continue</a>", "<a>Bidder Login now</a>", "<a>Login / Register / Reset</a>",
        )
        known = table(["Tender ID", "Title"], [["T-9", "Known"]])
        for link in repros:
            marker = empty_page(after=link)
            with self.subTest(link):
                outcome = confirm_empty(capture(marker), capture(known), "T-9")
                self.assertEqual(outcome.coverage, "unknown")
                self.assertIn(outcome.reasons, (("access_prompt",), ("access_limited",), ("session_expired",),
                                                ("login_form",)))
        labels = ("<a>Bidder Login</a>", "<a>Login / Register</a>", "<a>\u0932\u0949\u0917\u093f\u0928</a>",
                  "<a>  Sign\n In  </a>", "<a>Officer Login / Sign up</a>", "<a>Bidder Enrollment</a>",
                  "<a>\u0932\u0949\u0917 \u0907\u0928</a>", "<a>Bidder Login / Enrolment</a>")
        wrappers = ("<div class='nav'>{}</div>", "<nav>{}</nav>", "<header>{}</header>",
                    "<div role='navigation'>{}</div>", "<ul class='top-menu'><li>{}</li></ul>",
                    "<div id=x><div class='navbar'><span>{}</span></div></div>",
                    "<ul><li>{}</li></ul>", "<p>{} | </p>")  # the rest of the block is only separators
        for link in labels:
            for wrapper in wrappers:
                marker = empty_page(before=wrapper.format(link))
                with self.subTest(link=link, wrapper=wrapper):
                    self.assertEqual(confirm_empty(capture(marker), capture(known), "T-9").coverage,
                                     "empty_confirmed")
        # Outside nav, header and menu, and amid other text, the same label is a prompt.
        for html in ("<p>Please <a href='/l'>Login</a> again.</p>", "<p>Kindly <a>Bidder Login</a> to proceed</p>",
                     "<a>Bidder Login</a>", "<div>Please <span>x</span> <a>Login</a></div>",
                     "<p><a>Login</a> to participate in tenders</p>"):
            marker = empty_page(before=html)
            with self.subTest(html=html):
                self.assertEqual(confirm_empty(capture(marker), capture(known), "T-9").coverage, "unknown")

    def test_chrome_in_navigation_is_skipped_whatever_else_the_nav_says(self):
        self.assertFalse(prompt("<nav><a>Bidder Login</a> Welcome to the tender portal</nav>"))
        self.assertFalse(prompt("<div class='navbar'><b>Home</b> <a>Login</a> Contact</div>"))
        self.assertTrue(prompt("<div><b>Home</b> <a>Login</a> Contact</div>"))
        # A link whose block closed before the link did is not skippable chrome.
        self.assertTrue(prompt("<p>Please <a href='/l'>Login</p></a>"))

    def test_an_unclosed_chrome_link_and_modal_links_are_not_skipped(self):
        self.assertTrue(prompt("<nav><a href='/l'>Login"))
        self.assertFalse(prompt("<nav><a href='/l'>Login</a></nav>"))
        self.assertTrue(prompt("<div class='modal-header'><a href='/l'>Login</a></div>"))
        self.assertTrue(prompt("<div id=loginModal class='modal'><nav><a href='/l'>Bidder Login</a></nav></div>"))
        self.assertTrue(prompt("<div role='dialog'><ul><li><a>Login</a></li></ul></div>"))
        self.assertFalse(prompt("<div class='nav'><a href='/l'>Bidder Login</a></div>"))

    def test_a_phrase_across_a_feed_boundary_is_still_found(self):
        known = table(["Tender ID", "Title"], [["T-9", "Known"]])
        for phrase in ("Your session has ended", "Please login again", "You have been logged out"):
            for head, tail in (("<div hidden>", "</div>"), ("<script>", "</script>"), ("<p>", "</p>")):
                for split in range(1, len(phrase)):
                    prefix = "<html><body>" + head
                    markup = (prefix + "z" * (CHUNK - split - len(prefix) - 1) + " " + phrase + tail
                              + "<p>No Results</p></body></html>")
                    self.assertEqual(markup.index(phrase), CHUNK - split)
                    self.assertTrue(prompt(markup), (phrase, head, split))
        pager = "Page 1 of 5"
        for split in range(1, len(pager)):
            prefix = "<html><body><div hidden>"
            markup = (prefix + "z" * (CHUNK - split - len(prefix) - 1) + " " + pager + "</div>"
                      + empty_table() + "</body></html>")
            self.assertEqual(markup.index(pager), CHUNK - split)
            self.assertEqual(confirm_empty(capture(markup), capture(known), "T-9").reasons,
                             ("pagination_incomplete",), split)

    def test_second_layer_wording(self):
        phrases = (
            "Your session in the client area has expired. A session will time out after 20 minutes of inactivity.",
            "Session timed-out", "Session expiry: please re-login", "Your session expired.",
            "Session has been expired.", "SessionExpired", "your session is over", "session ended",
            "Session is no longer valid", "Please relogin to continue", "Please logon", "Please log on",
            "Authentication required", "You are not authorised", "Not authorized", "Permission denied",
            "Please sign-in", "Enter Kaptcha", "reCAPTCHA", "Enter the characters shown in the image",
            "An error has occurred", "Bad Request", "404 Page Not Found", "Page not found",
            "Too many requests", "java.lang.NullPointerException", "javax.servlet.ServletException",
            "500 Internal Server Error", "Site under maintenance", "Your session is no longer active", "Closed due to inactivity",
            "Request failed. Please try again.", "Loading...", "An error occurred while processing your request",
            "url=/sso/login", "redirecting to /auth/start", "OAuth consent", "Temporarily unavailable", "Please try again later", "Your account has been locked", "expired session",
            "\u0906\u092a\u0915\u093e \u0938\u0924\u094d\u0930 \u0938\u092e\u093e\u092a\u094d\u0924 \u0939\u094b \u0917\u092f\u093e",
            "\u0906\u092a\u0915\u0947 \u0938\u0924\u094d\u0930 \u0915\u0940 \u0905\u0935\u0927\u093f "
            "\u0938\u092e\u093e\u092a\u094d\u0924 \u0939\u094b \u0917\u0908",
            "\u0915\u0943\u092a\u092f\u093e \u092a\u094d\u0930\u0935\u0947\u0936 \u0915\u0930\u0947\u0902",
        )
        for phrase in phrases:
            self.assertTrue(prompt("<div hidden>" + phrase + "</div>"), phrase)
            self.assertTrue(prompt("<script>var m='" + phrase + "'</script>"), phrase)
        for benign in ("Tender ID", "No Results", "Tender Reference Number", "Closing Date and Time",
                       "Road construction work, Block-II", "Contract awarded", "sessions of the board"):
            self.assertFalse(prompt("<table><tr><th>" + benign + "</th></tr></table>"), benign)

    def test_text_is_normalised_and_every_markup_kind_is_scanned(self):
        for text in ("log\u00adin", "sess\u200bion expired", "\uff4c\uff4f\uff47\uff49\uff4e", "pass\u200dword",
                     "Your session\u2060 has ended"):
            self.assertTrue(prompt("<div hidden>" + text + "</div>"), text)
        for markup in ("<![CDATA[Your session has ended]]>", "<?php session expired ?>",
                       "<!DOCTYPE session expired>", "<!-- You have been logged out -->",
                       "<div title='Please sign in'></div>", "<div data-m='logged out'></div>"):
            self.assertTrue(prompt(markup), markup)

    def test_text_split_by_tags_is_found_in_the_tight_text(self):
        for markup in ("<p>Ses<b>sion</b> expired</p>", "<span>log</span><span>in</span>",
                       "<p>pass<i>word</i></p>", "<p>Please re<b>-login</b></p>"):
            self.assertTrue(prompt(markup), markup)

    def test_unclosed_links_keep_their_text_scannable(self):
        for markup in ("<p><a href='/x'/>You have been logged out</p><a href='/h'/>Home",
                       "<a href='/x'>You have been logged out",
                       "<p>Please <a href='/l'/>Login</p><a href='/h'/>Home",
                       "<div hidden>x</div><div hidden><a href=/x>You have been logged out</div>"):
            with self.subTest(markup):
                scan = _scan(markup, lambda: None)
                self.assertTrue(any(word in scan.text_all.lower() for word in ("logged out", "login")))
                self.assertTrue(prompt(markup))

    def test_the_deadline_is_reached_at_exactly_the_budget(self):
        ticks = iter([0] + [BUDGET_NS] * 50)
        self.assertEqual(read_listing(capture(GOOD), clock_ns=lambda: next(ticks)),
                         Verdict("unknown", ("timeout",)))
        ticks = iter([0] + [BUDGET_NS - 1] * 5000)
        self.assertEqual(read_listing(capture(GOOD), clock_ns=lambda: next(ticks)).coverage, "rows")

    def test_a_phrase_across_a_regex_window_edge_is_found(self):
        phrase = "Your session has ended"

        def build(pad):
            return "<p>No Results</p><!--" + "x" * pad + " " + phrase + "-->"
        for offset in range(1, len(phrase)):
            pad = CHUNK - 40
            for _ in range(2):  # place the phrase so the 64 KiB window edge cuts it at `offset`
                where = _scan(build(pad), lambda: None).text_all.index(phrase)
                pad += CHUNK - offset - where
            text = _scan(build(pad), lambda: None).text_all
            self.assertEqual(text.index(phrase), CHUNK - offset)
            self.assertEqual(read_listing(capture(build(pad))).reasons, ("access_prompt",), offset)

    def test_words_need_boundaries(self):
        for text in ("Road designing works", "design in town", "catalogin", "bypassing", "decoder"):
            outcome = read_listing(capture("<p>No Results</p><p>" + text + "</p>"))
            self.assertEqual(outcome.reasons, ("empty_unproven",), text)

    def test_input_names_must_be_access_fields(self):
        for markup in ("<input name=tenderCode>", "<input id=tender_code>", "<input name=keyword>"):
            self.assertEqual(read_listing(capture("<p>No Results</p>" + markup)).reasons,
                             ("empty_unproven",), markup)
        for markup in ("<input name=captcha_code>", "<input name=mobile>", "<input name=mobileNo>",
                       "<input id=OTP>", "<input name=userName>", "<input name=txt_login>",
                       "<input name=PWD>", "<input type=tel name=x>"):
            outcome = read_listing(capture("<p>No Results</p>" + markup))
            self.assertIn(outcome.reasons, (("access_prompt",), ("captcha_prompt",), ("login_form",)), markup)

    def test_more_access_phrasings(self):
        phrases = ("You have been logged out", "Session terminated", "Your session is no longer valid",
                   "Please re-authenticate", "Please reauthenticate", "403 Forbidden", "Access restricted",
                   "\u0932\u0949\u0917\u093f\u0928", "\u0932\u0949\u0917 \u0907\u0928",
                   "\u0938\u0924\u094d\u0930 \u0938\u092e\u093e\u092a\u094d\u0924",
                   "\u092a\u093e\u0938\u0935\u0930\u094d\u0921", "\u0915\u0948\u092a\u094d\u091a\u093e")
        for phrase in phrases:
            outcome = read_listing(capture("<p>No Results</p><script>var m='" + phrase + "'</script>"))
            self.assertEqual(outcome.reasons, ("access_prompt",), phrase)

    def test_replay_is_byte_identical_and_writes_nothing(self):
        item = capture(LOGIN)
        first = repr(read_listing(item)).encode()
        self.assertEqual(first, repr(read_listing(item)).encode())
        self.assertEqual(item, capture(LOGIN))  # input frozen and unchanged


if __name__ == "__main__":
    unittest.main()
