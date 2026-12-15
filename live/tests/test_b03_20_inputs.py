"""B03.20 inputs: a cell, profile or capture that could not be traced exactly is refused unwritten."""
import unittest

import _b03_4_support as support

support.arm()

from live.fields import Book  # noqa: E402  (imported after the tripwire)


SOURCE, TENDER = support.SOURCE, support.TENDER
VALUE = support.cell("estimate", "₹1,25,000", page=1, label="Tender Value in ₹", locator="#value")
# The most cells and the longest printed text one capture may carry.
FULL = support.capture("full", *(support.cell("estimate", "₹1,25,000", locator=f"#value-{n}") for n in range(256)))
LONG = support.capture("long", support.cell("estimate", "₹" + "1" * 511, page=4))


def capture(**changes):
    return dict(support.capture("mutated", VALUE), **changes)


def cell(**changes):
    return capture(cells=[dict(VALUE, **changes)])


MUTATIONS = (
    ("Unknown field", lambda book: book.record(cell(field="deadline"))),
    ("Printed text must be", lambda book: book.record(cell(text=125000))),
    ("Printed text must be", lambda book: book.record(cell(text="₹" + "1" * 512))),
    ("Invalid page", lambda book: book.record(cell(page=0))),
    ("Invalid page", lambda book: book.record(cell(page=True))),
    ("Invalid page", lambda book: book.record(cell(page="1"))),
    ("A cell needs a page or a locator",
     lambda book: book.record(capture(cells=[dict(field="estimate", text="₹1,25,000")]))),
    ("locator must be a nonempty trimmed string", lambda book: book.record(cell(locator=" #value"))),
    ("locator must be printable text of at most 256", lambda book: book.record(cell(locator="#" * 257))),
    ("Span does not fit the printed text", lambda book: book.record(cell(span=[-1, 8]))),
    ("Unknown date convention", lambda book: book.declare(dict(source_id="eproc-example-rwd", dates="ymd"))),
    ("Unknown date convention", lambda book: book.declare(dict(source_id="eproc-example-rwd", dates="DMY"))),
    ("Undeclared source", lambda book: book.record(capture(source_id="eproc-example-rwd"))),
    ("Expected the capture's SHA-256", lambda book: book.record(capture(version="ABC"))),
    ("Expected the capture's SHA-256", lambda book: book.record(capture(version=support.version("x").upper()))),
    ("Expected the capture's SHA-256", lambda book: book.record(capture(version=support.version("x")[:63]))),
    ("Expected at most 256 cells", lambda book: book.record(dict(FULL, cells=FULL["cells"] + [VALUE]))),
    ("Expected at most 256 cells", lambda book: book.record(capture(cells=(VALUE,)))))


def recorded():
    book = support.book()
    for item in (FULL, LONG):
        book.record(item)
    return book


class Inputs(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_the_limits_themselves_are_accepted(self):
        book = recorded()
        full, long = book.history(SOURCE, TENDER, "estimate")
        self.assertEqual((full.state, full.paise, len(full.sources)), ("amount", 12_500_000, 256))
        self.assertEqual([s.locator for s in full.sources], sorted(f"#value-{n}" for n in range(256)))
        self.assertEqual((long.state, long.reason, len(long.sources[0].text)), ("unresolved", "grouping", 512))
        self.assertEqual((long.sources[0].page, long.sources[0].locator), (4, None))

    def test_each_malformed_input_is_rejected_without_a_change(self):
        book = recorded()
        for n, (pattern, call) in enumerate(MUTATIONS):
            with self.subTest(n=n, pattern=pattern):
                support.assert_rejected(self, book, pattern, lambda: call(book))
        empty = Book()
        support.assert_rejected(self, empty, "Undeclared source", lambda: empty.record(capture()))
        self.assertEqual(empty.writes, ())

    def test_replay_writes_nothing_and_a_fresh_book_gives_equal_bytes(self):
        book = recorded()
        _, first = support.assert_replayed(self, book, [FULL, LONG, dict(FULL, cells=FULL["cells"][::-1])])
        self.assertEqual(recorded().encode(), first)


if __name__ == "__main__":
    unittest.main()
