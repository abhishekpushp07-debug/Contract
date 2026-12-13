"""Boundary decisions spanning dated editions of a register."""

from copy import deepcopy
import unittest

from gazetteer import apply_reference_release
from gazetteer.examples import fixture


FORMER = "state:11/municipality:M"
WEST = "state:11/municipality:M2"
EAST = "state:11/municipality:M1"
WARD = "state:11/ward:W"


def transfer():
    """One edition ends the ward. The next edition supplies only its new version."""
    panel = fixture(20)
    older, newer = panel["releases"]
    older.update(published="2025-03-01", downloaded="2025-03-02")
    newer.update(published="2025-04-01", downloaded="2025-04-02")
    older["records"] = deepcopy(newer["records"][:-1])
    newer["records"] = [r for r in newer["records"] if r["key"] != WARD or "end" not in r]
    return panel


def record(edition, key):
    return next(r for r in edition["records"] if r["key"] == key)


class Transfers(unittest.TestCase):
    def test_adjacent_editions_equal_repeated_history(self):
        panel = transfer()
        older, newer = panel["releases"]
        separate = apply_reference_release(panel)
        old, current = separate["results"]
        self.assertEqual(old["status"], "unmapped")
        self.assertEqual((current["status"], current["city"], current["key"]), ("review", None, None))
        self.assertEqual(current["withheld"], [dict(key=WARD, reason="boundary_review")])
        self.assertEqual(separate["diffs"][0]["boundary_reviews"], [
            dict(key=WARD, old_parent=FORMER, new_parent=WEST,
                 start="2025-04-01", end=None, evidence=None)])
        newer["records"].append(deepcopy(record(older, WARD)))
        repeated = apply_reference_release(panel)
        self.assertEqual(repeated["diffs"], separate["diffs"])
        self.assertEqual(repeated["warnings"], separate["warnings"])
        self.assertEqual(repeated["results"][0]["city"], FORMER)
        self.assertEqual(repeated["results"][1]["status"], "review")

    def test_old_edition_only_retirement_and_later_review(self):
        panel = transfer()
        older, newer = panel["releases"]
        newer["records"].remove(record(newer, FORMER))
        confirmed = deepcopy(newer)
        confirmed.update(id="C", published="2025-04-03", downloaded="2025-04-04")
        record(confirmed, WARD)["boundary_review"] = "approval-63"
        panel["releases"].insert(0, confirmed)
        result = apply_reference_release(panel)
        self.assertEqual(result["results"][1]["city"], WEST)
        self.assertEqual(result["warnings"], [])
        panel["pin"] = "B"
        pending = apply_reference_release(panel)
        self.assertEqual(pending["results"][1]["status"], "review")
        self.assertEqual(pending["diffs"][0]["boundary_reviews"][0]["evidence"], None)
        panel["pin"] = "A"
        prior = apply_reference_release(panel)
        self.assertEqual(prior["results"][0]["city"], FORMER)
        self.assertEqual(prior["results"][1]["status"], "unmapped")
        self.assertEqual(prior["warnings"], [])

    def test_review_reference_on_new_version(self):
        panel = transfer()
        older, newer = panel["releases"]
        record(older, WARD)["boundary_review"] = "historic-approval"
        self.assertEqual(apply_reference_release(panel)["results"][1]["status"], "review")
        record(newer, WARD)["boundary_review"] = "assignment-245"
        result = apply_reference_release(panel)
        self.assertEqual(result["results"][1]["city"], WEST)
        self.assertEqual(result["diffs"][0]["boundary_reviews"][0]["evidence"], "assignment-245")

    def test_order_preserved_without_recycling_or_semantic_change(self):
        panel = transfer()
        newer = panel["releases"][1]
        record(newer, FORMER)["successors"].reverse()
        result = apply_reference_release(panel)
        self.assertEqual(result["archive"], panel["releases"])
        self.assertEqual(record(result["archive"][0], FORMER)["successors"], [EAST, WEST])
        self.assertEqual(record(result["archive"][1], FORMER)["successors"], [WEST, EAST])
        self.assertEqual(result["diffs"][0]["changed"], [WARD])
        self.assertEqual(result["results"][1]["status"], "review")
        record(newer, FORMER)["successors"].pop()
        with self.assertRaisesRegex(ValueError, "recycled_code"):
            apply_reference_release(panel)

    def test_no_future_split_applied_to_earlier_move(self):
        panel = fixture(20)
        panel["releases"].pop(0)
        edition = panel["releases"][0]
        record(edition, WARD)["end"] = "2025-01-31"
        independent = dict(record(edition, WEST), key="state:11/municipality:Q", start="2024-01-01")
        edition["records"][-1].update(start="2025-02-01", parent=independent["key"])
        edition["records"].append(independent)
        panel["queries"][0]["date"] = "2025-02-01"
        result = apply_reference_release(panel)
        self.assertEqual(result["results"][0]["city"], independent["key"])
        self.assertFalse(result["warnings"])

    def test_withdrawn_edition_cannot_supply_ward_history(self):
        panel = transfer()
        panel["releases"][0]["status"] = "withdrawn"
        result = apply_reference_release(panel)
        self.assertEqual(result["results"][1]["city"], WEST)
        self.assertEqual(result["diffs"], [])
        self.assertEqual(result["warnings"], [dict(release="A", reason="withdrawn")])
