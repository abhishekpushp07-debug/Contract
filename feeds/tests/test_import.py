from base64 import b64encode
from copy import deepcopy
from gzip import compress
from hashlib import sha256
import unittest
from unittest.mock import patch

from feeds import import_batches, read_history
from feeds.examples import agreement, delivery, example, notice, sample
from feeds.proofs import prove


class ScopeTests(unittest.TestCase):
    def test_no_body_read_when_permissions_fail(self):
        for change in ("missing", "expired", "wrong_contract", "wrong_owner", "not_yet_observed"):
            with self.subTest(change=change), patch("feeds.pipeline.b64decode") as unpack:
                panel = example(17)
                terms = panel["snapshots"][0]
                if change == "missing":
                    terms["rules"].pop(0)
                elif change == "expired":
                    terms["rules"][1]["days"] = 5
                elif change == "wrong_contract":
                    terms["rules"][0]["contract"] = "other"
                elif change == "wrong_owner":
                    terms["rules"][0]["owner"] = "Other Agency"
                else:
                    terms["observed_at"] = "2026-06-07T00:00:00Z"
                report = import_batches(panel)
                unpack.assert_not_called()
                self.assertEqual((report["status"], report["records"]), ("blocked", []))
                self.assertFalse(report["redistribution"])
                self.assertNotIn("filename", report["deliveries"][0])

    def test_grant_cannot_bridge_gap(self):
        panel = example(1)
        first = panel["snapshots"][0]
        second = deepcopy(first)
        third = deepcopy(first)
        second.update(id="s2", previous="terms", observed_at="2026-06-02T00:00:00Z")
        second["rules"][1]["contract"] = "unrelated"
        third.update(id="s3", previous="s2", observed_at="2026-06-03T00:00:00Z")
        panel["snapshots"].extend([second, third])
        self.assertEqual(import_batches(panel)["status"], "blocked")

    def test_reject_wrong_scope_or_unverified_selector(self):
        for target, field in (("agreement", "tenant"), ("agreement", "selector"),
                              ("sample", "issuer_tenant"), ("sample", "product")):
            panel = example(26)
            panel[target][field] = "south"
            with self.assertRaises(ValueError):
                import_batches(panel)
        panel = example(1)
        panel["deliveries"][0]["source_key"] = "south"
        with self.assertRaises(ValueError):
            import_batches(panel)

    def test_reject_foreign_issuer_and_unsafe_issuer_url(self):
        for updates in [dict(official_source="Other"), dict(issuer_tenant="other"),
                        dict(original_url="https://other.example/t"),
                        dict(original_url="https://water.example/t?bad=1")]:
            panel = agreement()
            delivery(panel, [notice(**updates)])
            result = import_batches(panel)
            self.assertEqual(result["deliveries"][0]["field"], next(iter(updates)))
            self.assertEqual(result["records"], [])
            self.assertNotIn("?bad", str(result))


