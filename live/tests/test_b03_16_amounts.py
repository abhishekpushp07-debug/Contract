"""B03.16: ₹1,25,000 and ₹1.25 lakh agree in paise, and both printed expressions stay available."""
from decimal import Decimal
import unittest

import _b03_4_support as support

support.arm()

from live.fields import Field, Source, amount  # noqa: E402  (imported after the tripwire)


SOURCE, TENDER = support.SOURCE, support.TENDER
V1 = support.version("estimate-v1")
TABLE = support.cell("estimate", "₹1,25,000", page=1, label="Tender Value in ₹",
                     locator="table#details tr:nth-child(6) td:nth-child(2)")
NOTICE = support.cell("estimate", "₹1.25 lakh", page=3, locator="nit.pdf#page=3", span=[412, 422])
CAPTURE = support.capture("estimate-v1", TABLE, NOTICE)
ESTIMATE = Field("estimate", "amount", None, 12_500_000, "INR", None, None, (
    Source(SOURCE, V1, 1, TABLE["locator"], "Tender Value in ₹", "₹1,25,000", None, "amount.v1"),
    Source(SOURCE, V1, 3, "nit.pdf#page=3", None, "₹1.25 lakh", (412, 422), "amount.v1")))
# (printed text, printed label, paise)
READ = (("₹1,25,000", None, 12_500_000), ("₹1.25 lakh", None, 12_500_000),
        ("Rs. 1,25,000/-", None, 12_500_000), ("INR 125,000", None, 12_500_000),
        ("₹ १,२५,०००", None, 12_500_000), ("1.25 लाख", "Estimated Cost in ₹", 12_500_000),
        ("1,25,000", "EMD Amount (Rs.)", 12_500_000), ("Rs 1.25 Lacs", None, 12_500_000),
        ("₹1.25 lakhs", None, 12_500_000), ("Rs. 2.5 Cr.", None, 2_500_000_000),
        ("₹2 करोड़", None, 2_000_000_000), ("INR 0.75 crore", None, 750_000_000),
        ("₹12,50,000.50", None, 125_000_050), ("₨ 5,000", None, 500_000))
# (printed text, printed label, reason): refused, never guessed
REFUSED = (("₹1,2,5,000", None, "grouping"), ("₹1.25.000", None, "grouping"),
           ("₹12,5000", None, "grouping"), ("-₹1,25,000", None, "negative"),
           ("₹ −1,25,000", None, "negative"), ("1,25,000", None, "no_currency"),
           ("1.25 lakh", "Estimated Cost", "no_currency"),
           ("1.25", "Estimated Cost (Rs. in lakhs)", "unit_in_label"),
           ("₹1.234567891 lakh", None, "fraction_of_paisa"), ("₹1२5,000", None, "mixed_digits"),
           ("₹ ①", None, "digit_form"), ("₹ ²", None, "digit_form"), ("₹１,２５,０００", None, "digit_form"),
           ("₹00012", None, "leading_zero"), ("₹01,25,000", None, "leading_zero"),
           ("USD 1,25,000", None, "unrecognized"),
           ("Rs. 1,25,000/- (Rupees one lakh twenty five thousand only)", None, "unrecognized"))


class IndianAmounts(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_grouping_and_units_agree_in_paise_and_keep_both_expressions(self):
        book = support.book()
        self.assertEqual(book.record(CAPTURE), support.receipt("estimate-v1"))
        self.assertEqual(book.current(SOURCE, TENDER), {"estimate": ESTIMATE})
        self.assertEqual(ESTIMATE.rupees, Decimal("125000.00"))
        self.assertEqual([write[:5] for write in book.writes if write[0] != "profile"], [
            ("version", SOURCE, TENDER, V1), ("field", SOURCE, TENDER, V1, "estimate")])
        for text, label, paise in READ:
            with self.subTest(text=text):
                reading = amount(text, label)
                self.assertEqual((reading.state, reading.paise, reading.currency), ("amount", paise, "INR"))
        for text, label, reason in REFUSED:
            with self.subTest(text=text):
                reading = amount(text, label)
                self.assertEqual((reading.state, reading.reason, reading.paise), ("unresolved", reason, None))
        # A field that needs no currency reads the figure and leaves the currency unknown.
        self.assertEqual((amount("1,25,000", currency=False).paise, amount("1,25,000", currency=False).currency),
                         (12_500_000, None))

    def test_regrouped_figure_under_the_same_version_is_rejected(self):
        book = support.book()
        book.record(CAPTURE)
        forged = support.capture("estimate-v1", dict(TABLE, text="₹1,2,5,000"), NOTICE)
        support.assert_rejected(self, book, "Version reused for different content", lambda: book.record(forged))
        self.assertEqual(book.current(SOURCE, TENDER), {"estimate": ESTIMATE})

    def test_replay_writes_nothing_and_a_fresh_book_gives_equal_bytes(self):
        book = support.book()
        book.record(CAPTURE)
        _, first = support.assert_replayed(self, book, [CAPTURE, CAPTURE])
        fresh = support.book()
        fresh.record(CAPTURE)
        self.assertEqual(fresh.encode(), first)


if __name__ == "__main__":
    unittest.main()
