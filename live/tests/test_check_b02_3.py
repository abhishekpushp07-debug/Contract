"""Group check B02-3: a 200 login page or expired session is a failed observation and cannot
prove zero results, even when pagination and the known-record control look perfect."""
import unittest

from live.listing import Capture, confirm_empty, read_listing
from _b02_3_support import arm_tripwire, disarm_tripwire, page, table, tripwire_is_armed

CONTROL = "PWD/2026-27/001"
CONTROL_PAGE = table(["Tender ID", "Title"], [[CONTROL, "Known record"]])
MARKER = "<p>No Tenders Found</p>"
FAILED_200_PAGES = {
    "login form": "<form action='/login'><input type='password' name='p'></form>",
    "login form plus marker": "<form><input type=password></form>" + MARKER,
    "captcha": "<div class='captcha'>Enter the code</div>",
    "captcha plus marker": "<img id='captchaImage' src='c.png'>" + MARKER,
    "expired session": "<p>Your session has expired. Please log in again.</p>",
    "expired plus marker": "<p>Session timed out</p>" + MARKER,
    "sign in required": "<p>Sign in required</p>",
    "app shell": "<div id='root'></div><script src='/bundle.js'></script>",
    "blank": "",
    "maintenance plus marker": "<p>Site under maintenance</p>" + MARKER,
    "marker beside stale table": MARKER + table(["Tender ID", "Title"], [["A/1", "Old"]]),
    "header-only table": table(["Tender ID", "Title"], []),
}


def setUpModule():
    arm_tripwire()


def tearDownModule():
    disarm_tripwire()


def cap(markup, status=200):
    wrapped = "<html><body>" + markup + "</body></html>"
    return Capture("src", "t", "active", status, page(wrapped))


def read(markup, status=200):
    """Full caller proofs: the best possible control and a single page."""
    return confirm_empty(cap(markup, status), cap(CONTROL_PAGE), CONTROL)


class GroupCheckTests(unittest.TestCase):
    def test_tripwire_is_armed(self):
        self.assertTrue(tripwire_is_armed())

    def test_baseline_is_the_only_way_to_confirm_empty(self):
        self.assertEqual(read(MARKER).coverage, "empty_confirmed")
        self.assertEqual(read_listing(cap(MARKER)).coverage, "unknown")  # the marker alone proves nothing

    def test_no_failed_observation_proves_zero_results(self):
        for name, markup in FAILED_200_PAGES.items():
            with self.subTest(name):
                outcome = read(markup)
                self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()))
                self.assertTrue(outcome.reasons)

    def test_failures_carry_distinct_reason_codes(self):
        reasons = {name: read(FAILED_200_PAGES[name]).reasons
                   for name in ("login form", "captcha", "expired session", "app shell")}
        self.assertEqual(reasons, {"login form": ("login_form",), "captcha": ("captcha_prompt",),
                                   "expired session": ("session_expired",),
                                   "app shell": ("empty_shell",)})

    def test_non_200_never_confirms_even_with_marker(self):
        for status in (201, 204, 301, 401, 403, 404, 429, 500, 503):
            self.assertEqual(read(MARKER, status=status).coverage, "unknown", status)

    def test_a_login_page_never_yields_rows_either(self):
        mixed = "<form><input type='password'></form>" + table(["Tender ID", "Title"], [["A/1", "T"]])
        self.assertEqual(read(mixed).coverage, "unknown")

    def test_replay_of_every_failure_is_byte_identical(self):
        for markup in FAILED_200_PAGES.values():
            self.assertEqual(repr(read(markup)).encode(), repr(read(markup)).encode())
            self.assertNotEqual(read_listing(cap(markup)).coverage, "empty_confirmed")


if __name__ == "__main__":
    unittest.main()
