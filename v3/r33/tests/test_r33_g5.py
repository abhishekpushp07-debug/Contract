"""R33 group 5 (BOQ interpretation): A, B and A-prime runs on synthetic schedules and notices."""
import tempfile
import unittest
from pathlib import Path

from v3.r33 import fixtures as F
from v3.r33 import schedule as B
from v3.r33 import sheets as S
from v3.r33.core import Ledger, Rejected, digest


def boq(blob, name="BOQ"):
    return B.read_boq(S.read(blob), name)


def notice():
    sha, page = F.notice_page_estimates()
    return B.notice_estimates(page, sha)


class TestR33_21(unittest.TestCase):
    """R33.21 Item numbering restarting at one under another lot keeps both work items."""

    def test_a_original(self):
        got = B.keyed_items(boq(F.lot_schedule()))
        self.assertEqual(list(got), [("1", "BOQ", "1"), ("1", "BOQ", "2"), ("2", "BOQ", "3"), ("2", "BOQ", "4")])

    def test_b_changed(self):
        base = B.keyed_items(boq(F.lot_schedule()))
        got = B.keyed_items(boq(F.lot_schedule(restart=True)))
        self.assertEqual(list(got), [("1", "BOQ", "1"), ("1", "BOQ", "2"), ("2", "BOQ", "1"), ("2", "BOQ", "2")])
        self.assertEqual((got[("1", "BOQ", "1")]["description"], got[("2", "BOQ", "1")]["description"]),
                         ("Earthwork", "Excavation"))
        self.assertEqual({k: v for k, v in got.items() if k[0] == "1"}, {k: v for k, v in base.items() if k[0] == "1"})
        parsed = boq(F.lot_schedule(restart=True))
        parsed["items"][2]["lot"] = "1"   # the same number twice inside one lot is refused, not merged
        with self.assertRaises(Rejected) as refused:
            B.keyed_items(parsed)
        self.assertEqual(refused.exception.reason, "duplicate_item")

    def test_a_replay(self):
        first = B.keyed_items(boq(F.lot_schedule()))
        B.keyed_items(boq(F.lot_schedule(restart=True)))
        again = B.keyed_items(boq(F.lot_schedule()))
        self.assertEqual(digest(sorted(again.items())), digest(sorted(first.items())))


class TestR33_22(unittest.TestCase):
    """R33.22 Twelve metres stay the quantity, distinct from the adjacent unit price."""

    def test_a_original(self):
        kerb, _ = B.quantities(boq(F.kerb_schedule()))
        self.assertEqual((kerb["quantity"], kerb["unit"], kerb["rate"]), ("12", "m", "450.00"))
        self.assertEqual((kerb["quantity_cell"], kerb["rate_cell"]), ("C2", "E2"))

    def test_b_changed(self):
        _, base_drain = B.quantities(boq(F.kerb_schedule()))
        kerb, drain = B.quantities(boq(F.kerb_schedule(swap=True)))
        self.assertEqual((kerb["quantity"], kerb["unit"], kerb["rate"]), ("12", "m", "450.00"))
        self.assertEqual((kerb["quantity_cell"], kerb["rate_cell"]), ("E2", "C2"))
        self.assertEqual({k: drain[k] for k in ("item", "quantity", "unit", "rate")},
                         {k: base_drain[k] for k in ("item", "quantity", "unit", "rate")})

    def test_a_replay(self):
        first = B.quantities(boq(F.kerb_schedule()))
        B.quantities(boq(F.kerb_schedule(swap=True)))
        self.assertEqual(digest(B.quantities(boq(F.kerb_schedule()))), digest(first))


class TestR33_23(unittest.TestCase):
    """R33.23 A cleared bidder rate stays blank beside an explicitly fixed zero rate."""

    def test_a_original(self):
        got = B.rate_states(boq(F.rate_schedule()))
        self.assertEqual([(r["item"], r["rate"], r["state"], r["fixed"]) for r in got],
                         [("1", "0", "stated", True), ("2", "125.00", "stated", False), ("3", "180.00", "stated", False)])

    def test_b_changed(self):
        base = B.rate_states(boq(F.rate_schedule()))
        got = B.rate_states(boq(F.rate_schedule(clear=True)))
        self.assertEqual(got[1], {"item": "2", "rate": None, "state": "blank", "fixed": False})
        self.assertEqual((got[0], got[2]), (base[0], base[2]))

    def test_a_replay(self):
        first = B.rate_states(boq(F.rate_schedule()))
        B.rate_states(boq(F.rate_schedule(clear=True)))
        self.assertEqual(digest(B.rate_states(boq(F.rate_schedule()))), digest(first))


