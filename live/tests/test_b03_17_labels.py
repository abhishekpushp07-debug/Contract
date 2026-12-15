"""B03.17: a label naming any fee or charge, or several money roles, never feeds the estimate or EMD."""
import unittest

import _b03_4_support as support

support.arm()

from live.fields import MONEY, Field, Source, site  # noqa: E402  (imported after the tripwire)


SOURCE = support.SOURCE
# (label, field it may feed, printed text, paise): each on its own tender
ACCEPTED = (("Fee (Rs.)", "tender_fee", "Rs 500", 50_000),
            ("Application Fee", "tender_fee", "Rs 500", 50_000),
            ("Document Fee", "tender_fee", "₹1,180", 118_000),
            ("Processing Charges", "processing_fee", "Rs. 590/-", 59_000),
            ("निविदा शुल्क", "tender_fee", "₹ १,०००", 100_000))
SINGLE = tuple((label, field, f"Label names {own}, not {field}") for label, own, _, _ in ACCEPTED
               for field in ("estimate", "emd"))
SEVERAL = tuple((label, field, "Label names several roles: emd/tender_fee")
                for label in ("Tender Fee / EMD", "Bid Security / Fee") for field in MONEY)


def tender(n):
    return f"2026_PWD_1400{n:02}_1"


def accepted(n):
    label, field, text, _ = ACCEPTED[n]
    return support.capture(f"label-{n}", support.cell(field, text, page=1, label=label, locator="#fee"),
                           tender=tender(n))


def recorded():
    book = support.book()
    for n in range(len(ACCEPTED)):
        book.record(accepted(n))
    return book


class FeeLabels(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_fee_labels_feed_only_their_own_fee(self):
        book = recorded()
        for n, (label, field, text, paise) in enumerate(ACCEPTED):
            with self.subTest(label=label):
                self.assertEqual(book.current(SOURCE, tender(n)), {field: Field(
                    field, "amount", None, paise, "INR", None, None,
                    (Source(SOURCE, support.version(f"label-{n}"), 1, "#fee", label, text, None, "amount.v1"),))})
                self.assertEqual(site(book.current(SOURCE, tender(n))), {})

    def test_the_review_repros_are_rejected_without_a_change(self):
        book = recorded()
        for name, field, label in (("repro-1", "estimate", "Fee (Rs.)"), ("repro-2", "estimate", "Application Fee"),
                                   ("repro-3", "emd", "Tender Fee / EMD")):
            with self.subTest(label=label):
                repro = support.capture(name, support.cell(field, "Rs 500", label=label, locator="#value"))
                support.assert_rejected(self, book, "Label names", lambda: book.record(repro))
                self.assertEqual(book.current(SOURCE, support.TENDER), {})

    def test_each_variant_is_rejected_for_every_other_money_field_without_a_change(self):
        book = recorded()
        for n, (label, field, pattern) in enumerate(SINGLE + SEVERAL):
            with self.subTest(label=label, field=field):
                mutation = support.capture(f"mutation-{n}", support.cell(field, "Rs 500", label=label, locator="#x"),
                                           tender=tender(0))
                support.assert_rejected(self, book, pattern, lambda: book.record(mutation))
                self.assertEqual(site(book.current(SOURCE, tender(0))), {})

    def test_replay_writes_nothing_and_rejected_variants_stay_rejected(self):
        book = recorded()
        writes, first = support.assert_replayed(self, book, [accepted(n) for n in range(len(ACCEPTED))])
        for label, field, pattern in SINGLE + SEVERAL:
            with self.subTest(label=label, field=field):
                again = support.capture("mutation", support.cell(field, "Rs 500", label=label, locator="#x"))
                support.assert_rejected(self, book, pattern, lambda: book.record(again))
        self.assertEqual((book.writes, book.encode()), (writes, first))
        self.assertEqual(recorded().encode(), first)


if __name__ == "__main__":
    unittest.main()
