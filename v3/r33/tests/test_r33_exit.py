"""R33 exit (offline stand-in): a permitted scan and a workbook verified against their originals."""
import tempfile
import unittest
from pathlib import Path

from v3.r33 import cards as K
from v3.r33 import characters as C
from v3.r33 import fixtures as F
from v3.r33 import routing as R
from v3.r33 import schedule as B
from v3.r33 import sheets as S
from v3.r33.core import Ledger


def card(blend=None, drop_ref=False):
    saved = F.amount_scan(blend=blend)
    fields = K.scan_fields(F.recognise(saved))
    blob = F.estimate_summary()
    book = S.read(blob)
    estimate = B.boq_estimates(book, "Summary")[0]
    cell = {"workbook": book["sha256"], "sheet": "Summary", "sheet_id": 1, "cell": estimate["citation"]["cell"]}
    fields.append({"name": "estimate_lot_1", "kind": "amount", "value": estimate["amount"], "ref": cell, "status": "ok"})
    if drop_ref:
        fields.append({"name": "pre_bid", "kind": "date", "value": "2026-11-20", "ref": None, "status": "ok"})
    return fields, {saved["page_image"]["hash"]: saved}, {book["sha256"]: blob}


class TestExitR33(unittest.TestCase):
    """R33-exit Every card amount and date reopens at an exact page crop or cell; others are suppressed."""

    def test_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "review.jsonl")
            first = K.verify_card(*card(), ledger=ledger)
            self.assertEqual({k: v["value"] for k, v in first["shown"].items()},
                             {"emd": "25000", "closing_date": "2026-11-30", "estimate_lot_1": "1250000.00"})
            self.assertEqual((first["shown"]["emd"]["ref"]["page"], first["shown"]["estimate_lot_1"]["ref"]["cell"]), (1, "C2"))
            self.assertEqual((first["suppressed"], ledger.rows()), ([], []))
            # The closing date also agrees with the searchable text layer at the same clause.
            self.assertTrue(C.compare_dates(F.text_dates()[0], F.image_dates()[0])["publish"])
            # A scan page outside the permitted OCR pages is held, never read.
            sha, pages, samples = F.packet(scan_pricing=True)
            held = R.select_ocr(sha, [R.classify_page(p, samples) for p in pages], [F.PRICING_FIELD], {1, 2, 4})
            self.assertEqual((held["queue"], held["held"][0]["reason"]), ([], "ocr_not_permitted"))
            # Rollback: an uncertain digit or a missing reference suppresses only that field.
            rolled = K.verify_card(*card(blend=F.BLUR_ZERO, drop_ref=True), ledger=ledger)
            self.assertEqual(sorted(rolled["shown"]), ["closing_date", "estimate_lot_1"])
            self.assertEqual(rolled["suppressed"], [{"name": "emd", "reason": "doubtful_glyph"},
                                                    {"name": "pre_bid", "reason": "no_exact_reference"}])
            self.assertEqual([(r["page"], r["field"]) for r in rolled["review"]], [(1, "emd")])
            rows = ledger.rows()
            self.assertEqual(len(rows), 1)
            # A tampered workbook value no longer matches its cell and is suppressed.
            fields, scans, books = card()
            fields[-1]["value"] = "1260000.00"
            self.assertEqual(K.verify_card(fields, scans, books)["suppressed"], [{"name": "estimate_lot_1", "reason": "cell_mismatch"}])
            again = K.verify_card(*card(), ledger=ledger)
            self.assertEqual(again["digest"], first["digest"])
            K.verify_card(*card(blend=F.BLUR_ZERO, drop_ref=True), ledger=ledger)
            self.assertEqual(ledger.rows(), rows)


if __name__ == "__main__":
    unittest.main()
