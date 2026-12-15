"""R37 group 4 (requirement updates): A, B and A-prime runs on synthetic eligibility, turnover and EMD terms."""
import tempfile
import unittest

from v3.r37 import fixtures as F
from v3.r37 import requirements as R
from v3.r37.core import PrivateRecord, Rejected, digest

PATCH_B = {"clause": "4.2", "branch": "b", "field": "min_share_pct", "value": 60, "order": "COR-3",
           "citation": "COR-3 item 4"}


class TestR37_16(unittest.TestCase):
    """R37.16 An amendment to one experience alternative leaves every other alternative untouched."""

    def test_a_original(self):
        group = F.experience()
        self.assertEqual((group["op"], sorted(group["branches"])), ("OR", ["a", "b", "c"]))
        for bad, reason in ((dict(PATCH_B, branch=None), "branch_required"), (dict(PATCH_B, branch="d"), "unknown_branch"),
                            (dict(PATCH_B, clause="4.3"), "clause_mismatch")):
            with self.assertRaises(Rejected) as refused:
                R.patch_branch(group, bad)
            self.assertEqual(refused.exception.reason, reason)
        self.assertEqual(group, F.experience())

    def test_b_changed(self):
        before = F.experience()
        got = R.patch_branch(before, PATCH_B)
        self.assertEqual(got["branches"]["b"], {"works": 2, "min_share_pct": 60, "citation": "COR-3 item 4",
                                                "history": [{"order": "COR-3", "before": 50}]})
        self.assertEqual(got["branches"]["a"], before["branches"]["a"])
        self.assertEqual(got["branches"]["c"], before["branches"]["c"])
        self.assertEqual((got["op"], got["clause"]), ("OR", "4.2"))
        self.assertEqual(before, F.experience())

    def test_a_replay(self):
        first = F.experience()
        R.patch_branch(F.experience(), PATCH_B)
        self.assertEqual(digest(F.experience()), digest(first))


def summary():
    return R.FinancialSummary({"turnover": R.turnover_rule(F.TURNOVER, "ITB 4.3"),
                               "net_worth": R.turnover_rule(F.NET_WORTH, "ITB 4.4")})


class TestR37_17(unittest.TestCase):
    """R37.17 Doubling the turnover floor rebuilds the financial summary with the new figure only."""

    def test_a_original(self):
        fin = summary()
        self.assertEqual(fin.summary, {"net_worth": "net worth at end of last fy >= INR 1,00,00,000",
                                       "turnover": "average annual turnover of last 3 fy >= INR 2,50,00,000"})
        restated = R.turnover_rule("Average annual turnover of last 3 FY >= INR 250 lakh", "COR-4 item 1")
        self.assertEqual((fin.amend("turnover", restated), fin.builds, fin.history), ("unchanged", 1, []))

    def test_b_changed(self):
        fin = summary()
        net = fin.summary["net_worth"]
        doubled = R.turnover_rule("Average annual turnover of last 3 FY >= INR 5 crore", "COR-4 item 1")
        self.assertEqual(fin.amend("turnover", doubled), "replaced")
        self.assertEqual(fin.summary["turnover"], "average annual turnover of last 3 fy >= INR 5,00,00,000")
        self.assertNotIn("2,50,00,000", " ".join(fin.summary.values()))
        self.assertEqual([h["amount"] for h in fin.history], [25000000])
        self.assertEqual(fin.summary["net_worth"], net)
        other = R.turnover_rule("Average annual turnover of any 3 of last 5 FY >= INR 5 crore", "COR-4 item 1")
        self.assertEqual(summary().amend("turnover", other), "review_needed")

    def test_a_replay(self):
        first = summary()
        summary().amend("turnover", R.turnover_rule("Average annual turnover of last 3 FY >= INR 5 crore", "COR-4"))
        again = summary()
        self.assertEqual(digest([again.summary, again.history]), digest([first.summary, first.history]))


def emd():
    return R.EmdConditions(464000, [{"category": "MSE", "valid_from": "2026-12-01", "citation": "ITB 19.1(a)"},
                                    {"category": "Startup", "valid_from": "2026-12-01", "citation": "ITB 19.1(b)"}])


