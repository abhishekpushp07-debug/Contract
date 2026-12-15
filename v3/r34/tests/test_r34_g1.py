"""R34 group 1 (experience): A, B and A-prime runs on a synthetic qualification clause."""
import tempfile
import unittest
from pathlib import Path

from v3.r34 import experience as E
from v3.r34 import fixtures as F
from v3.r34.core import Ledger, diff, digest, without


def parsed(**options):
    packet = F.experience_doc(**options)
    definition = E.similar_work(packet)
    rule = E.experience_rule(packet, "2.2")
    window = E.lookback(packet, "2.2", E.events(packet))
    return packet, definition, rule, window


TWO_SMALL = [F.work("W1", "₹55 lakh"), F.work("W2", "₹60 lakh")]


class TestR34_01(unittest.TestCase):
    """R34.01 Exclusions in the similar-work definition survive a project title that resembles it."""

    def run_original(self):
        packet, definition, _, _ = parsed()
        return definition, E.title_note(definition, F.TITLE)

    def test_a_original(self):
        definition, note = self.run_original()
        self.assertEqual((definition["includes"], definition["exclusions"], definition["provisos"]),
                         (["construction of bituminous roads"], ["maintenance contracts"], []))
        self.assertEqual(definition["index"]["similar work"]["exclusions"], ["maintenance contracts"])
        self.assertEqual((definition["source"]["clause"], definition["source"]["page"]), ("2.1", 1))
        self.assertEqual(definition["source"]["quote"],
                         "construction of bituminous roads, excluding maintenance contracts.")
        self.assertEqual((note["note"], note["excluded_by"]), ("title_resembles_definition", []))

    def test_b_changed(self):
        _, _, base_rule, base_window = parsed()
        packet, definition, rule, window = parsed(extra_exclusion="strengthening works")
        note = E.title_note(definition, F.TITLE)
        self.assertEqual(definition["exclusions"], ["maintenance contracts", "strengthening works"])
        self.assertEqual(note["resembles"], ["construction of bituminous roads"])  # title still resembles
        self.assertEqual((note["note"], note["excluded_by"]), ("title_matches_exclusion", ["strengthening works"]))
        resurfacing = F.work("W7", "₹90 lakh", kind="strengthening of bituminous road")
        got = E.probe(rule, [resurfacing], definition, window)
        self.assertEqual(got["branches"]["P1"]["excluded"], {"W7": "excluded_type"})
        self.assertEqual(without(rule), without(base_rule))  # sibling clause 2.2 unchanged
        self.assertEqual(without(window), without(base_window))

    def test_a_replay(self):
        first = self.run_original()
        parsed(extra_exclusion="strengthening works")
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))


class TestR34_02(unittest.TestCase):
    """R34.02 A two-completed-works requirement keeps both its count and its completion condition."""

    def run_original(self):
        _, definition, rule, window = parsed()
        return rule, E.probe(rule, TWO_SMALL, definition, window)

    def test_a_original(self):
        rule, got = self.run_original()
        two = rule["branches"][1]
        self.assertEqual((two["count"], two["noun"], two["completion"]), (2, "similar works", "completed"))
        self.assertEqual(rule["branches"][0]["completion"], "completed")
        self.assertEqual((got["branches"]["P2"]["counted"], got["paths_reached"]), (["W1", "W2"], ["P2"]))

    def test_b_changed(self):
        base_rule, base = self.run_original()
        _, definition, rule, window = parsed()
        works = [F.work("W1", "₹55 lakh"), F.work("W2", "₹60 lakh", status="ongoing")]
        got = E.probe(rule, works, definition, window)
        self.assertEqual(got["branches"]["P2"], {"counted": ["W1"], "excluded": {"W2": "completion"},
                                                 "required": 2, "reached": False})
        self.assertEqual(got["paths_reached"], [])
        self.assertEqual(digest(rule), digest(base_rule))  # the rule itself retains count and completion
        self.assertIn("W1", base["branches"]["P2"]["counted"])  # sibling work counted in both runs

    def test_a_replay(self):
        first = self.run_original()
        _, definition, rule, window = parsed()
        E.probe(rule, [F.work("W2", "₹60 lakh", status="ongoing")], definition, window)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR34_03(unittest.TestCase):
    """R34.03 Two half-value contracts cannot meet a threshold set for each individual work."""

    def run_original(self):
        _, definition, rule, window = parsed()
        return E.probe(rule, TWO_SMALL, definition, window)

    def test_a_original(self):
        _, _, rule, _ = parsed()
        self.assertEqual(rule["branches"][1]["per_work"], {"token": "₹50 lakh", "currency": "INR", "scale": "lakh",
                                                           "decimal": "5000000", "scope": "per_work"})
        self.assertEqual(self.run_original()["branches"]["P2"]["reached"], True)

    def test_b_changed(self):
        base = self.run_original()
        _, definition, rule, window = parsed()
        split = [F.work("W1a", "₹27.5 lakh"), F.work("W1b", "₹27.5 lakh"), F.work("W2", "₹60 lakh")]
        got = E.probe(rule, split, definition, window)
        self.assertEqual(got["branches"]["P2"]["counted"], ["W2"])
        self.assertEqual(got["branches"]["P2"]["excluded"],
                         {"W1a": "below_per_work_minimum", "W1b": "below_per_work_minimum"})
        self.assertEqual((got["branches"]["P2"]["reached"], got["paths_reached"]), (False, []))
        self.assertEqual(got["branches"]["P1"]["counted"], base["branches"]["P1"]["counted"])  # sibling path
        self.assertIn("W2", base["branches"]["P2"]["counted"])

    def test_a_replay(self):
        first = self.run_original()
        _, definition, rule, window = parsed()
        E.probe(rule, [F.work("W1a", "₹27.5 lakh")], definition, window)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR34_04(unittest.TestCase):
    """R34.04 A republication leaves the lookback anchored to the original publication the clause names."""

    def test_a_original(self):
        _, definition, rule, window = parsed()
        self.assertEqual((window["state"], window["anchor"], window["start"], window["end"]),
                         ("resolved", "original_publication", "2019-04-10", "2026-04-10"))
        self.assertEqual((window["anchor_source"]["clause"], window["anchor_source"]["quote"]),
                         ("1.1", "NIT originally published on 10.04.2026"))
        early = E.probe(rule, [F.work("W5", "₹85 lakh", completed_on="2019-05-01")], definition, window)
        self.assertEqual(early["paths_reached"], ["P1"])

    def test_b_changed(self):
        packet, _, base_rule, base = parsed()
        moved, definition, rule, window = parsed(republished="10.06.2026")
        self.assertEqual(E.events(moved)["republication"]["date"], "2026-06-10")  # the change is real
        self.assertEqual(without(window), without(base))  # bounds and anchor citation unchanged
        early = E.probe(rule, [F.work("W5", "₹85 lakh", completed_on="2019-05-01")], definition, window)
        self.assertEqual(early["paths_reached"], ["P1"])
        self.assertEqual(without(rule), without(base_rule))  # sibling rule unchanged
        self.assertNotEqual(moved.sha, packet.sha)

    def test_a_replay(self):
        first = parsed()[3]
        parsed(republished="10.06.2026")
        self.assertEqual(digest(parsed()[3]), digest(first))


