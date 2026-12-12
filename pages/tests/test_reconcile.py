"""Independent reconciliation checks, including the capped parent and 400-row union."""
from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from pages import reconcile
from pages.evidence import digest
from pages.fixtures import batch, capture, fixture, listing, panel, partitioned, row
from pages.proofs import prove


def replace_body(capture, **changes):
    capture["body"].update(changes)
    capture["sha256"] = digest(capture["body"])


class PartitionExit(unittest.TestCase):
    def setUp(self):
        self.data = partitioned(days=5, each=80, limit=100)
        self.parts = self.data["partitions"]

    def incomplete(self, sample):
        decision = reconcile(sample)
        self.assertFalse(decision["complete"])
        self.assertIsNone(decision["proof"])
        self.assertTrue(decision["gaps"])
        return decision

    def test_only_full_union_completes(self):
        for count in range(5):
            with self.subTest(count=count):
                partial = dict(self.data, partitions=self.parts[:count])
                decision = self.incomplete(partial)
                self.assertEqual(decision["distinct"], 80 * count if count else 100)
        decision = reconcile(self.data)
        self.assertTrue(decision["complete"])
        self.assertEqual(len(decision["proof"]["boundaries"]), 5)
        self.assertEqual(decision["window"]["total"]["value"], 400)
        self.assertEqual(decision["window"]["distinct"], 100)
        self.assertFalse(decision["window"]["complete"])
        self.assertEqual(decision["distinct"], 400)
        self.assertEqual(set(decision["canonical_ids"]), {f"N{i:04}" for i in range(400)})
        self.assertFalse(decision["gaps"])

    def test_missing_one_even_when_every_child_verified(self):
        capture = self.parts[0][0]
        replace_body(capture, total=79, rows=capture["body"]["rows"][:-1])
        result = self.incomplete(self.data)
        self.assertTrue(all(item["complete"] for item in result["partitions"]))
        self.assertEqual(result["shortfall"], 1)
        self.assertEqual(result["distinct"], 399)

    def test_400_rows_but_only_399_ids(self):
        capture = self.parts[1][0]
        items = capture["body"]["rows"]
        replace_body(capture, rows=items[:-1] + [items[-2]])
        result = self.incomplete(self.data)
        self.assertEqual(result["distinct"], 399)
        self.assertIn("duplicate_id", result["partitions"][1]["warnings"])

    def test_balanced_substitution_in_parent_prefix(self):
        capture = self.parts[-1][0]
        entries = capture["body"]["rows"]
        replace_body(capture, rows=entries[:-1] + [row("Z", "2026-04-02")])
        result = self.incomplete(self.data)
        self.assertEqual(result["distinct"], 400)
        self.assertIn("missing_parent_id", result["warnings"])

    def test_reused_partition_and_gap(self):
        self.parts[1] = deepcopy(self.parts[0])
        decision = self.incomplete(self.data)
        self.assertEqual(decision["distinct"], 320)
        self.assertIn("duplicate_partition", decision["gaps"][0]["reasons"])
        self.assertEqual(decision["gaps"][1]["start"], "2026-03-30")

    def test_same_count_with_inconsistent_order_across_scopes(self):
        capture = self.data["window"][0]
        entries = capture["body"]["rows"]
        replace_body(capture, rows=entries[1:])
        decision = self.incomplete(self.data)
        self.assertEqual(decision["distinct"], 400)
        self.assertIn("partition_prefix_mismatch", decision["warnings"])

    def test_400_ids_unknown_or_changed_evidence(self):
        for change in [dict(total=None), dict(total="80+"), dict(snapshot=None),
                       dict(snapshot="other"), dict(cap=None), dict(terminal=False),
                       dict(status="open"), dict(status=None), dict(partition_by=None)]:
            with self.subTest(change=change):
                sample = deepcopy(self.data)
                replace_body(sample["partitions"][3][0], **change)
                decision = self.incomplete(sample)
                self.assertEqual(decision["distinct"], 400)
                self.assertEqual(decision["gaps"][0]["start"], "2026-04-01")
        for change in [dict(total=None), dict(total="400+"), dict(snapshot=None),
                       dict(status=None), dict(order="oldest")]:
            sample = deepcopy(self.data)
            replace_body(sample["window"][0], **change)
            self.incomplete(sample)