class TestR33_24(unittest.TestCase):
    """R33.24 A supplied subtotal a paise beyond the stated tolerance goes to review."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "subtotals.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def run_sheet(self, supplied="150.07", policy=F.ROUNDING):
        return B.check_subtotals(boq(F.rounding_schedule(supplied)), policy, self.ledger)

    def test_a_original(self):
        lot1, lot2 = self.run_sheet()
        self.assertEqual((lot1["computed"], lot1["residual"], lot1["status"]), ("150.02", "0.05", "within_tolerance"))
        self.assertEqual(lot2["status"], "within_tolerance")
        total_stage = self.run_sheet(policy=dict(F.ROUNDING, stage="total"))[0]   # the stated stage matters
        self.assertEqual((total_stage["computed"], total_stage["status"]), ("150.01", "review"))

    def test_b_changed(self):
        _, base_lot2 = B.check_subtotals(boq(F.rounding_schedule()), F.ROUNDING)
        lot1, lot2 = self.run_sheet("150.08")
        self.assertEqual((lot1["residual"], lot1["status"], lot1["reason"]),
                         ("0.06", "review", "subtotal_residual_exceeds_tolerance"))
        self.assertEqual(lot1["cell"]["cell"], "F5")
        self.assertEqual({k: v for k, v in lot2.items() if k != "cell"}, {k: v for k, v in base_lot2.items() if k != "cell"})
        self.assertEqual(len(self.ledger.rows()), 1)

    def test_a_replay(self):
        first = B.check_subtotals(boq(F.rounding_schedule()), F.ROUNDING, self.ledger)
        self.run_sheet("150.08")
        self.run_sheet("150.08")
        again = B.check_subtotals(boq(F.rounding_schedule()), F.ROUNDING, self.ledger)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(self.ledger.rows()), 1)


class TestR33_25(unittest.TestCase):
    """R33.25 Conflicting notice and schedule estimates keep both citations pending reconciliation."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "estimates.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def run_join(self, lot1="1250000.00"):
        return B.join_estimates(notice(), B.boq_estimates(S.read(F.estimate_summary(lot1)), "Summary"), self.ledger)

    def test_a_original(self):
        got = self.run_join()
        self.assertEqual([(j["lot"], j["status"], j["queued"]) for j in got], [("1", "consistent", False), ("2", "consistent", False)])
        self.assertEqual(self.ledger.rows(), [])

    def test_b_changed(self):
        base = self.run_join()
        lot1, lot2 = self.run_join("1275000.00")
        self.assertEqual((lot1["status"], lot1["queued"]), ("conflict", True))
        self.assertEqual((lot1["notice"]["amount"], lot1["boq"]["amount"]), ("1250000", "1275000.00"))
        self.assertEqual((lot1["notice"]["citation"]["box"], lot1["boq"]["citation"]["cell"]), ([60.0, 698.0, 334.0, 708.0], "C2"))
        self.assertEqual((lot2["status"], lot2["notice"], lot2["boq"]["amount"]), ("consistent", base[1]["notice"], "840000.00"))
        self.assertEqual(len(self.ledger.rows()), 1)
        gross = B.boq_estimates(S.read(F.estimate_summary()), "Summary")
        gross[1]["tax_basis"] = "gross"
        self.assertEqual(B.join_estimates(notice(), gross)[1]["status"], "not_comparable")

    def test_a_replay(self):
        first = self.run_join()
        self.run_join("1275000.00")
        self.run_join("1275000.00")
        again = self.run_join()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(self.ledger.rows()), 1)


class TestGroupR33_5(unittest.TestCase):
    """R33-5 An empty bidder-price column never becomes a government estimate."""

    def scenario(self, ledger):
        parsed = boq(F.bidder_schedule())
        keyed = B.keyed_items(parsed)
        bound = B.quantities(parsed)
        rates = B.rate_states(parsed)
        subtotals = B.check_subtotals(parsed, F.ROUNDING, ledger)
        estimate = B.schedule_estimate(parsed)
        boq_side = [{"lot": "1", "amount": estimate["estimate"], "currency": "INR", "tax_basis": "net",
                     "citation": None}]
        joined = B.join_estimates(notice(), boq_side, ledger)
        return {"keys": [list(k) for k in keyed], "quantities": [(q["quantity"], q["unit"]) for q in bound],
                "rates": [r["rate"] for r in rates], "subtotal": subtotals[0]["status"], "estimate": estimate,
                "joined": [(j["lot"], j["status"], j["queued"], j["notice"]["amount"]) for j in joined]}

    def test_group_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "boq.jsonl")
            first = self.scenario(ledger)
            self.assertEqual(first["keys"], [["1", "BOQ", "1"], ["1", "BOQ", "2"]])
            self.assertEqual((first["quantities"], first["rates"]), ([("120", "m3"), ("60", "m3")], [None, None]))
            self.assertEqual((first["subtotal"], first["estimate"]), ("not_computable", {"estimate": None, "reason": "no_estimate_column"}))
            self.assertEqual(first["joined"], [("1", "notice_only", False, "1250000"), ("2", "notice_only", False, "840000")])
            self.assertEqual(ledger.rows(), [])
            again = self.scenario(ledger)
            diff = 0 if digest(again) == digest(first) else 1
            (Path(tmp) / "r33-5-review.json").write_text(f'{{"check": "R33-5", "diff": {diff}}}', encoding="utf-8")
            self.assertEqual((diff, ledger.rows()), (0, []))


if __name__ == "__main__":
    unittest.main()
