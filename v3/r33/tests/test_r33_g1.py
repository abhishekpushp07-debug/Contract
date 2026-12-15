"""R33 group 1 (OCR routing): A, B and A-prime runs on synthetic packets and scans."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ocr import match
from v3.r33 import fixtures as F
from v3.r33 import routing as R
from v3.r33.core import Ledger, digest

FIELDS = [F.PRICING_FIELD, F.EMD_FIELD]
ALL_PAGES = {1, 2, 3, 4}


def classes(specs):
    sha, pages, samples = F.read_packet(specs)
    return [R.classify_page(p, samples) for p in pages]


def packet_classes(**options):
    sha, pages, samples = F.packet(**options)
    return sha, [R.classify_page(p, samples) for p in pages]


class TestR33_01(unittest.TestCase):
    """R33.01 A searchable heading above scanned clauses leaves the page mixed, not text."""

    def original(self):
        return classes([F.notice_page(), F.conditions_page()])

    def test_a_original(self):
        notice, conditions = self.original()
        self.assertEqual((notice["class"], notice["reader_status"], notice["image_lines"]), ("text", "mixed", 0))
        self.assertEqual((conditions["class"], conditions["visible_spans"], conditions["image_lines"]), ("image", 0, 3))
        self.assertEqual(conditions["uncovered"][0], [68.0, 669.0, 498.0, 683.0])

    def test_b_changed(self):
        base = self.original()
        notice, conditions = classes([F.notice_page(), F.conditions_page("Conditions of Contract")])
        self.assertEqual((conditions["class"], conditions["visible_spans"]), ("mixed", 1))
        self.assertEqual(conditions["uncovered"], base[1]["uncovered"])  # every scanned clause still marked
        self.assertEqual(len(conditions["uncovered"]), 3)
        self.assertEqual(digest(notice), digest(base[0]))

    def test_a_replay(self):
        first = self.original()
        classes([F.notice_page(), F.conditions_page("Conditions of Contract")])
        again = self.original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual([c["class"] for c in again], ["text", "image"])


class TestR33_02(unittest.TestCase):
    """R33.02 Only the scanned pricing page is queued for local OCR in a searchable packet."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "queue.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def run_original(self):
        sha, cls = packet_classes()
        return cls, R.select_ocr(sha, cls, FIELDS, ALL_PAGES, self.ledger)

    def test_a_original(self):
        cls, got = self.run_original()
        self.assertEqual([c["class"] for c in cls], ["text", "text", "text", "text"])
        self.assertEqual((got["queue"], got["pages"], got["readable"]), ([], [], ["rate_table", "emd"]))
        self.assertEqual(self.ledger.rows(), [])

    def test_b_changed(self):
        base, _ = self.run_original()
        sha, cls = packet_classes(scan_pricing=True)
        got = R.select_ocr(sha, cls, FIELDS, ALL_PAGES, self.ledger)
        self.assertEqual(got["pages"], [3])
        self.assertEqual(got["queue"], [{"field": "rate_table", "page": 3, "region": [68.0, 513.0, 386.0, 623.0]}])
        self.assertEqual((got["readable"], got["full_file"]), (["emd"], False))
        self.assertEqual([digest(c) for i, c in enumerate(cls) if i != 2],
                         [digest(c) for i, c in enumerate(base) if i != 2])
        self.assertEqual(len(self.ledger.rows()), 1)
        refused = R.select_ocr(sha, cls, FIELDS, {1, 2, 4})
        self.assertEqual((refused["queue"], refused["held"][0]["reason"]), ([], "ocr_not_permitted"))

    def test_a_replay(self):
        _, first = self.run_original()
        sha, cls = packet_classes(scan_pricing=True)
        R.select_ocr(sha, cls, FIELDS, ALL_PAGES, self.ledger)
        R.select_ocr(sha, cls, FIELDS, ALL_PAGES, self.ledger)  # repeated changed run adds nothing
        _, again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(self.ledger.rows()), 1)


