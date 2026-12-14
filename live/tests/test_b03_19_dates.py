"""B03.19: an ambiguous numeric date with no declared convention stays unresolved and is no deadline."""
import unittest

import _b03_4_support as support

support.arm()

from live.fields import Book, Field, Source, moment, site  # noqa: E402  (imported after the tripwire)


TENDER = support.TENDER
PLAIN, DMY, MDY = "eproc-example-rwd", "eproc-example-pwd", "eproc-example-wrd"
CLOSING = support.cell("closing", "03/04/2026 17:00", page=1, label="Closing Date", locator="#closing")
# (printed text, local IST, UTC, rule) for dates that need no convention
CLEAR = (("15/04/2026 17:00", "2026-04-15T17:00", "2026-04-15T11:30:00Z", "date.unambiguous.v1"),
         ("04/15/2026 05:00 PM", "2026-04-15T17:00", "2026-04-15T11:30:00Z", "date.unambiguous.v1"),
         ("04/04/2026 17:00", "2026-04-04T17:00", "2026-04-04T11:30:00Z", "date.unambiguous.v1"),
         ("03-Apr-2026 05:00 PM", "2026-04-03T17:00", "2026-04-03T11:30:00Z", "date.named.v1"),
         ("April 3, 2026 5:00 p.m.", "2026-04-03T17:00", "2026-04-03T11:30:00Z", "date.named.v1"),
         ("2026-04-03 17:00", "2026-04-03T17:00", "2026-04-03T11:30:00Z", "date.iso.v1"),
         ("3 April 2026", "2026-04-03", None, "date.named.v1"))
# (printed text, declared order, reason)
DOUBTFUL = (("03/04/26 17:00", None, "unrecognized"), ("04/15/2026 17:00", "dmy", "invalid_date"),
            ("31/04/2026 17:00", None, "invalid_date"), ("03/04/2026 17:00 UTC", "dmy", "unrecognized"))


def book():
    result = Book()
    for source, dates in ((PLAIN, None), (DMY, "dmy"), (MDY, "mdy")):
        result.declare(dict(source_id=source, dates=dates))
    return result


def closing(source, name, text=CLOSING["text"]):
    return support.capture(name, dict(CLOSING, text=text), source=source)


CAPTURES = [closing(PLAIN, "plain-v1"), closing(DMY, "dmy-v1"), closing(MDY, "mdy-v1")]


class AmbiguousDates(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_only_a_declared_order_reads_an_ambiguous_date(self):
        fields = book()
        for item in CAPTURES:
            fields.record(item)
        sources = [(Source(item["source_id"], item["version"], 1, "#closing", "Closing Date", "03/04/2026 17:00",
                           None, rule),) for item, rule in zip(CAPTURES, ("date.numeric.v1", "date.dmy.v1", "date.mdy.v1"))]
        self.assertEqual([fields.current(source, TENDER)["closing"] for source in (PLAIN, DMY, MDY)], [
            Field("closing", "unresolved", "ambiguous_date", None, None, None, None, sources[0]),
            Field("closing", "resolved", None, None, None, "2026-04-03T17:00", "2026-04-03T11:30:00Z", sources[1]),
            Field("closing", "resolved", None, None, None, "2026-03-04T17:00", "2026-03-04T11:30:00Z", sources[2])])
        self.assertEqual([site(fields.current(source, TENDER)) for source in (PLAIN, DMY, MDY)], [
            {}, dict(deadline="2026-04-03T17:00", timeZone="IST"), dict(deadline="2026-03-04T17:00", timeZone="IST")])
        for text, local, utc, rule in CLEAR:
            with self.subTest(text=text):
                reading = moment(text)
                self.assertEqual((reading.state, reading.local, reading.utc, reading.rule),
                                 ("resolved", local, utc, rule))
        for text, dates, reason in DOUBTFUL:
            with self.subTest(text=text):
                self.assertEqual((moment(text, dates).state, moment(text, dates).reason), ("unresolved", reason))
        # A later ambiguous closing is no deadline, even after a clear one.
        fields.record(closing(PLAIN, "plain-v2", "15/04/2026 17:00"))
        fields.record(closing(PLAIN, "plain-v3"))
        self.assertEqual([f.local for f in fields.history(PLAIN, TENDER, "closing")],
                         [None, "2026-04-15T17:00", None])
        self.assertEqual(fields.current(PLAIN, TENDER)["closing"].reason, "ambiguous_date")
        self.assertEqual(site(fields.current(PLAIN, TENDER)), {})

    def test_declaring_an_order_after_the_fact_is_rejected(self):
        fields = book()
        fields.record(CAPTURES[0])
        support.assert_rejected(self, fields, "Conflicting profile for source",
                                lambda: fields.declare(dict(source_id=PLAIN, dates="dmy")))
        self.assertEqual(site(fields.current(PLAIN, TENDER)), {})

    def test_replay_writes_nothing_and_a_fresh_book_gives_equal_bytes(self):
        fields = book()
        for item in CAPTURES:
            fields.record(item)
        writes, first = support.assert_replayed(self, fields, CAPTURES)
        fields.declare(dict(source_id=DMY, dates="dmy"))  # the same profile again
        self.assertEqual(fields.writes, writes)
        fresh = book()
        for item in CAPTURES:
            fresh.record(item)
        self.assertEqual(fresh.encode(), first)


if __name__ == "__main__":
    unittest.main()
