"""B03.19 guards: blank, odd-digit, unknown-month, out-of-range and bad 12-hour dates stay unresolved."""
import unittest

import _b03_4_support as support

support.arm()

from live.fields import moment, site  # noqa: E402  (imported after the tripwire)


SOURCE, TENDER = support.SOURCE, support.TENDER
# (printed text, declared order) -> (state, reason, rule, local IST, UTC)
READINGS = (
    (("", None), ("unknown", None, "blank.v1", None, None)),
    (("-", None), ("unknown", None, "blank.v1", None, None)),
    (("NA", "dmy"), ("unknown", None, "blank.v1", None, None)),
    (("03-Apr-२०२६ 17:00", None), ("unresolved", "mixed_digits", "date.v1", None, None)),
    (("०३-Apr-२०२६ १७:००", None), ("resolved", None, "date.named.v1", "2026-04-03T17:00", "2026-04-03T11:30:00Z")),
    (("①3-Apr-2026", None), ("unresolved", "digit_form", "date.v1", None, None)),
    (("03 Foo 2026 17:00", None), ("unresolved", "unrecognized", "date.named.v1", None, None)),
    (("Foo 3, 2026", None), ("unresolved", "unrecognized", "date.named.v1", None, None)),
    (("31-Dec-1999 17:00", None), ("unresolved", "out_of_range", "date.named.v1", None, None)),
    (("01-Jan-2100", None), ("unresolved", "out_of_range", "date.named.v1", None, None)),
    (("03/04/1999 17:00", "dmy"), ("unresolved", "out_of_range", "date.dmy.v1", None, None)),
    (("01-Jan-2000 00:00", None), ("resolved", None, "date.named.v1", "2000-01-01T00:00", "1999-12-31T18:30:00Z")),
    (("31-Dec-2099 23:59", None), ("resolved", None, "date.named.v1", "2099-12-31T23:59", "2099-12-31T18:29:00Z")),
    (("03-Apr-2026 13:00 PM", None), ("unresolved", "invalid_time", "date.named.v1", None, None)),
    (("03-Apr-2026 00:30 AM", None), ("unresolved", "invalid_time", "date.named.v1", None, None)),
    (("03-Apr-2026 12:00 AM", None), ("resolved", None, "date.named.v1", "2026-04-03T00:00", "2026-04-02T18:30:00Z")),
    (("03-Apr-2026 01:00 AM", None), ("resolved", None, "date.named.v1", "2026-04-03T01:00", "2026-04-02T19:30:00Z")),
    (("03-Apr-2026 12:30 PM", None), ("resolved", None, "date.named.v1", "2026-04-03T12:30", "2026-04-03T07:00:00Z")),
    (("03-Apr-2026 11:59 PM", None), ("resolved", None, "date.named.v1", "2026-04-03T23:59", "2026-04-03T18:29:00Z")))
CLOSING = support.cell("closing", "20-Apr-2026 05:00 PM", page=1, label="Bid Submission End Date", locator="#closing")
GUARDED = ("03-Apr-२०२६ 17:00", "03 Foo 2026 17:00", "31-Dec-1999 17:00", "20-Apr-2026 13:00 PM")
CAPTURES = [support.capture("closing-v1", CLOSING)] + [
    support.capture(f"closing-v{n}", dict(CLOSING, text=text)) for n, text in enumerate(GUARDED, 2)]


class DateGuards(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_each_guard_gives_its_exact_reading_and_no_deadline(self):
        for (text, dates), expected in READINGS:
            with self.subTest(text=text):
                reading = moment(text, dates)
                self.assertEqual((reading.state, reading.reason, reading.rule, reading.local, reading.utc), expected)
        book = support.book()
        book.record(CAPTURES[0])
        self.assertEqual(site(book.current(SOURCE, TENDER)), dict(deadline="2026-04-20T17:00", timeZone="IST"))
        for item in CAPTURES[1:]:
            with self.subTest(text=item["cells"][0]["text"]):
                book.record(item)
                closing = book.current(SOURCE, TENDER)["closing"]
                self.assertEqual((closing.state, closing.local, closing.utc), ("unresolved", None, None))
                self.assertEqual(closing.sources[0].text, item["cells"][0]["text"])
                self.assertEqual(site(book.current(SOURCE, TENDER)), {})

    def test_a_guarded_closing_swapped_for_a_clear_one_under_its_version_is_rejected(self):
        book = support.book()
        for item in CAPTURES:
            book.record(item)
        swapped = dict(CAPTURES[-1], cells=[dict(CLOSING, text="20-Apr-2026 01:00 PM")])
        support.assert_rejected(self, book, "Version reused for different content", lambda: book.record(swapped))
        self.assertEqual(site(book.current(SOURCE, TENDER)), {})

    def test_replay_writes_nothing_and_a_fresh_book_gives_equal_bytes(self):
        book = support.book()
        for item in CAPTURES:
            book.record(item)
        _, first = support.assert_replayed(self, book, CAPTURES)
        fresh = support.book()
        for item in CAPTURES:
            fresh.record(item)
        self.assertEqual(fresh.encode(), first)


if __name__ == "__main__":
    unittest.main()
