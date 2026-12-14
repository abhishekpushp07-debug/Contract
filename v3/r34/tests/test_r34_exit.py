"""R34 exit (offline stand-in): every displayed rule reopens at its source or is an explicit unknown."""
import tempfile
import unittest
from pathlib import Path

from tables import build_table
from workbook import inspect_sheets
from v3.r34 import conditions as C
from v3.r34 import display as D
from v3.r34 import fixtures as F
from v3.r34.core import Ledger, digest, fold


def tender():
    """R34 Synthetic replica tender: bidding-document clauses, a scanned page, a summary table and a workbook."""
    work, money, other, scanned = F.experience_doc(), F.turnover_doc(), F.conditions_doc(), F.scanned_doc()
    saved, blob = F.qualification_table(), F.qualification_book()
    book = inspect_sheets(blob)
    reviews = {"2.1": "verified", "2.2": "verified", "3.1": "verified", "4.1": "verified"}
    emd, = C.bid_security(other)
    certificate = C.checklist(other)["mandatory"][1]
    lot1 = [D.shown("exp.definition:2.1", "experience", work.text("2.1"), work.cite("2.1"), verification="verified"),
            D.shown("exp.paths:2.2", "experience", work.text("2.2"), work.cite("2.2"), verification="verified"),
            D.shown("fin.turnover:3.1", "turnover", money.text("3.1"), money.cite("3.1"), verification="verified"),
            D.shown("fin.table:1", "turnover", None, D.table_locator(saved, build_table(saved), 0)),
            D.shown("fin.sheet:Turnover!C4", "turnover", None, D.sheet_locator(book, "Turnover", "C4")),
            D.shown("oth.licence:4.1", "other", other.text("4.1"), other.cite("4.1"), verification="verified"),
            D.shown("oth.emd:4.2", "other", C.waiver_line(emd), emd["source"]),
            D.shown("oth.checklist:4.7", "other", certificate["item"], certificate["source"]),
            D.condition(scanned, "7.1", "other", reviews), D.condition(scanned, "7.2", "other", reviews)]
    for rule in lot1:  # table and workbook rules display their own reopened quote
        if rule["text"] is None and rule["legibility"] == "legible":
            rule["text"] = rule["locator"]["quote"]
    lot2 = [D.shown("fin.turnover:3.4", "turnover", money.text("3.4"), money.cite("3.4"))]
    files = {p.sha: p for p in (work, money, other, scanned)}
    files.update({saved["hash"]: saved, book["sheets"][0]["cells"]["C4"]["evidence"]["sha256"]: blob})
    return {(F.NOTICE, "1"): lot1, (F.NOTICE, "2"): lot2}, files


def audit(cards, files):
    """R34 For each displayed rule: the reopened source text, or the explicit unknown it shows instead."""
    out = []
    for got in cards:
        for section in got["sections"]:
            if section["gap"]:
                out.append((got["lot"], section["key"], "gap", section["gap"]))
            for rule in section["rules"]:
                if rule["text"] is None:
                    out.append((got["lot"], rule["id"], "unknown", rule["warning"], rule["locator"]["page"]))
                    continue
                opened = D.resolve(rule["locator"], files)
                assert fold(rule["locator"]["quote"]) in fold(opened["text"]), rule["id"]
                out.append((got["lot"], rule["id"], "source", rule["warning"]))
    return out


class TestExitR34(unittest.TestCase):
    """R34-exit Experience, turnover and other clauses each lead to a source location or an explicit unknown."""

    def build(self, ledger):
        store, files = tender()
        cards = [D.render({"tender_id": F.NOTICE, "lot_id": lot}, store) for lot in ("1", "2")]
        trail = audit(cards, files)
        ledger.record("review", "R34-exit", {"trail": trail, "reviewer": "pending"})
        return cards, trail

    def test_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "review.jsonl")
            cards, trail = self.build(ledger)
            lot1 = [t for t in trail if t[0] == "1"]
            self.assertEqual([t[1:3] for t in lot1],
                             [("exp.definition:2.1", "source"), ("exp.paths:2.2", "source"),
                              ("fin.turnover:3.1", "source"), ("fin.table:1", "source"),
                              ("fin.sheet:Turnover!C4", "source"), ("oth.licence:4.1", "source"),
                              ("oth.emd:4.2", "source"), ("oth.checklist:4.7", "source"),
                              ("other:7.1", "source"), ("other:7.2", "unknown")])
            self.assertEqual(lot1[-1][3:], ("illegible", 1))
            self.assertEqual([t[3] for t in lot1 if t[1] in ("oth.emd:4.2", "other:7.1")],
                             ["awaiting_verification", "awaiting_verification"])
            self.assertEqual([t for t in trail if t[0] == "2" and t[2] == "gap"],
                             [("2", "experience", "gap", D.GAP), ("2", "other", "gap", D.GAP)])
            for got in cards:
                self.assertEqual((D.check_card(got)["ai"], [s["key"] for s in got["sections"]]),
                                 ({"calls": 0, "spend_ceiling": "0"}, ["experience", "turnover", "other"]))
            again = self.build(ledger)
            self.assertEqual(digest(again), digest((cards, trail)))
            self.assertEqual(len(ledger.rows()), 1)  # replay writes no duplicate review record


if __name__ == "__main__":
    unittest.main()
