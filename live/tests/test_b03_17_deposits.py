"""B03.17: a tender fee never fills an absent estimate, and a blank EMD is not an exemption."""
import unittest

import _b03_4_support as support

support.arm()

from live.fields import Field, Source, site  # noqa: E402  (imported after the tripwire)


SOURCE, TENDER = support.SOURCE, support.TENDER
V1 = support.version("fees-v1")
FEE = support.cell("tender_fee", "₹1,180", page=1, label="Tender Fee in ₹", locator="#tender-fee")
PROCESSING = support.cell("processing_fee", "Rs. 590/-", page=1, label="Processing Fee in ₹",
                          locator="#processing-fee")
EXEMPT = support.cell("emd", "Nil (exempted)", page=1, label="EMD Amount in ₹", locator="#emd")
FEES = support.capture("fees-v1", FEE, PROCESSING, EXEMPT)  # no estimate is printed


def source(item, rule="amount.v1"):
    return Source(SOURCE, V1, 1, item["locator"], item["label"], item["text"], None, rule)


EXPECTED = {
    "tender_fee": Field("tender_fee", "amount", None, 118_000, "INR", None, None, (source(FEE),)),
    "processing_fee": Field("processing_fee", "amount", None, 59_000, "INR", None, None, (source(PROCESSING),)),
    "emd": Field("emd", "exempt", None, None, None, None, None, (source(EXEMPT, "exempt.v1"),))}
# The EMD cells printed for one tender -> (state, reason, paise)
DEPOSITS = ((["Nil (exempted)"], ("exempt", None, None)), (["Exempted"], ("exempt", None, None)),
            (["EMD exemption"], ("exempt", None, None)), (["छूट"], ("exempt", None, None)),
            (["Exempted", "-"], ("exempt", None, None)),
            ([""], ("unknown", None, None)), (["-"], ("unknown", None, None)), (["NA"], ("unknown", None, None)),
            (["0"], ("unresolved", "zero", None)), (["Nil"], ("unresolved", "zero", None)),
            (["₹ 0.00"], ("unresolved", "zero", None)),
            (["Exempted for MSEs"], ("unresolved", "qualified_exemption", None)),
            (["₹25,000", "Rs. 30,000/-"], ("unresolved", "conflict", None)),
            (["₹25,000", "Exempted"], ("unresolved", "conflict", None)),
            (["₹25,000", "₹2,5,000"], ("unresolved", "grouping", None)),
            (["₹25,000", "25,000/-"], ("amount", None, 2_500_000)))


class FeesAndDeposits(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_fees_stay_apart_from_the_estimate_and_deposit_states_stay_distinct(self):
        book = support.book()
        self.assertEqual(book.record(FEES), support.receipt("fees-v1"))
        current = book.current(SOURCE, TENDER)
        self.assertEqual(current, EXPECTED)
        self.assertNotIn("estimate", current)
        self.assertEqual(site(current), {})  # no estimate and no EMD figure for the site
        for n, (printed, expected) in enumerate(DEPOSITS):
            with self.subTest(printed=printed):
                tender = f"2026_PWD_1300{n:02}_1"
                cells = [support.cell("emd", text, page=1, label="EMD Amount in ₹", locator=f"#emd-{i}")
                         for i, text in enumerate(printed)]
                book.record(support.capture(f"emd-{n}", *cells, tender=tender))
                field = book.current(SOURCE, tender)["emd"]
                self.assertEqual((field.state, field.reason, field.paise), expected)
                self.assertEqual([s.text for s in field.sources], printed)
                self.assertEqual(site(book.current(SOURCE, tender)),
                                 {"emd": 25_000} if expected[0] == "amount" else {})

    def test_a_fee_labelled_cell_recorded_as_the_estimate_is_rejected(self):
        book = support.book()
        book.record(FEES)
        borrowed = support.capture("fees-v2", dict(FEE, field="estimate"), PROCESSING, EXEMPT)
        support.assert_rejected(self, book, "Label names tender_fee, not estimate", lambda: book.record(borrowed))
        self.assertEqual(book.current(SOURCE, TENDER), EXPECTED)

    def test_replay_writes_nothing_and_a_fresh_book_gives_equal_bytes(self):
        book = support.book()
        book.record(FEES)
        _, first = support.assert_replayed(self, book, [FEES, dict(FEES, cells=FEES["cells"][::-1])])
        fresh = support.book()
        fresh.record(FEES)
        self.assertEqual(fresh.encode(), first)


if __name__ == "__main__":
    unittest.main()