class TestR33_03(unittest.TestCase):
    """R33.03 A sideways scan tilted three degrees yields upright lines aligned with their amounts."""

    def test_a_original(self):
        got = R.orient(F.rotated_words(90), F.ROT_CENTRE)
        self.assertEqual((got["quarter_turn"], got["skew"], got["status"]), (90, 0.0, "upright"))
        self.assertEqual(got["lines"], F.upright_lines())
        self.assertEqual([(a["text"], a["line"]) for a in got["amounts"]],
                         [("₹450.00", 0), ("₹62.50", 1), ("₹5,200.00", 2)])

    def test_b_changed(self):
        sibling = digest(R.orient(F.rotated_words(0), F.ROT_CENTRE))
        got = R.orient(F.rotated_words(93), F.ROT_CENTRE)
        self.assertEqual((got["angle"], got["quarter_turn"], got["skew"], got["status"]), (93.0, 90, 3.0, "upright"))
        self.assertEqual(got["lines"], F.upright_lines())
        self.assertEqual([(a["text"], a["line"], a["aligned"]) for a in got["amounts"]],
                         [("₹450.00", 0, True), ("₹62.50", 1, True), ("₹5,200.00", 2, True)])
        self.assertEqual(got["amounts"][0]["inverse"], {"rotate_degrees": 93.0, "centre": [300.0, 200.0]})
        self.assertEqual(R.orient(F.rotated_words(100), F.ROT_CENTRE)["status"], "review")
        self.assertEqual(digest(R.orient(F.rotated_words(0), F.ROT_CENTRE)), sibling)
        turn = R._turn  # contrast: undo only the quarter turn and the residual 3 degrees split 3 lines into 12
        with mock.patch.object(R, "_turn", lambda p, a, c: turn(p, round(a / 90) * 90, c)):
            self.assertEqual(len(R.orient(F.rotated_words(93), F.ROT_CENTRE)["lines"]), 12)

    def test_a_replay(self):
        first = R.orient(F.rotated_words(90), F.ROT_CENTRE)
        R.orient(F.rotated_words(93), F.ROT_CENTRE)
        again = R.orient(F.rotated_words(90), F.ROT_CENTRE)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["amounts"]), 3)


class TestR33_04(unittest.TestCase):
    """R33.04 A bilingual clause keeps its Hindi condition alongside the English term."""

    def test_a_original(self):
        got = R.read_clause([F.glyphs(F.HINDI_CONDITION)], "hi-IN")
        self.assertEqual((got["model"], got["english"], got["unreadable"]), ("hi", [], 0))
        self.assertEqual(got["lines"][0]["text"], F.HINDI_CONDITION)

    def test_b_changed(self):
        base = R.read_clause([F.glyphs(F.HINDI_CONDITION)], "hi-IN")
        sibling = digest(R.read_clause([F.glyphs(F.SIBLING_CLAUSE)], "hi-IN"))
        got = R.read_clause([F.glyphs(F.HINDI_WITH_TERM)], "hi-IN")
        self.assertEqual((got["model"], got["scripts"]), ("hi+en", ["Devanagari", "Latin"]))
        self.assertEqual(got["lines"][0]["text"], F.HINDI_WITH_TERM)
        self.assertEqual((got["hindi"], got["english"], got["unreadable"]), (base["hindi"], ["RCC"], 0))
        self.assertEqual(digest(R.read_clause([F.glyphs(F.SIBLING_CLAUSE)], "hi-IN")), sibling)
        hi_only = [match.transcribe(w, ["Devanagari"], "V1")["raw"] for w in F.glyphs(F.HINDI_WITH_TERM)]
        self.assertEqual(hi_only[2], "\ufffd" * 3)  # contrast: a Hindi-only model reads RCC as replacement chars
        self.assertEqual(hi_only[:2] + hi_only[3:], base["hindi"])

    def test_a_replay(self):
        first = R.read_clause([F.glyphs(F.HINDI_CONDITION)], "hi-IN")
        R.read_clause([F.glyphs(F.HINDI_WITH_TERM)], "hi-IN")
        again = R.read_clause([F.glyphs(F.HINDI_CONDITION)], "hi-IN")
        self.assertEqual(digest(again), digest(first))