class BatchTests(unittest.TestCase):
    def test_corrupt_or_excessive_bodies(self):
        for body in (b"\xff", b"\x1f\x8b", compress(b"0" * 524289), compress(b"a") + compress(b"b"),
                     b'{"columns":[],"columns":[],"rows":[]}'):
            panel = example(1)
            panel["deliveries"][0].update(body_b64=b64encode(body).decode(), sha256=sha256(body).hexdigest())
            report = import_batches(panel)
            self.assertEqual(report["deliveries"][0]["code"], "invalid_file")
            self.assertEqual(report["records"], [])

    def test_reject_extra_field_or_unlicensed_schema(self):
        panel = agreement()
        delivery(panel, [notice(extra="unsupported")], fmt="csv")
        self.assertEqual(import_batches(panel)["deliveries"][0]["code"], "header_mismatch")
        panel = example(24)
        panel["agreement"]["schemas"] = ["v1"]
        self.assertEqual(import_batches(panel)["deliveries"][0]["code"], "schema_review")

    def test_empty_table_never_withdraws(self):
        panel = example(1)
        delivery(panel, [], sequence=13, day=2)
        report = import_batches(panel)
        self.assertEqual(report["deliveries"][1]["status"], "unchanged")
        self.assertFalse(report["records"][0]["versions"][-1]["withdrawn"])

    def test_exact_replay_then_deadline_correction(self):
        panel = agreement()
        panel["first_sequence"] = 73
        first = notice(87, title="Intake gate", emd=None, lot="03")
        other = notice(87, lot="04", emd="0")
        batch = delivery(panel, [first, other], sequence=73, fmt="csv")
        panel["deliveries"].append(dict(batch, received_at="2026-06-01T15:15:00Z"))
        later = dict(first, deadline="2026-08-03T00:00:00Z", visible_at="2026-06-03T01:45:00Z")
        delivery(panel, [other, later], sequence=74, day=3, fmt="csv", gzip=True)
        report = import_batches(panel)
        self.assertEqual([b["status"] for b in report["deliveries"]], ["applied", "duplicate", "applied"])
        changes = report["deliveries"][-1]["changes"]
        self.assertEqual(len(changes), 1)
        self.assertEqual([changes[0][k] for k in ("kind", "supplier_id", "official_id", "lot")],
                         ["corrected", "S087", "W/087/2026-27", "03"])
        key = panel["agreement"]["source_key"]
        history = read_history(report, key, "S087", "03")
        self.assertEqual(len(history), 2)
        self.assertNotEqual(history[0]["evidence"]["sha256"], history[1]["evidence"]["sha256"])
        self.assertIsNone(history[1]["emd"])
        self.assertEqual(history[1]["lag_seconds"], 26100)
        self.assertEqual(read_history(report, key, "S087", "04")[0]["emd"]["paise"], 0)
        self.assertFalse(read_history(report, "another", "S087", "03"))

    def test_no_partial_commit(self):
        for bad in (notice(3, amount=[["oops"]]), notice(1, supplier_id="rebound"),
                    notice(4, supplier_id="S001"), notice(4, action="withdraw"), notice(2)):
            panel = example(1)
            delivery(panel, [notice(2), bad], sequence=13, day=2)
            result = import_batches(panel)
            self.assertEqual(result["status"], "review")
            self.assertEqual(result["next_sequence"], 13)
            self.assertEqual(len(result["records"]), 1)
            self.assertFalse(result["deliveries"][1]["changes"])

    def test_same_sequence_change_conflict_and_unchanged_later_snapshot(self):
        panel = example(1)
        delivery(panel, [notice(2)], sequence=12, day=2)
        delivery(panel, [notice()], sequence=13, day=3)
        result = import_batches(panel)
        self.assertEqual(result["deliveries"][1]["code"], "sequence_conflict")
        self.assertEqual(result["deliveries"][2]["status"], "unchanged")
        self.assertEqual(len(result["records"]), 1)

    def test_explicit_restore_only(self):
        panel = example(16)
        restored = notice(visible_at="2026-06-03T01:00:00Z")
        delivery(panel, [restored], sequence=14, day=3)
        self.assertEqual(import_batches(panel)["deliveries"][2]["code"], "invalid_transition")
        panel["deliveries"].pop()
        delivery(panel, [dict(restored, action="restore")], sequence=14, day=3)
        report = import_batches(panel)
        self.assertEqual([v["withdrawn"] for v in report["records"][0]["versions"]], [False, True, False])
        self.assertEqual(len(report["records"][1]["versions"]), 1)

    def test_reference_window_lots_and_unknown_attachments(self):
        panel = agreement()
        delivery(panel, [notice(3, attachments=None), notice(3, lot="02"), notice(4),
                         notice(5, visible_at="2026-05-31T20:00:00Z")])
        sample(panel, [3, 4, 5], ["SBD"])
        quality = import_batches(panel)["quality"]
        self.assertEqual((quality["intersection"], quality["union"]), (2, 3))
        self.assertEqual(quality["missing_ids"], ["W/005/2026-27"])
        self.assertIsNone(quality["missing_file_count"])
        self.assertEqual(quality["unknown_attachments"], [dict(official_id="W/003/2026-27", lot="01")])
        panel["deliveries"][0]["sha256"] = "1" * 64
        self.assertIsNone(import_batches(panel)["quality"])

    def test_historical_sample_ignores_later_correction(self):
        panel = example(1)
        sample(panel, [1], ["SBD"])
        panel["sample"].update(end="2026-06-02T00:00:00Z", observed_at="2026-06-02T12:00:00Z")
        before = import_batches(panel)["quality"]
        delivery(panel, [notice(visible_at="2026-06-03T05:00:00Z", attachments=[])],
                 sequence=13, day=3)
        result = import_batches(panel)
        self.assertEqual(result["quality"], before)
        self.assertEqual(len(result["records"][0]["versions"]), 2)

    def test_sample_excludes_late_receipt_even_for_old_source_observation(self):
        panel = example(1)
        # Both the original notice and a corrected file list predate the audit.
        # The correction and a new lot reach the operator only after the audit.
        batch = delivery(panel, [notice(attachments=["SBD", "BOQ"]), notice(2, attachments=["BOQ"])],
                         sequence=13, day=2)
        batch["received_at"] = "2026-06-06T01:00:01Z"
        sample(panel, [1, 2], ["BOQ"])
        result = import_batches(panel)
        self.assertEqual(result["quality"]["missing_ids"], ["W/002/2026-27"])
        self.assertEqual(result["quality"]["missing_file_count"], 2)
        evidence = result["records"][0]["versions"][-1]["evidence"]
        self.assertEqual(evidence["observed_at"], "2026-06-02T08:00:00Z")
        self.assertEqual(evidence["received_at"], "2026-06-06T01:00:01Z")
        panel["sample"]["observed_at"] = batch["received_at"]
        quality = import_batches(panel)["quality"]
        self.assertEqual((quality["intersection"], quality["missing_file_count"]), (2, 0))

    def test_withdrawal_and_restore_respect_sample_cutoff(self):
        panel = example(1)
        sample(panel, [1], ["SBD"])
        panel["sample"]["end"] = "2026-06-04T00:00:00Z"
        withdrawal = delivery(panel, [notice(action="withdraw", visible_at="2026-06-02T05:00:00Z")],
                              sequence=13, day=2)
        withdrawal["received_at"] = "2026-06-04T11:00:00Z"
        restore = delivery(panel, [notice(action="restore", visible_at="2026-06-03T06:00:00Z")],
                           sequence=14, day=3)
        restore["received_at"] = "2026-06-04T12:00:00Z"
        for time, count in (("10:59:59", 1), ("11:00:00", 0), ("11:59:59", 0), ("12:00:00", 1)):
            panel["sample"]["observed_at"] = f"2026-06-04T{time}Z"
            quality = import_batches(panel)["quality"]
            self.assertEqual((quality["intersection"], quality["missing_file_count"]), (count, 1-count))

    def test_cases(self):
        for n in range(1, 27):
            with self.subTest(case=n):
                result = prove(n)
                self.assertEqual(result["pocket"], f"C027.{n if n <= 5 else n-1:02}")
                self.assertTrue(result["mutation_detected"])
