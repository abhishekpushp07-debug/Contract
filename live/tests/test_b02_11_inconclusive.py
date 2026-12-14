"""B02.11: login pages, empty shells and expired sessions leave coverage unknown."""
import unittest

from live.listing import Capture, Outcome, read_listing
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

    def test_replay_is_byte_identical_and_writes_nothing(self):
        item = capture(LOGIN)
        first = repr(read_listing(item)).encode()
        self.assertEqual(first, repr(read_listing(item)).encode())
        self.assertEqual(item, capture(LOGIN))  # input frozen and unchanged


if __name__ == "__main__":
    unittest.main()