class TestR37_18(unittest.TestCase):
    """R37.18 A withdrawn EMD exemption leaves current conditions but stays in history."""

    def test_a_original(self):
        self.assertEqual(emd().current("2026-12-11"), {"emd": 464000, "exempt": ["MSE", "Startup"]})

    def test_b_changed(self):
        cond = emd()
        mse = dict(cond.rows[0])
        cond.withdraw("Startup", "2026-12-10", "COR-4")
        self.assertEqual(cond.current("2026-12-11"), {"emd": 464000, "exempt": ["MSE"]})
        self.assertEqual(cond.current("2026-12-09"), {"emd": 464000, "exempt": ["MSE", "Startup"]})
        startup = [r for r in cond.history() if r["category"] == "Startup"]
        self.assertEqual(startup, [{"category": "Startup", "valid_from": "2026-12-01", "citation": "ITB 19.1(b)",
                                    "valid_to": "2026-12-10", "withdrawn_by": "COR-4"}])
        self.assertEqual(cond.rows[0], mse)

    def test_a_replay(self):
        first = emd()
        cond = emd()
        cond.withdraw("Startup", "2026-12-10", "COR-4")
        with self.assertRaises(Rejected) as twice:
            cond.withdraw("Startup", "2026-12-10", "COR-4")
        self.assertEqual(twice.exception.reason, "no_live_exemption")
        self.assertEqual(len(cond.rows), 2)
        self.assertEqual(digest(emd().history()), digest(first.history()))


class TestR37_19(unittest.TestCase):
    """R37.19 A reply with no cited power to amend is kept as a note and leaves the terms alone."""

    def test_a_original(self):
        out, verdict = R.apply_answer(F.terms(), F.answer(), F.grants())
        self.assertEqual(verdict, "amended")
        self.assertEqual(out["terms"]["bid_validity_days"], {"value": 120, "source": "PBQ-7", "authority": "G-ITB-8"})
        self.assertEqual(out["notes"], [])

    def test_b_changed(self):
        out, verdict = R.apply_answer(F.terms(), F.answer(authority=None), F.grants())
        self.assertEqual(verdict, "noted")
        self.assertEqual(out["terms"], F.terms()["terms"])
        self.assertEqual(out["notes"], [{"answer": "PBQ-7", "term": "bid_validity_days", "status": "advisory",
                                         "text": "Bid validity is revised to 120 days.",
                                         "flag": "binding_claim_without_authority"}])
        other_issuer = R.apply_answer(F.terms(), F.answer(issuer="AUTH-OTHER"), F.grants())
        self.assertEqual(other_issuer[1], "noted")

    def test_a_replay(self):
        first = R.apply_answer(F.terms(), F.answer(), F.grants())
        R.apply_answer(F.terms(), F.answer(authority=None), F.grants())
        again = R.apply_answer(F.terms(), F.answer(), F.grants())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again[0]["notes"], [])


def held(replacement):
    req = R.RequirementSummary(F.CLAUSES, F.DEPENDS, F.RENDER)
    state = req.replace("4.3", replacement)
    return state, req.summary()


READABLE = {"id": "COR-5", "text": "Average annual turnover of last 3 FY >= INR 5 crore", "confidence": 0.97}
UNREADABLE = {"id": "COR-5", "text": "", "confidence": 0.31}


class TestR37_20(unittest.TestCase):
    """R37.20 A replacement clause that cannot be read holds the dependent field rather than showing the old text."""

    def test_a_original(self):
        state, got = held(READABLE)
        self.assertEqual(state, "verified")
        self.assertEqual(got["turnover"], {"state": "current", "value": READABLE["text"]})

    def test_b_changed(self):
        state, got = held(UNREADABLE)
        base = R.RequirementSummary(F.CLAUSES, F.DEPENDS, F.RENDER).summary()
        self.assertEqual(state, "pending_verification")
        self.assertEqual(got["turnover"], {"state": "suspended", "value": None, "pending": ["4.3"]})
        self.assertNotIn(F.TURNOVER, [v["value"] for v in got.values()])
        self.assertEqual((got["experience"], got["emd"]), (base["experience"], base["emd"]))
        self.assertEqual(held(dict(READABLE, confidence=0.5))[0], "pending_verification")

    def test_a_replay(self):
        first = held(READABLE)
        held(UNREADABLE)
        self.assertEqual(digest(held(READABLE)), digest(first))


