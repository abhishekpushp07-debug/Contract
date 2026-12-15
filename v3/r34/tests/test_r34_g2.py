"""R34 group 2 (turnover): A, B and A-prime runs on a synthetic financial capacity section."""
import tempfile
import unittest
from pathlib import Path

from v3.r34 import fixtures as F
from v3.r34 import turnover as T
from v3.r34.core import Ledger, diff, digest, without

YEARS = ["2022-23", "2023-24", "2024-25"]
UNEVEN = F.figures("₹1.5 crore", "₹3.5 crore", "₹4 crore")
EVEN = F.figures("₹3 crore", "₹3 crore", "₹3 crore")


def rules(**options):
    packet = F.turnover_doc(**options)
    average, each = T.threshold(packet, "3.1"), T.threshold(packet, "3.4")
    return packet, average, each, T.periods(packet, average, "3.2")


class TestR34_06(unittest.TestCase):
    """R34.06 A ₹12 crore work estimate in clause 3.1 is skipped; the ₹2 crore after "turnover" is cited."""

    def test_a_original(self):
        packet, average, _, _ = rules()
        self.assertEqual((average["amount"]["token"], average["amount"]["decimal"]), ("₹2 crore", "20000000"))
        start, end = average["span"]
        self.assertEqual(packet.text("3.1")[start:end], "₹2 crore")
        self.assertEqual((average["source"]["clause"], average["source"]["quote"]), ("3.1", "₹2 crore"))

    def test_b_changed(self):
        _, _, base_each, _ = rules()
        packet, average, each, _ = rules(estimate=True)
        self.assertIn("₹12 crore", packet.text("3.1"))
        self.assertEqual((average["amount"]["token"], average["amount"]["decimal"]), ("₹2 crore", "20000000"))
        start, end = average["span"]
        self.assertEqual(packet.text("3.1")[start:end], "₹2 crore")
        self.assertGreater(start, packet.text("3.1").index("₹12 crore"))
        self.assertEqual(without(each), without(base_each))  # sibling clause 3.4 unchanged
        # the estimate also carries a governing phrase ahead of "turnover": only the later amount counts
        packet, average, _, _ = rules(estimate="governed")
        self.assertIn("not less than ₹12 crore", packet.text("3.1"))
        self.assertEqual((average["amount"]["decimal"], average["source"]["quote"]), ("20000000", "₹2 crore"))
        start, end = average["span"]
        self.assertEqual(packet.text("3.1")[start:end], "₹2 crore")

    def test_a_replay(self):
        first = rules()[1]
        rules(estimate=True)
        self.assertEqual(digest(rules()[1]), digest(first))


class TestR34_07(unittest.TestCase):
    """R34.07 Financial years crossing December keep explicit start, end and a separate reference date."""

    def test_a_original(self):
        _, _, _, frame = rules()
        self.assertEqual([(p["label"], p["start"], p["end"]) for p in frame["periods"]],
                         [("2022-23", "2022-04-01", "2023-03-31"), ("2023-24", "2023-04-01", "2024-03-31"),
                          ("2024-25", "2024-04-01", "2025-03-31")])
        self.assertEqual((frame["reference_date"]["date"], frame["reference_date"]["source"]["quote"]),
                         ("2025-11-30", "reference date 30.11.2025"))

    def test_b_changed(self):
        _, base_average, _, base = rules()
        _, average, _, frame = rules(reference="15.01.2026")
        self.assertEqual(frame["reference_date"]["date"], "2026-01-15")
        self.assertEqual(frame["periods"], base["periods"])  # same financial year, so same completed periods
        self.assertEqual(frame["basis"], "completed_before_reference")
        self.assertEqual(without(average), without(base_average))  # sibling threshold unchanged

    def test_a_replay(self):
        first = rules()[3]
        rules(reference="15.01.2026")
        self.assertEqual(digest(rules()[3]), digest(first))


