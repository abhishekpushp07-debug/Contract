"""R32 group 4 (digital extraction): A, B and A-prime runs on synthetic text PDFs."""
import unittest

from v3.r32 import fixtures as F
from v3.r32 import pages as P
from v3.r32.core import digest

THREE = ("Readable page one text", "Readable page two text", "Readable page three text")
COLUMN_ORDER = [("Left column line one", 1), ("Left column line two", 1), ("Left column line three", 1),
                ("Right column line one", 2), ("Right column line two", 2), ("Right column line three", 2)]


class TestR32_16(unittest.TestCase):
    """R32.16 An unreadable middle page keeps the surrounding pages' text on their own indices."""

    def run_original(self, middle=THREE[1]):
        return P.read_pages(F.plain_text_pages(THREE[0], middle, THREE[2]))

    def test_a_original(self):
        pages = self.run_original()
        self.assertEqual([(p["index"], p["text"]) for p in pages], list(zip((1, 2, 3), THREE)))

    def test_b_changed(self):
        base = self.run_original()
        pages = self.run_original(middle=None)  # middle page's font cannot be read
        self.assertEqual([p["index"] for p in pages], [1, 2, 3])
        middle = pages[1]
        self.assertEqual((middle["status"], middle["text"], middle["error"]), ("failed", None, "unreadable_font"))
        self.assertEqual(middle["reasons"], ["unreadable_page"])
        # Siblings: the first and last pages are exactly as before.
        self.assertEqual([pages[0], pages[2]], [base[0], base[2]])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(middle=None)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR32_17(unittest.TestCase):
    """R32.17 A two-column page reads column by column and keeps each passage's coordinates."""

    def run_original(self, interleave=False):
        return P.read_pages(F.two_column_pages(interleave))

    def test_a_original(self):
        page = self.run_original()[0]
        self.assertEqual([(p["text"], p["column"]) for p in page["passages"]], COLUMN_ORDER)
        self.assertEqual(page["passages"][3]["box"], [330.0, 698.0, 456.0, 708.0])
        self.assertTrue(page["text"].startswith("Left column line one\nLeft column line two"))

    def test_b_changed(self):
        base = self.run_original()
        self.assertNotEqual(F.two_column_pages(True), F.two_column_pages(False))  # stream order differs
        pages = self.run_original(interleave=True)
        self.assertEqual([(p["text"], p["column"]) for p in pages[0]["passages"]], COLUMN_ORDER)
        self.assertEqual([p["box"][:2] for p in pages[0]["passages"]],
                         [[60.0, 698.0], [60.0, 684.0], [60.0, 670.0],
                          [330.0, 698.0], [330.0, 684.0], [330.0, 670.0]])
        self.assertEqual(pages[0]["passages"], base[0]["passages"])
        self.assertEqual(pages[0]["text"], base[0]["text"])
        self.assertEqual(pages[0]["text"].index("Right column line one"),
                         base[0]["text"].index("Right column line one"))
        # Sibling: the one-column annex page is unchanged.
        self.assertEqual(pages[1], base[1])
        self.assertEqual({p["column"] for p in pages[1]["passages"]}, {1})

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(interleave=True)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR32_18(unittest.TestCase):
    """R32.18 A repeated footer is set aside while a one-off clause near the bottom stays as text."""

    def run_original(self, in_footer=False):
        return P.read_pages(F.footer_pages(in_footer))

    def test_a_original(self):
        pages = self.run_original()
        self.assertEqual([p["repeated"] for p in pages], [[F.FOOTER]] * 3)
        self.assertTrue(all(F.FOOTER not in p["text"] for p in pages))
        clause = [x for x in pages[1]["passages"] if x["text"] == F.LIABILITY][0]
        self.assertEqual(clause["band"], "body")

    def test_b_changed(self):
        base = self.run_original()
        pages = self.run_original(in_footer=True)  # clause moved into the footer band
        clause = [x for x in pages[1]["passages"] if x["text"] == F.LIABILITY][0]
        self.assertEqual(clause["band"], "footer")
        self.assertEqual(clause["box"][1], 42.0)
        self.assertIn(F.LIABILITY, pages[1]["text"])
        self.assertEqual(pages[1]["repeated"], [F.FOOTER])
        self.assertTrue(all(F.FOOTER not in p["text"] for p in pages))
        # Siblings: pages one and three are identical to the original run.
        self.assertEqual([pages[0], pages[2]], [base[0], base[2]])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(in_footer=True)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR32_19(unittest.TestCase):
    """R32.19 Corrupt characters or an almost empty text layer send that page alone to review."""

    def run_original(self, middle=THREE[1]):
        pages = P.read_pages(F.plain_text_pages(THREE[0], middle, THREE[2]))
        return pages, P.review_queue(pages)

    def test_a_original(self):
        pages, queue = self.run_original()
        self.assertEqual(queue, [])
        self.assertEqual([p["quality"]["replacement"] for p in pages], [0, 0, 0])

    def test_b_changed(self):
        base, _ = self.run_original()
        pages, queue = self.run_original(middle="                ")  # whitespace text layer
        self.assertEqual(queue, [dict(index=2, reasons=["sparse_text"])])
        self.assertEqual((pages[1]["text"], pages[1]["quality"]["visible"]), (None, 0))
        corrupt, queue2 = self.run_original(middle=b"\x12\x12\x12")  # three unmapped glyphs
        self.assertEqual(queue2, [dict(index=2, reasons=["corrupt_characters"])])
        self.assertEqual(corrupt[1]["quality"]["replacement"], 3)
        # Siblings: pages one and three stay out of review with unchanged records.
        self.assertEqual([pages[0], pages[2]], [base[0], base[2]])
        self.assertEqual([corrupt[0], corrupt[2]], [base[0], base[2]])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(middle="                ")
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR32_20(unittest.TestCase):
    """R32.20 Printed page five keeps its label after two unnumbered covers are prepended."""

    def run_original(self, covers=0):
        return P.read_pages(F.numbered_pages(covers))

    def test_a_original(self):
        pages = self.run_original()
        five = P.by_label(pages, "5")
        self.assertEqual((five["index"], five["label"], five["printed_label"]), (5, "5", "5"))
        self.assertEqual(five["text"], "Clause body on printed page 5")

    def test_b_changed(self):
        base = P.by_label(self.run_original(), "5")
        pages = self.run_original(covers=2)
        five = P.by_label(pages, "5")
        self.assertEqual((five["index"], five["label"], five["printed_label"]), (7, "5", "5"))
        self.assertEqual([(p["index"], p["label"], p["printed_label"]) for p in pages[:2]],
                         [(1, None, None), (2, None, None)])
        self.assertEqual([p["label"] for p in pages[2:]], ["1", "2", "3", "4", "5", "6"])
        # Sibling: apart from the physical index, printed page five's record is unchanged.
        self.assertEqual({k: v for k, v in five.items() if k != "index"},
                         {k: v for k, v in base.items() if k != "index"})

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(covers=2)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR32_4(unittest.TestCase):
    """R32-4 A broken text layer sends pages to review instead of producing invented text."""

    def scenario(self):
        body = F.plain_text_pages("Readable opening page", b"\x12\x12\x12\x12", "          ",
                                  None, "Readable closing page")
        pages = P.read_pages(body)
        return pages, P.review_queue(pages)

    def test_group_check(self):
        pages, queue = self.scenario()
        self.assertEqual(queue, [dict(index=2, reasons=["corrupt_characters"]),
                                 dict(index=3, reasons=["sparse_text"]),
                                 dict(index=4, reasons=["unreadable_page"])])
        self.assertEqual([p["text"] for p in pages],
                         ["Readable opening page", None, None, None, "Readable closing page"])
        self.assertTrue(all(p["passages"] == [] for p in pages[1:4]))
        again, queue2 = self.scenario()
        self.assertEqual(digest(again), digest(pages))
        self.assertEqual(queue2, queue)


if __name__ == "__main__":
    unittest.main()
