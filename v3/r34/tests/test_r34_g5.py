"""R34 group 5 (contractor display): A, B and A-prime runs on anonymous requirement cards."""
import tempfile
import unittest
from pathlib import Path

from tables import build_table
from workbook import inspect_sheets
from v3.r34 import display as D
from v3.r34 import fixtures as F
from v3.r34.core import Ledger, Rejected, digest

TOPIC = "trusts and societies"


def public_rules(turnover=True):
    """R34 Displayed rules for lot 1 of the synthetic replica tender, each with a typed PDF locator."""
    work, money, other = F.experience_doc(), F.turnover_doc(), F.conditions_doc()
    rules = [D.shown("exp.paths:2.2", "experience", work.text("2.2"), work.cite("2.2"))]
    if turnover:
        rules.append(D.shown("fin.turnover:3.1", "turnover", money.text("3.1"), money.cite("3.1")))
    rules.append(D.shown("oth.licence:4.1", "other", other.text("4.1"), other.cite("4.1")))
    return rules


def locators():
    money, saved, blob = F.turnover_doc(), F.qualification_table(), F.qualification_book()
    span = money.cite("3.1", "₹2 crore")
    row = D.table_locator(saved, build_table(saved), 0)
    cell = D.sheet_locator(inspect_sheets(blob), "Turnover", "C4")
    return [span, row, cell], {money.sha: money, saved["hash"]: saved, cell["file"]: blob}


class TestR34_21(unittest.TestCase):
    """R34.21 The three fixed sections are all kept; one with no matching clause shows an explicit gap."""

    def test_a_original(self):
        got = D.card(F.NOTICE, "1", public_rules())
        self.assertEqual([(s["key"], s["title"], len(s["rules"]), s["gap"]) for s in got["sections"]],
                         [("experience", "Experience", 1, None), ("turnover", "Turnover", 1, None),
                          ("other", "Other conditions", 1, None)])

    def test_b_changed(self):
        base = D.card(F.NOTICE, "1", public_rules())
        got = D.card(F.NOTICE, "1", public_rules(turnover=False))
        self.assertEqual([s["key"] for s in got["sections"]], ["experience", "turnover", "other"])
        self.assertEqual((got["sections"][1]["rules"], got["sections"][1]["gap"]), ([], D.GAP))
        self.assertEqual([digest(got["sections"][i]) for i in (0, 2)], [digest(base["sections"][i]) for i in (0, 2)])
        with self.assertRaises(Rejected) as refused:
            D.card(F.NOTICE, "1", [dict(public_rules()[0], criterion="misc")])
        self.assertEqual(refused.exception.reason, "unknown_category")

    def test_a_replay(self):
        first = D.card(F.NOTICE, "1", public_rules())
        D.card(F.NOTICE, "1", public_rules(turnover=False))
        self.assertEqual(digest(D.card(F.NOTICE, "1", public_rules())), digest(first))


class TestR34_22(unittest.TestCase):
    """R34.22 Each displayed rule reopens the exact passage, table row or workbook cell it cites."""

    def test_a_original(self):
        found, files = locators()
        got = [D.resolve(loc, files) for loc in found]
        self.assertEqual((got[0]["clause"], got[0]["page"]), ("3.1", 1))
        self.assertIn("₹2 crore", got[0]["text"])
        self.assertEqual(got[1], {"page": 1, "row": 1, "text": "1 | Average annual turnover | ₹2 crore"})
        self.assertEqual(got[2], {"sheet": "Turnover", "cell": "C4", "text": "2.00"})

    def test_b_changed(self):
        found, files = locators()
        siblings = [digest(D.resolve(loc, files)) for loc in found[:2]]
        moved = dict(found[2], sheet="Experience")  # same address, different sheet
        with self.assertRaises(Rejected) as refused:
            D.resolve(moved, files)
        self.assertEqual((refused.exception.reason, refused.exception.detail["found"]), ("quote_mismatch", "50.00"))
        self.assertEqual([digest(D.resolve(loc, files)) for loc in found[:2]], siblings)  # other locators unaffected
        newer = F.qualification_book(turnover="2.50")
        with self.assertRaises(Rejected) as stale:
            D.resolve(found[2], {D.sheet_locator(inspect_sheets(newer), "Turnover", "C4")["file"]: newer})
        self.assertEqual(stale.exception.reason, "version_unavailable")

    def test_a_replay(self):
        found, files = locators()
        first = [D.resolve(loc, files) for loc in found]
        again_found, again_files = locators()
        self.assertEqual((digest(again_found), digest([D.resolve(loc, again_files) for loc in again_found])),
                         (digest(found), digest(first)))