class TestR34_08(unittest.TestCase):
    """R34.08 A three-year average stays distinguishable from a minimum required in every year."""

    def run_original(self):
        _, average, each, frame = rules()
        return T.probe(average, frame, EVEN), T.probe(each, frame, EVEN)

    def test_a_original(self):
        avg, each = self.run_original()
        self.assertEqual((avg["operator"], avg["outcome"], avg["measured"]), ("average", "reached", "30000000"))
        self.assertEqual((each["operator"], each["outcome"], each["years"]), ("each_year", "reached", YEARS))

    def test_b_changed(self):
        base_avg, _ = self.run_original()
        _, average, each, frame = rules()
        avg, per_year = T.probe(average, frame, UNEVEN), T.probe(each, frame, UNEVEN)
        self.assertEqual((avg["outcome"], avg["measured"]), ("reached", "30000000"))
        self.assertEqual((per_year["outcome"], per_year["below"]), ("not_reached", ["2022-23"]))
        self.assertEqual(avg["outcome"], base_avg["outcome"])  # sibling operator unaffected
        short = T.probe(each, frame, {"2023-24": "₹3 crore", "2024-25": "₹3 crore", "2021-22": "₹3 crore"})
        self.assertEqual((short["outcome"], short["missing"]), ("unknown", ["2022-23"]))

    def test_a_replay(self):
        first = self.run_original()
        _, average, each, frame = rules()
        T.probe(each, frame, UNEVEN)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR34_09(unittest.TestCase):
    """R34.09 The specified auditor certificate stays linked to the turnover rules by rule ID."""

    def run_original(self):
        packet, average, each, _ = rules()
        return T.proofs(packet, [average, each])

    def test_a_original(self):
        found = self.run_original()
        self.assertEqual(len(found), 1)  # the blacklisting self-declaration in 3.5 is not a turnover proof
        proof = found[0]
        self.assertEqual((proof["links"], proof["evidence"], proof["issuer"], proof["form"], proof["source"]["clause"]),
                         (["fin.turnover:3.1", "fin.turnover:3.4"], "certificate", "chartered accountant",
                          "Form T-1", "3.3"))
        offered = {"evidence": "certificate", "issuer": "chartered accountant", "form": "Form T-1"}
        self.assertEqual(T.proof_probe(proof, offered), [])

    def test_b_changed(self):
        proof, = self.run_original()
        self_declared = {"evidence": "self-declaration", "issuer": "bidder", "form": None}
        self.assertEqual(T.proof_probe(proof, self_declared), ["evidence", "issuer", "form"])
        again, = self.run_original()
        self.assertEqual(digest(again), digest(proof))  # the requirement and its links did not move
        _, average, _, _ = rules()
        self.assertEqual(average["id"], proof["links"][0])

    def test_a_replay(self):
        first = self.run_original()
        T.proof_probe(first[0], {"evidence": "self-declaration"})
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR34_10(unittest.TestCase):
    """R34.10 The card prints the clause's own token (₹, crore or lakh) and keeps the rupee decimal apart."""

    def test_a_original(self):
        _, average, _, _ = rules()
        card = T.card_amount(average)
        self.assertEqual(card, {"display": "Average annual turnover, last 3 completed financial years: ₹2 crore",
                                "token": "₹2 crore", "currency": "INR", "scale": "crore", "compare": "20000000",
                                "clause": "3.1"})

    def test_b_changed(self):
        _, _, base_each, _ = rules()
        _, average, each, _ = rules(scale="lakh")
        card = T.card_amount(average)
        self.assertEqual((card["token"], card["scale"], card["compare"], card["currency"]),
                         ("₹2 lakh", "lakh", "200000", "INR"))
        self.assertEqual(card["display"], "Average annual turnover, last 3 completed financial years: ₹2 lakh")
        self.assertNotIn("crore", card["display"])
        self.assertEqual(T.card_amount(each), T.card_amount(base_each))  # sibling card line unchanged

    def test_a_replay(self):
        first = T.card_amount(rules()[1])
        rules(scale="lakh")
        self.assertEqual(digest(T.card_amount(rules()[1])), digest(first))


class TestGroupR34_2(unittest.TestCase):
    """R34-2 Even, uneven, boundary and partial samples separate the average rule from the per-year rule."""

    def scenario(self, ledger):
        _, average, each, frame = rules()
        results = {name: (T.probe(average, frame, sample)["outcome"], T.probe(each, frame, sample)["outcome"])
                   for name, sample in (("even", EVEN), ("uneven", UNEVEN),
                                        ("boundary", F.figures("₹2 crore", "₹2 crore", "₹2 crore")),
                                        ("partial", {"2024-25": "₹9 crore"}))}
        lines = (T.card_amount(average)["display"], T.card_amount(each)["display"])
        ledger.record("diff", "R34-2", diff({"operator": average["operator"]}, {"operator": each["operator"]}))
        ledger.record("review", "R34-2", {"results": results, "lines": lines, "reviewer": "pending"})
        return results, lines

    def test_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "review.jsonl")
            results, lines = self.scenario(ledger)
            self.assertEqual(results, {"even": ("reached", "reached"), "uneven": ("reached", "not_reached"),
                                       "boundary": ("reached", "reached"), "partial": ("unknown", "unknown")})
            self.assertNotEqual(lines[0], lines[1])
            self.assertTrue(lines[1].startswith("Annual turnover in each year"))
            again = self.scenario(ledger)
            self.assertEqual(digest(again), digest((results, lines)))
            self.assertEqual(len(ledger.rows()), 2)


if __name__ == "__main__":
    unittest.main()
