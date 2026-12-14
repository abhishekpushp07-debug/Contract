"""B03.18: a later submission start leaves the published date and the closing time unchanged."""
import unittest

import _b03_4_support as support

support.arm()

from live.fields import Field, Source, site  # noqa: E402  (imported after the tripwire)


SOURCE, TENDER = support.SOURCE, support.TENDER
V1, V2, V3 = map(support.version, ("dates-v1", "dates-v2", "dates-v3"))
PUBLISHED = support.cell("published", "01-Apr-2026 10:00 AM", page=1, label="Published Date",
                         locator="#published")
START = support.cell("submission_start", "02-Apr-2026 10:00 AM", page=1, label="Bid Submission Start Date",
                     locator="#submission-start")
CLOSING = support.cell("closing", "20-Apr-2026 05:00 PM", page=1, label="Bid Submission End Date",
                       locator="#submission-end")
OPENING = support.cell("opening", "21-Apr-2026 11:00 AM", page=1, label="Bid Opening Date", locator="#opening")
FIRST = support.capture("dates-v1", PUBLISHED, START, CLOSING, OPENING)
# A corrigendum that prints only the new submission start, then a full page carrying it.
MOVED = support.capture("dates-v2", dict(START, text="05-Apr-2026 10:00 AM"))
REPRINTED = support.capture("dates-v3", PUBLISHED, dict(START, text="06-Apr-2026 10:00 AM"), CLOSING, OPENING)


def field(name, item, version, local, utc):
    return Field(name, "resolved", None, None, None, local, utc, (
        Source(SOURCE, version, 1, item["locator"], item["label"], item["text"], None, "date.named.v1"),))


class SubmissionStart(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_a_later_start_moves_neither_the_published_date_nor_the_closing_time(self):
        book = support.book()
        book.record(FIRST)
        first = book.current(SOURCE, TENDER)
        self.assertEqual(first, {
            "published": field("published", PUBLISHED, V1, "2026-04-01T10:00", "2026-04-01T04:30:00Z"),
            "submission_start": field("submission_start", START, V1, "2026-04-02T10:00", "2026-04-02T04:30:00Z"),
            "closing": field("closing", CLOSING, V1, "2026-04-20T17:00", "2026-04-20T11:30:00Z"),
            "opening": field("opening", OPENING, V1, "2026-04-21T11:00", "2026-04-21T05:30:00Z")})
        self.assertEqual(book.record(MOVED), support.receipt("dates-v2"))
        moved = book.current(SOURCE, TENDER)
        self.assertEqual(moved["submission_start"], field("submission_start", MOVED["cells"][0], V2,
                                                          "2026-04-05T10:00", "2026-04-05T04:30:00Z"))
        self.assertEqual({k: v for k, v in moved.items() if k != "submission_start"},
                         {k: v for k, v in first.items() if k != "submission_start"})
        book.record(REPRINTED)
        reprinted = book.current(SOURCE, TENDER)
        self.assertEqual((reprinted["submission_start"].local, reprinted["closing"].sources[0].version),
                         ("2026-04-06T10:00", V3))
        for name in ("published", "closing", "opening"):
            self.assertEqual((reprinted[name].state, reprinted[name].local, reprinted[name].utc),
                             (first[name].state, first[name].local, first[name].utc))
        self.assertEqual(site(reprinted), dict(issued="2026-04-01", deadline="2026-04-20T17:00", timeZone="IST",
                                               submissionStart="2026-04-06T10:00"))
        # A start alone never supplies a published date or a closing time.
        alone = support.book()
        alone.record(support.capture("start-only", START))
        self.assertEqual(list(alone.current(SOURCE, TENDER)), ["submission_start"])
        self.assertEqual(site(alone.current(SOURCE, TENDER)), dict(submissionStart="2026-04-02T10:00"))

    def test_a_start_after_the_closing_time_is_rejected(self):
        book = support.book()
        book.record(FIRST)
        late = support.capture("dates-late", dict(START, text="20-Apr-2026 05:01 PM"))
        support.assert_rejected(self, book, "Submission start after closing", lambda: book.record(late))
        self.assertEqual(book.current(SOURCE, TENDER)["submission_start"].local, "2026-04-02T10:00")

    def test_replay_writes_nothing_and_a_fresh_book_gives_equal_bytes(self):
        book = support.book()
        captures = [FIRST, MOVED, REPRINTED]
        for item in captures:
            book.record(item)
        _, first = support.assert_replayed(self, book, captures)
        fresh = support.book()
        for item in captures:
            fresh.record(item)
        self.assertEqual(fresh.encode(), first)


if __name__ == "__main__":
    unittest.main()