class TestR34_23(unittest.TestCase):
    """R34.23 Trust and society eligibility follows the later clarification, dated from its printed order."""

    def run_original(self, record=F.CLARIFICATION_RECORD):
        return D.governing(F.invitation_doc(), [(F.clarification_doc(), record)], TOPIC)

    def test_a_original(self):
        got = self.run_original()
        self.assertEqual((got["state"], got["text"], got["warnings"], got["invitation_date"]),
                         ("governed_by_clarification", "registered trusts and societies are eligible to bid.", [],
                          "2026-03-02"))
        rule = got["governing"]
        self.assertEqual((rule["document"], rule["date"], rule["citation"]["clause"], rule["date_citation"]["quote"]),
                         ("BRLPS-clarification-2", "2026-03-20", "1.2", "Date of order: 20.03.2026"))
        self.assertEqual(got["base"]["clause"], "2.4")

    def test_b_changed(self):
        base = self.run_original()
        got = self.run_original(dict(F.CLARIFICATION_RECORD, date="2026-03-02"))  # invitation date substituted
        self.assertEqual((got["governing"]["date"], got["warnings"]), ("2026-03-20", ["register_date_mismatch"]))
        self.assertEqual(got["governing"]["date_citation"], base["governing"]["date_citation"])
        self.assertEqual((got["base"], got["invitation_date"]), (base["base"], base["invitation_date"]))  # sibling
        invitation = F.invitation_doc()
        printed = D.governing(invitation, [(F.clarification_doc("02.03.2026"), F.CLARIFICATION_RECORD)], TOPIC)
        self.assertEqual((printed["state"], printed["reason"], printed["text"]),
                         ("withheld", "clarification_not_after_invitation", None))
        self.assertEqual([c["clause"] for c in printed["official"]], ["2.4", "1.2"])  # rollback to references

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(dict(F.CLARIFICATION_RECORD, date="2026-03-02"))
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR34_24(unittest.TestCase):
    """R34.24 A scanned unreadable clause and a readable one awaiting a check get different warning codes."""

    def view(self, reviews):
        packet = F.scanned_doc()
        return [D.condition(packet, n, "other", reviews) for n in ("7.1", "7.2")]

    def test_a_original(self):
        readable, scanned = self.view({"7.1": "verified"})
        self.assertEqual((readable["legibility"], readable["verification"], readable["warning"]),
                         ("legible", "verified", None))
        self.assertEqual((scanned["legibility"], scanned["verification"], scanned["warning"], scanned["text"]),
                         ("illegible", "pending", "illegible", None))
        self.assertEqual(scanned["locator"]["page"], 1)

    def test_b_changed(self):
        _, base_scanned = self.view({"7.1": "verified"})
        readable, scanned = self.view({})
        self.assertEqual((readable["legibility"], readable["verification"], readable["warning"]),
                         ("legible", "pending", "awaiting_verification"))
        self.assertNotEqual(readable["message"], scanned["message"])
        self.assertEqual(readable["text"], "Bidders shall submit a bank solvency certificate.")
        self.assertEqual(digest(scanned), digest(base_scanned))  # sibling warning unchanged

    def test_a_replay(self):
        first = self.view({"7.1": "verified"})
        self.view({})
        self.assertEqual(digest(self.view({"7.1": "verified"})), digest(first))


class TestR34_25(unittest.TestCase):
    """R34.25 Anonymous readers inspect clauses without giving a profile or receiving a verdict."""

    def store(self):
        return {(F.NOTICE, "1"): public_rules()}

    def test_a_original(self):
        got = D.render({"tender_id": F.NOTICE, "lot_id": "1"}, self.store())
        self.assertEqual((got["tender"], got["lot"], got["ai"]), (F.NOTICE, "1", {"calls": 0, "spend_ceiling": "0"}))
        self.assertEqual(D.check_card(got), got)
        self.assertEqual(sorted(got), ["ai", "lot", "sections", "synthetic", "tender"])

    def test_b_changed(self):
        base = D.render({"tender_id": F.NOTICE, "lot_id": "1"}, self.store())
        tampered = dict(base, eligibility_verdict="eligible")
        with self.assertRaises(Rejected) as refused:
            D.check_card(tampered)
        self.assertEqual((refused.exception.reason, refused.exception.detail), ("verdict_field_refused",
                                                                                {"field": "eligibility_verdict"}))
        with self.assertRaises(Rejected) as profiled:
            D.render({"tender_id": F.NOTICE, "lot_id": "1", "annual_turnover": "₹3 crore"}, self.store())
        self.assertEqual(profiled.exception.detail, {"fields": ["annual_turnover"]})
        self.assertEqual(digest(D.check_card(base)), digest(D.render({"tender_id": F.NOTICE, "lot_id": "1"},
                                                                     self.store())))  # sibling card intact

    def test_a_replay(self):
        first = D.render({"tender_id": F.NOTICE, "lot_id": "1"}, self.store())
        with self.assertRaises(Rejected):
            D.check_card(dict(first, eligibility_verdict="eligible"))
        self.assertEqual(digest(D.render({"tender_id": F.NOTICE, "lot_id": "1"}, self.store())), digest(first))


class TestGroupR34_5(unittest.TestCase):
    """R34-5 An absent clause is never read as automatic eligibility."""

    def scenario(self, ledger):
        store = {(F.NOTICE, "1"): public_rules(turnover=False)}
        lot1 = D.render({"tender_id": F.NOTICE, "lot_id": "1"}, store)
        lot9 = D.render({"tender_id": F.NOTICE, "lot_id": "9"}, store)  # nothing located for this lot
        gaps = {lot["lot"]: [s["key"] for s in lot["sections"] if s["gap"]] for lot in (lot1, lot9)}
        ledger.record("diff", "R34-5", {"gaps": gaps})
        ledger.record("review", "R34-5", {"cards": [digest(lot1), digest(lot9)], "reviewer": "pending"})
        return lot1, lot9, gaps

    def test_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "review.jsonl")
            lot1, lot9, gaps = self.scenario(ledger)
            self.assertEqual(gaps, {"1": ["turnover"], "9": ["experience", "turnover", "other"]})
            self.assertEqual(lot1["sections"][1]["gap"], D.GAP)
            self.assertIn("not a waiver", D.GAP)
            for got in (lot1, lot9):
                self.assertEqual(D.check_card(got), got)  # no verdict, score or profile key anywhere
            self.assertEqual(digest(self.scenario(ledger)), digest((lot1, lot9, gaps)))
            self.assertEqual(len(ledger.rows()), 2)


if __name__ == "__main__":
    unittest.main()