def revise_turnover(replacement):
    """R37-4 One corrigendum revises clause 4.3; an advisory answer about the same figure changes nothing."""
    fin = summary()
    req = R.RequirementSummary(F.CLAUSES, F.DEPENDS, F.RENDER)
    group = F.experience()
    cond = emd()
    terms, advisory = R.apply_answer(F.terms(), F.answer(term="turnover", value="INR 4 crore", authority=None,
                                                         text="Turnover may be read as INR 4 crore."), F.grants())
    _, binding = R.apply_answer(F.terms(), F.answer(id="COR-5", term="turnover", value="INR 5 crore",
                                                    text=replacement["text"]), F.grants())
    verdict = None
    if binding == "amended":
        if req.replace("4.3", replacement) == "verified":
            verdict = fin.amend("turnover", R.turnover_rule(replacement["text"], "COR-5 item 1"))
        else:
            fin.suspend("turnover", "4.3")
    return {"advisory": [advisory, terms["notes"][0]["flag"]], "binding": binding, "verdict": verdict,
            "financial": fin.summary, "requirements": req.summary(), "experience": group,
            "emd": cond.current("2026-12-11")}


class TestGroupR37_4(unittest.TestCase):
    """R37-4 A binding turnover corrigendum retires the old figure from both summaries, or holds them if unreadable."""

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            got = revise_turnover(READABLE)
            self.assertEqual(got["advisory"], ["noted", "binding_claim_without_authority"])
            self.assertEqual((got["binding"], got["verdict"]), ("amended", "replaced"))
            self.assertEqual(got["financial"]["turnover"], "average annual turnover of last 3 fy >= INR 5,00,00,000")
            self.assertEqual(got["requirements"]["turnover"], {"state": "current", "value": READABLE["text"]})
            shown = " ".join(got["financial"].values()) + " ".join(str(v["value"]) for v in got["requirements"].values())
            self.assertNotIn("2,50,00,000", shown)
            self.assertNotIn(F.TURNOVER, shown)
            self.assertEqual((got["experience"], got["emd"]), (F.experience(), {"emd": 464000, "exempt": ["MSE", "Startup"]}))
            unreadable = revise_turnover(UNREADABLE)
            self.assertEqual(unreadable["requirements"]["turnover"]["state"], "suspended")
            self.assertIsNone(unreadable["verdict"])
            self.assertEqual(unreadable["financial"]["turnover"], {"state": "suspended", "value": None, "pending": ["4.3"]})
            self.assertEqual(unreadable["financial"]["net_worth"], got["financial"]["net_worth"])
            self.assertNotIn("2,50,00,000", str(unreadable["financial"]))
            fin = summary()
            fin.suspend("turnover", "4.3")
            self.assertEqual(fin.amend("turnover", R.turnover_rule(READABLE["text"], "COR-5 item 1")), "replaced")
            self.assertEqual(fin.summary["turnover"], got["financial"]["turnover"])
            diff = {"turnover": [F.TURNOVER, READABLE["text"]], "summary": got["financial"]["turnover"]}
            record = PrivateRecord(root)
            self.assertEqual([record.write("r37-4-diff", diff),
                              record.write("r37-4-review", {"check": "R37-4", "reviewer": "builder-only",
                                                            "diff": digest(diff)})], [True, True])
            self.assertEqual(digest(revise_turnover(READABLE)), digest(got))
            self.assertFalse(record.write("r37-4-diff", diff))
            self.assertEqual(record.names(), ["r37-4-diff", "r37-4-review"])


if __name__ == "__main__":
    unittest.main()