class Observations(unittest.TestCase):
    def test_all_checks_are_ordinary_journals(self):
        with patch("socket.socket", side_effect=AssertionError), \
                patch("socket.getaddrinfo", side_effect=AssertionError):
            for n in range(1, 27):
                with self.subTest(n=n):
                    proof = prove(n)
                    self.assertEqual(proof["decision"], reconcile(proof["fixture"]))
                    self.assertEqual(proof["pocket"], f"C028.{n - (n > 5):02}")
                    self.assertTrue(proof["mutation_detected"])
                    self.assertFalse(proof["decision"]["fetch_allowed"])

    def test_empty_listing_needs_explicit_total_terminal_and_snapshot(self):
        complete = panel([capture([])])
        self.assertTrue(reconcile(complete)["complete"])
        for change in [dict(total=None), dict(snapshot=None), dict(terminal=False), dict(cap=None)]:
            sample = deepcopy(complete)
            replace_body(sample["window"][0], **change)
            self.assertFalse(reconcile(sample)["complete"])

    def test_cursor_chain_without_token_export(self):
        token = "synthetic-page-token"
        first = capture([row("001")], 2, mode="cursor", next_token=token, terminal=False)
        second = capture([row("1")], 2, mode="cursor", token=token, number=2, at=2)
        result = reconcile(panel([first, second]))
        self.assertTrue(result["complete"])
        self.assertEqual(result["canonical_ids"], ["001", "1"])
        self.assertNotIn(token, json.dumps(result))
        self.assertEqual(result["window"]["pages"][0]["next_sha256"], sha256(token.encode()).hexdigest())
        replace_body(second, token="unrelated")
        self.assertIn("broken_cursor", reconcile(panel([first, second]))["warnings"])

    def test_earliest_first_and_reversed_ties(self):
        ordered = [row("X", time="06:00:00"), row("A"), row("Z")]
        data = panel(listing([ordered[:1], ordered[1:]], order="oldest"))
        self.assertEqual(reconcile(data)["canonical_ids"], ["X", "A", "Z"])
        replace_body(data["window"][1], rows=ordered[2:]+ordered[1:2])
        self.assertIn("order_reversal", reconcile(data)["warnings"])

    def test_overlap_requires_agreement_even_if_distinct_count_matches(self):
        sample = fixture(16)
        first = sample["partitions"][0][0]
        replace_body(first, rows=first["body"]["rows"][1:], total=1)
        result = reconcile(sample)
        self.assertEqual(result["distinct"], 4)
        self.assertIn("overlap_disagreement", result["warnings"])
        self.assertFalse(result["complete"])

    def test_overlap_requires_same_issue_and_title(self):
        sample = fixture(16)
        first = sample["partitions"][0][0]
        first["body"]["rows"][0] = row("Y", "2026-03-30", "08:30:00")
        replace_body(first)
        self.assertIn("conflicting_id", reconcile(sample)["warnings"])

    def test_boundary_change_forces_full_restart(self):
        sample = fixture(24)
        replace_body(sample["checkpoint"]["tests"][1], rows=[row("missing")])
        decision = reconcile(sample)
        self.assertEqual(decision["window"]["resume"]["from_page"], 1)
        self.assertFalse(decision["window"]["resume"]["tested"])
        self.assertIn("boundary_changed", decision["warnings"])

    def test_nominal_scan_alone_misses_boundary(self):
        data = fixture(20)
        data["window"] = data["previous"].pop()
        decision = reconcile(data)
        self.assertFalse(decision["complete"])
        self.assertEqual(decision["changes"]["missing"], ["D-004"])
        self.assertIn("changed_snapshot", decision["warnings"])
        self.assertEqual(decision["cancellations"], [])

    def test_scope_digest_chronology_and_permission(self):
        for bad in [dict(source_key="different"), dict(sha256="0" * 64),
                    dict(url="https://harbor.example/other"), dict(processed_at="2000-01-01T00:00:00Z")]:
            data = fixture(14)
            data["partitions"][1][0].update(bad)
            with self.assertRaises(ValueError):
                reconcile(data)
        for bad in [dict(access="restricted"), dict(size=True), dict(total=False), dict(cap=0),
                    dict(status="unsupported"), dict(start="2026-04-01"), dict(size=1001),
                    dict(rows=[row("X", "2026-02-28")]), dict(terminal=1)]:
            data = fixture(1)
            replace_body(data["window"][0], **bad)
            with self.assertRaises(ValueError):
                reconcile(data)
        for key in ("selector", "tenant", "buyer", "source_id"):
            data = fixture(1)
            data["request"][key] = "other"
            with self.assertRaises(ValueError):
                reconcile(data)

    def test_capped_single_day_or_no_supported_partition_field(self):
        data = panel([capture(batch(3), cap=3)])
        self.assertFalse(reconcile(data)["complete"])
        self.assertEqual(reconcile(data)["plan"]["scheduled"], [])
        data = fixture(13)
        replace_body(data["window"][0], partition_by=None)
        self.assertEqual(reconcile(data)["plan"]["scheduled"], [])
        self.assertFalse(reconcile(data)["complete"])

    def test_pagination_evidence_cannot_be_skipped(self):
        for bad, warning in [(dict(number=3), "page_discontinuity"),
                             (dict(size=1), "size_exceeded"), (dict(terminal=False), "no_terminal")]:
            data = fixture(1)
            replace_body(data["window"][0], **bad)
            self.assertIn(warning, reconcile(data)["warnings"])
