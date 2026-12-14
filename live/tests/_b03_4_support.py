"""Offline tripwire and synthetic tender cells for the B03-4 field normalization tests.

Arm the tripwire before importing live code. Every source, tender, label, amount and date here
is invented. The wording only imitates common Indian portal and NIT formats.
"""
from hashlib import sha256

from _b03_2_support import arm, prove_tripwire  # noqa: F401  (the same socket tripwire)

SOURCE = "eproc-example-pwd"
TENDER = "2026_PWD_123456_1"


def version(name):
    """A synthetic capture digest: the SHA-256 of a name, never of real bytes."""
    return sha256(name.encode()).hexdigest()


def cell(field, text, **where):
    """One printed value with its label, page, locator and span as the reader found it."""
    return dict(field=field, text=text, **where)


def capture(name, *cells, tender=TENDER, source=SOURCE):
    return dict(source_id=source, version=version(name), tender=tender, cells=list(cells))


def book(dates=None, source=SOURCE):
    from live.fields import Book
    result = Book()
    result.declare(dict(source_id=source, dates=dates))
    return result


def receipt(name, new=True, tender=TENDER, source=SOURCE):
    return dict(source_id=source, tender=tender, version=version(name), new=new)


def assert_rejected(test, book, pattern, call):
    """The call raises ValueError and leaves the writes and the book's bytes as they were."""
    writes, before = book.writes, book.encode()
    with test.assertRaisesRegex(ValueError, pattern):
        call()
    test.assertEqual(book.writes, writes)
    test.assertEqual(book.encode(), before)


def assert_replayed(test, book, captures):
    """Recording the same captures again writes nothing, and a fresh book gives equal bytes."""
    writes, first = book.writes, book.encode()
    test.assertEqual([book.record(item)["new"] for item in captures], [False] * len(captures))
    test.assertEqual(book.writes, writes)
    test.assertEqual(len(set(writes)), len(writes))
    test.assertEqual(book.encode(), first)
    return writes, first
