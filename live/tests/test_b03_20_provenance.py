"""B03.20: a challenged deadline traces to its exact source version, page and original wording."""
import unittest

import _b03_4_support as support

support.arm()

from live.fields import Source, site  # noqa: E402  (imported after the tripwire)


SOURCE, TENDER = support.SOURCE, support.TENDER
V1, V2 = support.version("notice-v1"), support.version("corrigendum-1")
TABLE = support.cell("closing", "20-Apr-2026 05:00 PM", page=1, label="Bid Submission End Date",
                     locator="table#key-dates tr:nth-child(3) td:nth-child(2)", span=[5120, 5140])
NIT = support.cell("closing", "20/04/2026 17:00", page=2, label="Last date and time of submission",
                   locator="nit.pdf#page=2", span=[1033, 1049])
ESTIMATE = support.cell("estimate", "Rs. 12.5 Lakh", page=2, locator="nit.pdf#page=2", span=[880, 893])
NOTICE = support.capture("notice-v1", TABLE, NIT, ESTIMATE)
EXTENDED = support.cell("closing", "27-Apr-2026 05:00 PM", page=1, label="Revised bid submission end date",
                        locator="table#corrigendum tr:nth-child(2) td:nth-child(3)", span=[2210, 2230])
CORRIGENDUM = support.capture("corrigendum-1", EXTENDED)
TRACE = (Source(SOURCE, V1, 1, TABLE["locator"], TABLE["label"], "20-Apr-2026 05:00 PM", (5120, 5140), "date.named.v1"),
         Source(SOURCE, V1, 2, "nit.pdf#page=2", NIT["label"], "20/04/2026 17:00", (1033, 1049), "date.unambiguous.v1"))


class FieldProvenance(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_a_deadline_traces_to_each_version_page_and_wording(self):
        book = support.book()
        book.record(NOTICE)
        closing = book.current(SOURCE, TENDER)["closing"]
        self.assertEqual((closing.state, closing.local, closing.utc, closing.sources),
                         ("resolved", "2026-04-20T17:00", "2026-04-20T11:30:00Z", TRACE))
        self.assertEqual(book.current(SOURCE, TENDER)["estimate"].sources, (
            Source(SOURCE, V1, 2, "nit.pdf#page=2", None, "Rs. 12.5 Lakh", (880, 893), "amount.v1"),))
        book.record(CORRIGENDUM)
        current = book.current(SOURCE, TENDER)
        self.assertEqual(site(current), dict(deadline="2026-04-27T17:00", timeZone="IST", estimate=1_250_000))
        challenged, = current["closing"].sources
        self.assertEqual((challenged.version, challenged.page, challenged.locator, challenged.text, challenged.span),
                         (V2, 1, EXTENDED["locator"], "27-Apr-2026 05:00 PM", (2210, 2230)))
        self.assertEqual([f.sources for f in book.history(SOURCE, TENDER, "closing")],
                         [TRACE, (Source(SOURCE, V2, 1, EXTENDED["locator"], EXTENDED["label"],
                                         "27-Apr-2026 05:00 PM", (2210, 2230), "date.named.v1"),)])
        # The estimate was not reprinted: it still traces to the notice.
        self.assertEqual(current["estimate"].sources[0].version, V1)

    def test_a_span_that_does_not_fit_the_wording_is_rejected(self):
        book = support.book()
        book.record(NOTICE)
        shifted = support.capture("corrigendum-1", dict(EXTENDED, span=[2210, 2229]))
        support.assert_rejected(self, book, "Span does not fit the printed text", lambda: book.record(shifted))
        self.assertEqual(book.current(SOURCE, TENDER)["closing"].sources, TRACE)

    def test_renormalizing_gives_identical_provenance_without_duplicates(self):
        book = support.book()
        for item in (NOTICE, CORRIGENDUM):
            book.record(item)
        repeated = dict(NOTICE, cells=[ESTIMATE, NIT, TABLE, NIT, dict(TABLE)])
        _, first = support.assert_replayed(self, book, [NOTICE, repeated, CORRIGENDUM])
        fresh = support.book()
        for item in (repeated, CORRIGENDUM):
            fresh.record(item)
        self.assertEqual(fresh.encode(), first)
        self.assertEqual(fresh.history(SOURCE, TENDER, "closing")[0].sources, TRACE)


if __name__ == "__main__":
    unittest.main()