class TestR33_05(unittest.TestCase):
    """R33.05 Page or CPU caps leave the unprocessed pages explicitly pending."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "pages.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_original(self):
        got = R.dispatch(F.FILE_ID, F.PAGE_COSTS, 4, 600, ledger=self.ledger)
        self.assertEqual((got["done"], got["pending"], got["reason"]), ([1, 2, 3, 4], [], None))
        self.assertEqual((got["cpu_ms"], got["per_worker"]), (450, {1: 220, 2: 230}))
        self.assertEqual(len(self.ledger.rows()), 4)

    def test_b_changed(self):
        R.dispatch("syn-r33-annex", {1: 50}, 4, 600, ledger=self.ledger)
        sibling = self.ledger.rows()
        got = R.dispatch(F.FILE_ID, F.PAGE_COSTS, 4, 400, ledger=self.ledger)
        self.assertEqual((got["done"], got["pending"], got["reason"]), ([1, 2, 3], [4], "cpu_budget"))
        self.assertEqual(got["pages"], {"1": "done", "2": "done", "3": "done", "4": "pending"})
        self.assertEqual(got["cpu_ms"], 300)
        capped = R.dispatch(F.FILE_ID, F.PAGE_COSTS, 2, 600)
        self.assertEqual((capped["pending"], capped["reason"]), ([3, 4], "page_limit"))
        self.assertEqual(self.ledger.rows()[:1], sibling)
        self.assertEqual(len(self.ledger.rows()), 4)

    def test_a_replay(self):
        first = R.dispatch(F.FILE_ID, F.PAGE_COSTS, 4, 600, ledger=self.ledger)
        R.dispatch(F.FILE_ID, F.PAGE_COSTS, 4, 400)
        again = R.dispatch(F.FILE_ID, F.PAGE_COSTS, 4, 600, ledger=self.ledger)
        self.assertEqual(again["digest"], first["digest"])
        self.assertEqual(len(self.ledger.rows()), 4)


class TestGroupR33_1(unittest.TestCase):
    """R33-1 A searchable text page never triggers full-file OCR; replay is unchanged."""

    def scenario(self, ledger):
        sha, cls = packet_classes(scan_pricing=True)
        chosen = R.select_ocr(sha, cls, FIELDS, ALL_PAGES, ledger)
        costs = {p: F.PAGE_COSTS[p] for p in chosen["pages"]}
        run = R.dispatch(sha, costs, 4, 600, ledger=ledger)
        upright = R.orient(F.rotated_words(0), F.ROT_CENTRE)
        script = R.read_clause([F.glyphs(line) for line in F.RATES], "hi-IN")
        return {"classes": [c["class"] for c in cls], "pages": chosen["pages"], "dispatched": run["done"],
                "pending": run["pending"], "turn": upright["quarter_turn"], "model": script["model"]}

    def test_group_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "routing.jsonl")
            first = self.scenario(ledger)
            self.assertEqual(first["classes"], ["text", "text", "image", "text"])
            self.assertEqual((first["pages"], first["dispatched"], first["pending"]), ([3], [3], []))
            self.assertEqual((first["turn"], first["model"]), (0, "en"))
            rows = ledger.rows()
            self.assertEqual(sorted(r["kind"] for r in rows), ["ocr_page", "ocr_queue"])
            self.assertTrue(all(r["key"].endswith(":3") or ":3:" in r["key"] for r in rows))
            again = self.scenario(ledger)
            diff = {k: (first[k], again[k]) for k in first if first[k] != again[k]}
            record = Path(tmp) / "r33-1-review.json"
            record.write_text(f'{{"check": "R33-1", "diff": {len(diff)}, "reviewer": "pending"}}', encoding="utf-8")
            self.assertEqual(diff, {})
            self.assertEqual(ledger.rows(), rows)


if __name__ == "__main__":
    unittest.main()
