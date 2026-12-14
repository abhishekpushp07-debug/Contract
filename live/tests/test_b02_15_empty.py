"""B02.15: zero results need the official marker, page 1 of 1 with no next page, and a control
capture that returns the known record. The caller supplies bytes, never proof strings."""
from hashlib import sha256
import unittest

from live.listing import Capture, confirm_empty, read_listing
from _b02_3_support import Verdict, arm_tripwire, disarm_tripwire, page, table, tripwire_is_armed

MARKER = "<html><body><p>No Results</p></body></html>"
CONTROL = "PWD/2026-27/001"
CONTROL_PAGE = table(["Tender ID", "Tender Reference Number", "Title"],
                     [["T-9", CONTROL, "Known record"], ["T-10", "PWD/2026-27/002", "Another"]])


def setUpModule():
    arm_tripwire()


def tearDownModule():
    disarm_tripwire()


def cap(markup, number=1, tenant="delta", route="active", status=200):
    return Capture("src", tenant, route, status, page(markup), page=number)


def confirm(markup=MARKER, control=CONTROL_PAGE, reference=CONTROL, **over):
    return confirm_empty(cap(markup, **over), cap(control), reference)


class EmptyTests(unittest.TestCase):
    def test_tripwire_is_armed(self):
        self.assertTrue(tripwire_is_armed())

    def test_fixed_input_exact_result_and_binding(self):
        outcome = confirm()
        self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows),
                         ("empty_confirmed", ("official_marker", "pagination_complete", "control_passed"), ()))
        self.assertEqual((outcome.source_key, outcome.tenant, outcome.route),
                         ("src", "delta", "active"))
        self.assertEqual(outcome.body_sha256, sha256(MARKER.encode()).hexdigest())
        self.assertEqual(confirm(MARKER.replace("<body>", "<body>Page 1 of 1")).coverage, "empty_confirmed")
        by_reference = confirm(control=table(["Tender Reference Number", "Title"], [[CONTROL, "t"]]))
        self.assertEqual(by_reference.coverage, "empty_confirmed")

    def test_read_listing_never_confirms_empty(self):
        outcome = read_listing(cap(MARKER))
        self.assertEqual(outcome, read_listing(cap(MARKER)))
        self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", ("empty_unproven",)))
        self.assertEqual(outcome.body_sha256, sha256(MARKER.encode()).hexdigest())

    def test_pagination_must_be_exactly_page_one_of_one(self):
        nxt = "<a rel='next' href='list?p=2' data-page='2'>Next</a>"
        cases = {
            "page 3": dict(number=3),
            "page 2": dict(number=2),
            "next link": dict(markup=MARKER.replace("</body>", nxt + "</body>")),
            "1 of 2": dict(markup=MARKER.replace("<body>", "<body>Page 1 of 2")),
            "3 of 3 printed": dict(markup=MARKER.replace("<body>", "<body>Page 3 of 3")),
            "1/4 printed": dict(markup=MARKER.replace("<body>", "<body>Page 1/4")),
        }
        for name, over in cases.items():
            with self.subTest(name):
                outcome = confirm(**over)
                self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()))
                self.assertIn("pagination_incomplete", outcome.reasons)
        beyond = confirm(MARKER.replace("<body>", "<body>Page 1 of 1"), number=2)
        self.assertEqual(beyond.reasons, ("page_beyond_total",))
        self.assertEqual(read_listing(cap(MARKER.replace("<body>", "<body>Page 3 of 2"), number=3)).reasons,
                         ("page_beyond_total",))

    def test_any_printed_pager_beyond_one_page_refuses_empty(self):
        for text in ("1 - 10 of 57", "Showing 1 to 10 of 57 entries", "Page: 1 / 5", "Pg 1 of 5",
                     "Page No. 1 of 5", "Page 1 of 2", "page1of3", "Showing 1 of 2"):
            with self.subTest(text):
                outcome = confirm(MARKER.replace("<body>", "<body><div>" + text + "</div>"))
                self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", ("pagination_incomplete",)))
        for text in ("Page 1 of 1", "Pg 1/1", "Showing 0 of 0 entries", "Page No. 1 of 1"):
            outcome = confirm(MARKER.replace("<body>", "<body><div>" + text + "</div>"))
            self.assertEqual(outcome.coverage, "empty_confirmed", text)

    def test_hindi_pager_forms_refuse_empty(self):
        page_word = "\u092a\u0943\u0937\u094d\u0920"
        of_word = "\u0915\u093e"
        for text in (f"{page_word} 1 / 5", f"{page_word} 2 {of_word} 5", f"{page_word} 1 {of_word} 3",
                     f"{page_word}: 3 / 9", f"{page_word} 1/2"):
            outcome = confirm(MARKER.replace("<body>", "<body><div>" + text + "</div>"))
            self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", ("pagination_incomplete",)), text)
        for text in (f"{page_word} 1 / 1", f"{page_word} 1 {of_word} 1"):
            outcome = confirm(MARKER.replace("<body>", "<body><div>" + text + "</div>"))
            self.assertEqual(outcome.coverage, "empty_confirmed", text)
        beyond = confirm(MARKER.replace("<body>", f"<body>{page_word} 2 {of_word} 1"), number=2)
        self.assertEqual(beyond.reasons, ("page_beyond_total",))

    def test_any_next_page_control_refuses_empty_even_hidden_or_without_rel(self):
        controls = (
            "<a href='list?x=1'>Next</a>", "<a href='#'>  next </a>", "<a href='#'>\u203a</a>",
            "<a href='#'>\u00bb</a>", "<a href='#'>\u0905\u0917\u0932\u093e</a>", "<span>Next</span>",
            "<li><a href='#'><span>Next</span></a></li>", "<button>\u203a</button>",
            "<a href='/list?page=2'>2</a>", "<a href='/list?PageNo=2'>2</a>",
            "<a href=\"javascript:__doPostBack('pager','Page$Next')\">x</a>",
            "<a href='#' onclick=\"go('next')\">x</a>", "<a class='pager-next' href='#'>x</a>",
            "<input type=submit value=Next>", "<a hidden href='?p=2'>Next</a>",
            "<div style='display:none'><a href='#' id='lnk_next'>x</a></div>",
            "<a rel='next' href='?p=2'>x</a>", "<a data-next='1'>x</a>",
        )
        for control in controls:
            with self.subTest(control):
                outcome = confirm(MARKER.replace("</body>", control + "</body>"))
                self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()))
                self.assertIn(outcome.reasons[0], ("pagination_incomplete", "access_prompt", "unreadable"))
        for control in ("<a href='/help'>Next steps</a>", "<div class='context nextgen'>x</div>",
                        "<a href='/contact'>Contact</a>"):
            self.assertEqual(confirm(MARKER.replace("</body>", control + "</body>")).coverage,
                             "empty_confirmed", control)
        plain = confirm(MARKER.replace("</body>", "<a href='?p=2'>Next</a></body>"))
        self.assertEqual(plain.reasons, ("pagination_incomplete",))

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
        self.assertEqual(confirm(MARKER.replace("<body>", "<form><input type=password></form>")).reasons,
                         ("login_form",))
        self.assertEqual(confirm(MARKER.replace("<body>", "<script>'Session expired'</script>")).reasons,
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
