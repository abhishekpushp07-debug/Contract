"""B02.11: login pages, empty shells and expired sessions leave coverage unknown."""
import unittest

from live.listing import MAX_BODY, Capture, Outcome, read_listing
from _b02_3_support import arm_tripwire, disarm_tripwire, page, table, tripwire_is_armed


def setUpModule():
    arm_tripwire()


def tearDownModule():
    disarm_tripwire()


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
                self.assertEqual(read_listing(capture(markup)), Outcome("unknown", (reason,), ()))

    def test_non_200_and_garbage_are_unknown(self):
        self.assertEqual(read_listing(capture(GOOD, status=503)).reasons, ("http_status",))
        self.assertEqual(read_listing(Capture("k", "t", "active", 200, b"\xff\xfe<p>")).reasons,
                         ("unreadable",))

    def test_mutation_login_form_over_real_table_is_refused(self):
        # Domain mutation: a good listing gains a password input; it must stop being trusted.
        mutated = GOOD.replace("<table>", "<form><input type='password'></form><table>")
        self.assertEqual(read_listing(capture(mutated)), Outcome("unknown", ("login_form",), ()))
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
                         Outcome("unknown", ("oversize",), ()))

    def test_deadline_uses_the_injected_clock(self):
        ticks = iter(range(0, 10**12, 3_000_000_000))  # 3 s per checkpoint, budget 5 s
        outcome = read_listing(capture(GOOD), clock_ns=lambda: next(ticks))
        self.assertEqual(outcome, Outcome("unknown", ("timeout",), ()))
        self.assertEqual(read_listing(capture(GOOD), clock_ns=lambda: 0).coverage, "rows")

    def test_non_utf8_declarations_are_unsupported(self):
        for head in ("<meta charset='windows-1252'>", "<meta charset=iso-8859-1>",
                     "<meta http-equiv='Content-Type' content='text/html; charset=utf-16'>",
                     "<?xml version='1.0' encoding='latin-1'?>"):
            with self.subTest(head=head):
                outcome = read_listing(capture(head + GOOD))
                self.assertEqual(outcome, Outcome("unknown", ("unsupported_charset",), ()))
        for head in ("<meta charset='UTF-8'>", "<meta charset=utf8>"):
            self.assertEqual(read_listing(capture(head + GOOD)).coverage, "rows")

    def test_replay_is_byte_identical_and_writes_nothing(self):
        item = capture(LOGIN)
        first = repr(read_listing(item)).encode()
        self.assertEqual(first, repr(read_listing(item)).encode())
        self.assertEqual(item, capture(LOGIN))  # input frozen and unchanged


if __name__ == "__main__":
    unittest.main()
