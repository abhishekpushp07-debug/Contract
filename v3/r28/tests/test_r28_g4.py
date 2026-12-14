"""R28 group 4 (financial ranges): A, B and A-prime runs on synthetic lots in integer paise."""
import unittest

from v3.r28 import engine as E
from v3.r28 import fixtures as F
from v3.r28 import money as M
from v3.r28.core import Rejected, digest
from v3.r28.decision import Filters

EST = {"estimate_min": "1000000", "estimate_max": "2500000"}
EMD = {"emd_min": "20000", "emd_max": "50000"}


def lot_of(notices, nid):
    return next(n for n in notices if n["id"] == nid)["lots"][0]


class TestR28_16(unittest.TestCase):
    """R28.16 Estimates equal to either rupee limit qualify; one paisa below the minimum does not."""

    def run_original(self, notices=None):
        return E.search(notices or F.g4_estimates(), Filters(EST), F.registry(), F.NOW)["ids"]

    def test_a_original(self):
        self.assertEqual(self.run_original(), ["E-MAX", "E-MID", "E-MIN"])
        self.assertEqual(M.bounds(EST["estimate_min"], EST["estimate_max"]), (100000000, 250000000))
        self.assertEqual([M.paise(t) for t in ("10,00,000.00", "17,50,000.50", "₹ 2500000", "1,000,000.5")],
                         [100000000, 175000050, 250000000, 100000050])

    def test_b_changed(self):
        base = self.run_original()
        notices = F.g4_estimates()
        lot_of(notices, "E-MIN")["estimate"] = 99999999
        self.assertEqual(self.run_original(notices), ["E-MAX", "E-MID"])
        # Rounded displays cannot tell the two apart; the integer comparison can.
        self.assertEqual(M.lakh(99999999), M.lakh(100000000))
        self.assertEqual(round(99999999 / 100), 1000000)
        # Siblings: the upper boundary and the mid value are unchanged; one paisa above the maximum stays out.
        self.assertEqual([i for i in self.run_original(notices)], [i for i in base if i != "E-MIN"])
        self.assertNotIn("E-HIGH", base)
        for bad, reason in ((1000000.0, "amount_must_be_text"), ("1000000.001", "invalid_amount"),
                            ("10,0,000", "invalid_amount"), ("-5", "invalid_amount")):
            with self.assertRaises(Rejected) as refused:
                M.paise(bad)
            self.assertEqual(refused.exception.reason, reason)

    def test_a_replay(self):
        first = self.run_original()
        notices = F.g4_estimates()
        lot_of(notices, "E-MIN")["estimate"] = 99999999
        self.run_original(notices)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_17(unittest.TestCase):
    """R28.17 Inclusive EMD bounds on the lot's own amount; one rupee above the maximum fails."""

    def run_original(self, notices=None):
        return E.search(notices or F.g4_emds(), Filters(EMD), F.registry(), F.NOW)["ids"]

    def test_a_original(self):
        self.assertEqual(self.run_original(), ["M-MAX", "M-MIN"])

    def test_b_changed(self):
        base = self.run_original()
        notices = F.g4_emds()
        lot_of(notices, "M-MAX")["emd"]["amount"] = 5000100
        self.assertEqual(self.run_original(notices), ["M-MIN"])
        self.assertFalse(M.emd_ok(lot_of(notices, "M-MAX"), *M.bounds(EMD["emd_min"], EMD["emd_max"])))
        self.assertEqual(M.lakh(5000100), M.lakh(5000000))
        # Siblings: the exact minimum still qualifies; one rupee below the minimum still fails.
        self.assertEqual([i for i in base if i != "M-MAX"], ["M-MIN"])
        self.assertNotIn("M-LOW", base)

    def test_a_replay(self):
        first = self.run_original()
        notices = F.g4_emds()
        lot_of(notices, "M-MAX")["emd"]["amount"] = 5000100
        self.run_original(notices)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_18(unittest.TestCase):
    """R28.18 Missing, zero and conditionally exempt deposits stay distinct; the amount is nullable."""

    def run_original(self, cells=None):
        return {k: M.deposit_from_cell(*v) for k, v in (cells or F.g4_cells()).items()}

    def test_a_original(self):
        states = self.run_original()
        self.assertEqual(states["Z"], {"state": "zero", "amount": 0, "condition": None})
        self.assertEqual(states["X"]["state"], "conditional_exemption")
        self.assertIsNone(states["X"]["amount"])
        self.assertEqual(states["R"], {"state": "required", "amount": 2500000, "condition": None})
        self.assertTrue(M.emd_ok({"emd": states["Z"]}, *M.bounds(None, "0")))

    def test_b_changed(self):
        base = self.run_original()
        cells = F.g4_cells()
        cells["Z"] = ("", None)
        states = self.run_original(cells)
        self.assertEqual(states["Z"], {"state": "unknown", "amount": None, "condition": None})
        self.assertEqual(len({s["state"] for s in (base["Z"], states["Z"], states["X"])}), 3)
        self.assertFalse(M.emd_ok({"emd": states["Z"]}, *M.bounds(None, "0")))
        self.assertFalse(M.emd_ok({"emd": states["X"]}, *M.bounds(None, "0")))
        # Siblings: the exemption and the required deposit are unchanged.
        self.assertEqual((states["X"], states["R"]), (base["X"], base["R"]))

    def test_a_replay(self):
        first = self.run_original()
        cells = F.g4_cells()
        cells["Z"] = ("", None)
        self.run_original(cells)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_19(unittest.TestCase):
    """R28.19 (unknown OR within range) AND the other filters: unknown kept, known excess still out."""

    BASE = dict(EST, state="Bihar")

    def run_original(self, extra=None):
        return E.search(F.g4_unknowns(), Filters(dict(self.BASE, **(extra or {}))), F.registry(), F.NOW)["ids"]

    def test_a_original(self):
        self.assertEqual(self.run_original(), ["K-IN"])

    def test_b_changed(self):
        base = self.run_original()
        with_unknown = self.run_original({"include_unknown_estimate": "1"})
        self.assertEqual(with_unknown, ["K-IN", "K-UNK"])
        self.assertNotIn("K-OVER", with_unknown)
        self.assertNotIn("K-UNK-UP", with_unknown)
        # Sibling: the unknown Uttar Pradesh lot is held out only by the state filter.
        everywhere = E.search(F.g4_unknowns(), Filters(dict(EST, include_unknown_estimate="1")), F.registry(), F.NOW)
        self.assertEqual(everywhere["ids"], ["K-IN", "K-UNK", "K-UNK-UP"])
        self.assertEqual([i for i in with_unknown if i != "K-UNK"], base)
        with self.assertRaises(Rejected) as refused:
            E.search(F.g4_unknowns(), Filters(dict(EST, include_unknown_estimate="yes")), F.registry(), F.NOW)
        self.assertEqual(refused.exception.reason, "invalid_flag")

    def test_a_replay(self):
        first = self.run_original()
        self.run_original({"include_unknown_estimate": "1"})
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_20(unittest.TestCase):
    """R28.20 Estimate and EMD must qualify on the same current lot revision."""

    F = dict(EST, **EMD)

    def run_original(self, split=False):
        notices = [F.g4_split(split), F.g4_together(), F.g4_revised()]
        return ({n["id"]: M.financial_lots(n, self.F) for n in notices},
                E.search(notices, Filters(self.F), F.registry(), F.NOW)["ids"])

    def test_a_original(self):
        lots, ids = self.run_original()
        self.assertEqual(lots, {"S": ["A"], "T": ["01"], "U": []})
        self.assertEqual(ids, ["S", "T"])

    def test_b_changed(self):
        base_lots, _ = self.run_original()
        lots, ids = self.run_original(split=True)
        self.assertEqual(lots["S"], [])
        self.assertEqual(ids, ["T"])
        split = F.g4_split(True)
        # Each fact qualifies somewhere in the notice, but never on one lot.
        self.assertEqual(M.financial_lots(split, EST), ["A"])
        self.assertEqual(M.financial_lots(split, EMD), ["B"])
        # Siblings: T is unchanged; U cannot borrow its older revision's lower deposit.
        self.assertEqual((lots["T"], lots["U"]), (base_lots["T"], []))
        self.assertEqual([lot["revision"] for lot in M.current_lots(F.g4_revised())], [2])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(split=True)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR28_4(unittest.TestCase):
    """R28-4 A low EMD in one lot never validates another lot's value range."""

    def scenario(self):
        blank = F.notice("V", "auth-br-bcd", [F.lot("01", estimate=150000000, emd=M.deposit_from_cell(""))])
        notices = [F.g4_split(True), F.g4_together(), blank]
        f = Filters(dict(EST, **EMD))
        return {"strict": E.search(notices, f, F.registry(), F.NOW)["ids"],
                "unknown": E.search(notices, f.set(include_unknown_estimate="1"), F.registry(), F.NOW)["ids"],
                "estimate_only": E.search(notices, Filters(EST), F.registry(), F.NOW)["ids"],
                "emd_only": E.search(notices, Filters(EMD), F.registry(), F.NOW)["ids"]}

    def test_group(self):
        first = self.scenario()
        self.assertEqual(first["strict"], ["T"])
        self.assertEqual(first["unknown"], ["T"])
        self.assertEqual(first["estimate_only"], ["S", "T", "V"])
        self.assertEqual(first["emd_only"], ["S", "T"])
        again = self.scenario()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["strict"]), 1)


if __name__ == "__main__":
    unittest.main()