class TestR34_05(unittest.TestCase):
    """R34.05 One large work and two smaller works stay separate alternative paths under one OR."""

    def run_original(self):
        _, definition, rule, window = parsed()
        return rule, E.probe(rule, TWO_SMALL, definition, window)

    def test_a_original(self):
        rule, got = self.run_original()
        self.assertEqual((rule["op"], [(b["id"], b["count"], b["per_work"]["decimal"]) for b in rule["branches"]]),
                         ("OR", [("P1", 1, "8000000"), ("P2", 2, "5000000")]))
        self.assertEqual(got["paths_reached"], ["P2"])

    def test_b_changed(self):
        base_rule, _ = self.run_original()
        _, definition, rule, window = parsed()
        got = E.probe(rule, [F.work("W2", "₹60 lakh")], definition, window)
        self.assertEqual(got["branches"]["P1"]["excluded"], {"W2": "below_per_work_minimum"})
        self.assertEqual((got["branches"]["P2"]["counted"], got["branches"]["P2"]["reached"]), (["W2"], False))
        self.assertEqual(got["paths_reached"], [])
        large = E.probe(rule, [F.work("W9", "₹85 lakh")], definition, window)
        self.assertEqual(large["paths_reached"], ["P1"])  # sibling path still available on its own
        self.assertEqual(digest(rule), digest(base_rule))

    def test_a_replay(self):
        first = self.run_original()
        _, definition, rule, window = parsed()
        E.probe(rule, [F.work("W2", "₹60 lakh")], definition, window)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR34_1(unittest.TestCase):
    """R34-1 Works that fit neither path alone are not pooled across the ₹80 lakh and 2 x ₹50 lakh options."""

    def scenario(self, ledger):
        packet, definition, rule, window = parsed()
        mixed = [F.work("W1", "₹70 lakh"), F.work("W2", "₹45 lakh", completed_on="2023-02-01"),
                 F.work("W3", "₹95 lakh", kind="maintenance of bituminous road"),
                 F.work("W4", "₹85 lakh", completed_on="2018-12-31")]
        got = E.probe(rule, mixed, definition, window)
        large = E.probe(rule, [F.work("W9", "₹85 lakh")], definition, window)
        small = E.probe(rule, TWO_SMALL, definition, window)
        summary = {"mixed": got["paths_reached"], "large": large["paths_reached"], "small": small["paths_reached"]}
        ledger.record("diff", "R34-1", diff({"paths": small["paths_reached"]}, {"paths": large["paths_reached"]}))
        ledger.record("review", "R34-1", {"rule": rule["id"], "summary": summary, "reviewer": "pending"})
        return got, summary

    def test_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "review.jsonl")
            got, summary = self.scenario(ledger)
            self.assertEqual(summary, {"mixed": [], "large": ["P1"], "small": ["P2"]})
            self.assertEqual(got["branches"]["P1"]["excluded"],
                             {"W1": "below_per_work_minimum", "W2": "below_per_work_minimum",
                              "W3": "excluded_type", "W4": "outside_window"})
            self.assertEqual(got["branches"]["P2"]["counted"], ["W1"])  # 70 + 45 lakh is never pooled
            again, summary2 = self.scenario(ledger)
            self.assertEqual((digest(again), summary2), (digest(got), summary))
            self.assertEqual([r["kind"] for r in ledger.rows()], ["diff", "review"])  # replay adds nothing


if __name__ == "__main__":
    unittest.main()
