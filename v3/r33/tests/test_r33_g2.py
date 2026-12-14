"""R33 group 2 (character reliability): A, B and A-prime runs on synthetic scans and tokens."""
from hashlib import sha256
import tempfile
import unittest
from pathlib import Path

from ocr import reopen
from v3.r33 import characters as C
from v3.r33 import fixtures as F
from v3.r33.core import Ledger, Rejected, digest


def words(transcript):
    return [w for region in transcript["pages"][0]["regions"] for w in region["words"]]


class TestR33_06(unittest.TestCase):
    """R33.06 A doubtful zero keeps its page, word and glyph boxes, crop and engine score."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "glyphs.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_original(self):
        t = F.recognise(F.amount_scan())
        self.assertEqual(C.doubtful(t, self.ledger), [])
        self.assertEqual(words(t)[1]["raw"], "₹25,000")
        self.assertEqual(self.ledger.rows(), [])

    def test_b_changed(self):
        base = words(F.recognise(F.amount_scan()))
        saved = F.amount_scan(blend=F.BLUR_ZERO)
        t = F.recognise(saved)
        got = C.doubtful(t, self.ledger)
        self.assertEqual(len(got), 1)
        item = got[0]
        self.assertEqual((item["page"], item["token"], item["reading"], item["score"]), (1, "₹25,0�0", "O", 0.914593))
        self.assertEqual((item["word_box"], item["glyph_box"]), ([72, 16, 170, 32], [142, 16, 156, 32]))
        self.assertEqual([a["text"] for a in item["alternatives"]], ["O", "0"])
        word = words(t)[1]
        self.assertEqual(sha256(reopen(saved, word["locator"])).hexdigest(), item["crop_sha256"])
        sibling = words(t)
        for i in (0, 2, 3, 4):  # EMD label and the deadline words are untouched
            self.assertEqual((sibling[i]["raw"], sibling[i]["locator"]["crop_sha256"]),
                             (base[i]["raw"], base[i]["locator"]["crop_sha256"]))
        self.assertEqual(len(self.ledger.rows()), 1)

    def test_a_replay(self):
        first = C.doubtful(F.recognise(F.amount_scan()), self.ledger)
        changed = F.recognise(F.amount_scan(blend=F.BLUR_ZERO))
        C.doubtful(changed, self.ledger)
        C.doubtful(changed, self.ledger)
        again = C.doubtful(F.recognise(F.amount_scan()), self.ledger)
        self.assertEqual((digest(again), digest(first)), (digest([]), digest([])))
        self.assertEqual(len(self.ledger.rows()), 1)


class TestR33_07(unittest.TestCase):
    """R33.07 The numeral १२३ maps to 123 while its source digits stay visible."""

    def test_a_original(self):
        got = C.digits("१२३")
        self.assertEqual((got["source"], got["digits"], got["status"]), ("१२३", "123", "mapped"))
        self.assertEqual(got["map"], [["१", 1], ["२", 2], ["३", 3]])

    def test_b_changed(self):
        sibling = digest(C.digits("१२३"))
        got = C.digits("1२3")
        self.assertEqual((got["source"], got["digits"]), ("1२3", "123"))
        self.assertEqual((got["status"], got["reason"], got["scripts"]), ("review", "mixed_digit_scripts", ["ASCII", "Devanagari"]))
        self.assertEqual(digest(C.digits("१२३")), sibling)
        with self.assertRaises(Rejected) as refused:
            C.digits("1२O")
        self.assertEqual(refused.exception.reason, "not_a_numeral")

    def test_a_replay(self):
        first = C.digits("१२३")
        C.digits("1२3")
        self.assertEqual(digest(C.digits("१२३")), digest(first))


class TestR33_08(unittest.TestCase):
    """R33.08 An amount keeps its rupee symbol, decimal point and Indian comma grouping."""

    def test_a_original(self):
        got = C.amount("₹1,25,000.50")
        self.assertEqual((got["symbol"], got["decimal"], got["scale"], got["grouping"]), ("₹", "125000.50", 2, "indian"))
        self.assertEqual(got["punctuation"], [[2, ","], [5, ","], [9, "."]])
        self.assertTrue(got["agrees_with_values"])

    def test_b_changed(self):
        sibling = digest(C.amount("₹4,610.00"))
        got = C.amount("₹12,5000.50")
        self.assertEqual((got["status"], got["reason"], got["decimal"]), ("review", "grouping_mismatch", None))
        self.assertEqual((got["token"], got["symbol"], got["punctuation"]), ("₹12,5000.50", "₹", [[3, ","], [8, "."]]))
        self.assertEqual(digest(C.amount("₹4,610.00")), sibling)

    def test_a_replay(self):
        first = C.amount("₹1,25,000.50")
        C.amount("₹12,5000.50")
        self.assertEqual(digest(C.amount("₹1,25,000.50")), digest(first))


class TestR33_09(unittest.TestCase):
    """R33.09 Different printed and text-layer closing dates block automatic publication."""

    def test_a_original(self):
        image, _ = F.image_dates()
        text, _ = F.text_dates()
        got = C.compare_dates(text, image)
        self.assertEqual((got["dates"], got["publish"], got["hold"]),
                         ({"text_layer": "2026-11-30", "image": "2026-11-30"}, True, None))
        with self.assertRaises(Rejected) as refused:
            C.compare_dates(text, F.image_dates()[1])
        self.assertEqual(refused.exception.reason, "locator_mismatch")

    def test_b_changed(self):
        image, image_open = F.image_dates()
        base_open = C.compare_dates(F.text_dates()[1], image_open)
        text, text_open = F.text_dates(closing="01/12/2026")
        got = C.compare_dates(text, image)
        self.assertEqual((got["publish"], got["hold"]), (False, "date_conflict"))
        self.assertEqual(got["dates"], {"text_layer": "2026-12-01", "image": "2026-11-30"})
        self.assertEqual((got["sources"]["text_layer"]["box"], got["sources"]["image"]["box"]),
                         ([60.0, 678.0, 120.0, 688.0], [128, 16, 268, 32]))
        sibling = C.compare_dates(text_open, image_open)
        self.assertEqual((sibling["dates"], sibling["publish"], sibling["sources"]["text_layer"]["box"]),
                         (base_open["dates"], True, base_open["sources"]["text_layer"]["box"]))

    def test_a_replay(self):
        first = C.compare_dates(F.text_dates()[0], F.image_dates()[0])
        C.compare_dates(F.text_dates(closing="01/12/2026")[0], F.image_dates()[0])
        again = C.compare_dates(F.text_dates()[0], F.image_dates()[0])
        self.assertEqual(digest(again), digest(first))


class TestR33_10(unittest.TestCase):
    """R33.10 Two wrong characters in 100 checked characters give a two percent error rate."""

    def test_a_original(self):
        self.assertEqual(len(F.EXCERPT), 100)
        got = C.error_rate(F.EXCERPT, F.EXCERPT)
        self.assertEqual((got["errors"], got["characters"], got["percent"]), (0, 100, "0.00"))

    def test_b_changed(self):
        sibling = digest(C.error_rate(F.HINDI_EXCERPT, F.HINDI_EXCERPT.replace("३०", "३")))
        got = C.error_rate(F.EXCERPT, F.EXCERPT[:19] + F.EXCERPT[21:])
        self.assertEqual((got["errors"], got["characters"], got["rate"], got["percent"]), (2, 100, "0.0200", "2.00"))
        self.assertEqual(C.error_rate("a  b", "a b")["errors"], 0)  # fixed whitespace policy
        self.assertEqual(digest(C.error_rate(F.HINDI_EXCERPT, F.HINDI_EXCERPT.replace("३०", "३"))), sibling)

    def test_a_replay(self):
        first = C.error_rate(F.EXCERPT, F.EXCERPT)
        C.error_rate(F.EXCERPT, F.EXCERPT[:19] + F.EXCERPT[21:])
        self.assertEqual(digest(C.error_rate(F.EXCERPT, F.EXCERPT)), digest(first))


class TestGroupR33_2(unittest.TestCase):
    """R33-2 A zero read as the letter O inside an amount goes to review; the clean scan does not."""

    def scenario(self, line, ledger):
        t = F.recognise(F.amount_scan(line))
        routed = C.amount_review(t, ledger)
        reading = " ".join(w["raw"] for w in words(t)[:2])
        return routed, C.error_rate("EMD ₹25,000", reading), C.doubtful(t)

    def test_group_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "amounts.jsonl")
            clean, clean_cer, _ = self.scenario("EMD ₹25,000", ledger)
            self.assertEqual((clean["review"], clean["amounts"][0]["decimal"], clean_cer["errors"]), ([], "25000", 0))
            confused, cer, unsure = self.scenario("EMD ₹25,O00", ledger)
            self.assertEqual([(a["token"], a["review"], a["box"]) for a in confused["review"]],
                             [("₹25,O00", "digit_letter_confusion", [72, 16, 170, 32])])
            self.assertEqual((cer["errors"], cer["characters"], cer["percent"], unsure), (1, 11, "9.09", []))
            self.assertEqual(C.amount("₹25,O00")["status"], "review")
            self.assertEqual(C.digits("३०")["digits"], "30")
            closing = C.compare_dates(F.text_dates()[0], F.image_dates()[0])
            self.assertTrue(closing["publish"])
            rows = ledger.rows()
            self.assertEqual([r["kind"] for r in rows], ["amount_review"])
            again, _, _ = self.scenario("EMD ₹25,O00", ledger)
            diff = 0 if again["digest"] == confused["digest"] else 1
            (Path(tmp) / "r33-2-review.json").write_text(f'{{"check": "R33-2", "diff": {diff}}}', encoding="utf-8")
            self.assertEqual(diff, 0)
            self.assertEqual(ledger.rows(), rows)


if __name__ == "__main__":
    unittest.main()
