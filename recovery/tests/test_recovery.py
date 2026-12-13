import concurrent.futures
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dispatch import alert_key
from identity.model import encode
from recovery import replay, restore, validate
from recovery.cli import CASES, REPORT, _write, main
from recovery.fixtures import fixture, repin
from recovery.proofs import prove
from revisions.model import digest


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = fixture(8)

    def setUp(self):
        self.p = deepcopy(self.template)
        self.ops = self.p["operations"]
        self.tail = self.p["tail"]

    def hold(self, reason, *, update=True):
        if update:
            self.p["tail_sha256"] = digest(self.tail)
        r = restore(self.p)
        self.assertIn(reason, r["blockers"])
        self.assertFalse(r["drill_signed_off"])
        self.assertFalse(r["resume_alerts"])
        self.assertEqual([], r["resume_keys"])
        self.assertEqual([], r["acquisition"]["batch"])
        return r

    def test_recover_current_job_and_protect_source(self):
        self.p["scope"]["job"] = self.p["backup"]["scope"]["job"] = "new-run"
        first, last = self.p["backup"]["files"][0], self.tail["newer"][0]
        first["scope"]["job"] = last["scope"]["job"] = "new-run"
        q = self.ops["queues"][0]
        q.update(verified=21, attempted=22)
        self.tail["registry"][0].update(committed=21)
        repin(self.p)
        old = encode(self.p)
        r = restore(self.p)
        self.assertEqual(old, encode(self.p))
        self.assertTrue(r["drill_signed_off"])
        self.assertEqual(22, r["acquisition"]["batch"][0]["retry_page"])
        self.assertEqual(r["database"]["source_before"], r["database"]["source_after"])
        self.assertEqual([1, 2], r["search"]["sampled_revisions"])
        self.assertEqual(len(r["resume_keys"]), 1)
        self.assertEqual(0, r["evidence"]["mismatched_links"])
        self.assertEqual(0, r["dispatch"]["duplicate_deliveries"])
        self.assertNotIn("body_b64", encode(r))
        self.assertNotIn("https://", encode(r))
        self.assertTrue(validate(self.p, r))
        r["resume_alerts"] = 1
        with self.assertRaises(ValueError):
            validate(self.p, r)

    def test_cutoff_and_dependency(self):
        self.ops["available"].remove("kms")
        self.assertNotIn("database", self.hold("missing_dependency"))
        self.tail["through"] = self.ops["clock"]["boot"]
        with self.assertRaises(ValueError):
            restore(repin(self.p))

    def test_wrong_key_and_modified_snapshot(self):
        self.p["key_trials"][0].update(key_ref="retired")
        self.assertNotIn("database", self.hold("decryption_unverified"))
        self.p["backup"]["files"].clear()
        self.assertNotIn("database", self.hold("missing_or_invalid_marker"))

    def test_wrong_scope_or_tenant(self):
        self.tail["newer"][0]["scope"]["tenant"] = "west"
        with self.assertRaises(ValueError):
            restore(repin(self.p))
        self.p["backup"]["scope"]["tenant"] = "west"
        with self.assertRaises(ValueError):
            restore(repin(self.p))

    def test_damage_and_changed_evidence(self):
        self.tail["newer"][0]["source"]["body_b64"] = "YQ=="
        self.assertNotIn("database", self.hold("unverified_tail", update=False))
        with self.assertRaises(ValueError):
            restore(repin(self.p))

    def test_crossed_links(self):
        old, new = self.tail["links"]
        old["file"], old["boq_sha256"] = new["file"], new["boq_sha256"]
        report = self.hold("mismatched_links")
        self.assertEqual(report["evidence"]["unlinked_files"], ["H1"])
        self.assertIn("H2", report["versions"]["post_checkpoint"])

    def test_incomplete_and_expired_permissions(self):
        self.tail["registry"][0]["expires"] = self.tail["through"]
        self.hold("approval_expired_or_missing")
        self.tail["registry"].clear()
        self.hold("source_not_authorized")

    def test_deadline_checks(self):
        self.tail["links"][1]["deadline"] = "2026-05-17T14:01"
        self.hold("mismatched_links")
        self.tail["dispatch"]["jobs"][1]["deadline"] = "2026-05-17T09:31:00Z"
        with self.assertRaises(ValueError):
            restore(repin(self.p))

    def test_verified_second_precision(self):
        self.ops["clock"]["outage"] = "2026-04-08T00:10:01Z"
        self.ops["targets"]["metadata"] = 10
        metrics = self.hold("metadata_objective_missed")["measured"]
        self.assertEqual(metrics["objectives"]["metadata"]["over_seconds"], 1)

    def test_lost_provider_receipt(self):
        self.tail["dispatch"]["receipts"].clear()
        r = self.hold("unreconciled_transport")
        self.assertEqual("reconcile", r["dispatch"]["decisions"][0]["status"])

    def test_duplicate_and_incomplete_transport_records(self):
        self.tail["transport_audit"][0]["provider_ids"].append("Y")
        r = self.hold("duplicate_delivery")
        self.assertEqual(r["dispatch"]["duplicate_deliveries"], 1)
        self.tail["transport_audit"].clear()
        self.hold("unreconciled_transport")

    def test_stale_queue_cursor_and_budget(self):
        self.ops["queues"][0].update(budget=4, verified=8, attempted=9)
        report = self.hold("cursor_unverified")
        self.assertIn("source_not_authorized", report["blockers"])

    def test_conflicting_replay(self):
        altered = deepcopy(self.tail["wal"][0])
        altered["watches"].clear()
        self.tail["wal"].append(altered)
        with self.assertRaises(ValueError):
            restore(repin(self.p))

    def _remove_later_watch(self, *, attempted=False):
        later, = self.tail["wal"]
        later["watches"].clear()
        self.tail["links"][1]["request_sha256"] = digest(later)
        intent = self.tail["dispatch"]
        intent["jobs"].pop()
        self.tail["transport_audit"].pop()
        if not attempted:
            intent["jobs"][0]["runs"].clear()
            intent["receipts"].clear()
            self.tail["transport_audit"][0]["provider_ids"].clear()
        repin(self.p)
        return intent

    def test_unwatched_deadline_supersedes_pending_reminder(self):
        self._remove_later_watch()
        report = restore(self.p)
        self.assertEqual(report["search"]["sampled_revisions"], [1, 2])
        self.assertEqual(report["dispatch"]["latest_revision"], 2)
        reminder, = report["dispatch"]["decisions"]
        self.assertEqual((reminder["revision"], reminder["status"], reminder["action"]),
                         (1, "superseded", "hold"))
        self.assertFalse(report["resume_keys"])
        reversed_keys = json.loads(encode(self.p), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
        self.assertEqual(encode(report), encode(replay(reversed_keys)))

    def test_still_current_reminder_eligible(self):
        self._remove_later_watch()
        self.tail.update(wal=[], newer=[], links=self.tail["links"][:1])
        report = restore(repin(self.p))
        reminder, = report["dispatch"]["decisions"]
        self.assertEqual((reminder["revision"], report["dispatch"]["latest_revision"]), (1, 1))
        self.assertEqual(report["resume_keys"], [reminder["key"]])

    def test_unwatched_revision_preserves_past_attempt_and_late_confirmation(self):
        intent = self._remove_later_watch(attempted=True)
        accepted, = intent["receipts"]
        delivered = dict(accepted, result="delivered", at="2026-04-08T01:30:00Z")
        intent["receipts"].append(delivered)
        report = restore(repin(self.p))
        row, = report["dispatch"]["decisions"]
        self.assertEqual(row["receipts"], [accepted, delivered])
        self.assertEqual((row["status"], row["action"]), ("delivered", "suppress_prior_acceptance"))
        self.assertFalse(report["resume_keys"])
        intent["receipts"].clear()
        self.hold("unreconciled_transport")

    def test_retry_at_unwatched_revision_is_suppressed(self):
        intent = self._remove_later_watch()
        intent["jobs"][0]["runs"] = [
            dict(at="2026-04-08T00:59:00Z", outcome="unavailable"),
            dict(at="2026-04-08T01:00:00Z", outcome="accepted", provider_id="unsafe"),
        ]
        report = restore(repin(self.p))
        row, = report["dispatch"]["decisions"]
        self.assertEqual((row["status"], row["attempts"], row["provider_id"]), ("superseded", 1, None))
        self.assertFalse(report["resume_keys"])

    def test_caller_cannot_substitute_dispatch_history(self):
        self._remove_later_watch()["updates"] = []
        with self.assertRaises(ValueError):
            restore(repin(self.p))

    def test_other_subscriber(self):
        audit = self.tail["transport_audit"]
        dispatch = self.tail["dispatch"]
        for request, link in zip(self.p["backup"]["requests"] + self.tail["wal"], self.tail["links"]):
            request["watches"].append(dict(request["watches"][0], watcher="Other"))
            link["request_sha256"] = digest(request)
        dispatch["subscriptions"].append(dict(dispatch["subscriptions"][0], subscriber="Other"))
        job = dict(dispatch["jobs"][1], subscriber="Other")
        k = alert_key("east", "Other", "email", job["tender"], job["lot"], job["at"])
        dispatch["jobs"].append(job)
        audit.append(dict(key=k, provider_ids=[]))
        self.tail["deletions"].append(dict(subscriber="S9", at="2026-04-08T00:50:00Z"))
        repin(self.p)
        self.hold("incomplete_outbox_reconciliation")
        old = dict(dispatch["jobs"][0], subscriber="Other", runs=[])
        dispatch["jobs"].append(old)
        audit.append(dict(key=alert_key("east", "Other", "email", old["tender"], old["lot"], old["at"]),
                          provider_ids=[]))
        self.assertEqual([k], restore(repin(self.p))["resume_keys"])

    def test_neither_region_or_operator(self):
        self.ops["regions"]["disabled"] = ["A", "B"]
        self.ops["on_duty"] = []
        self.assertIn("no_operator", self.hold("no_verified_region")["blockers"])

    def test_overlapping_worker_lease(self):
        self.ops["regions"]["lease_until"] = "2026-04-08T03:00:00Z"
        self.hold("unexpired_lease")

    def test_deletion_before_recorded_attempt(self):
        self.tail["deletions"] = [dict(subscriber="S9", at="2026-04-07T23:40:00Z")]
        r = self.hold("attempt_after_deletion")
        self.assertEqual(0, r["dispatch"]["active_routes"])

    def test_changed_rights(self):
        self.tail["newer"][0].update(zone="restricted")
        self.hold("mismatched_links")

    def test_bad_inputs(self):
        for value in (False, [], None, {}, dict(extra="a" * 1048576), {"rows": [1] * 2049},
                      dict(self.p, unsupported=True), dict(self.p, operations=None)):
            with self.assertRaises(ValueError):
                restore(value)
        self.ops["queues"][0]["budget"] = True
        with self.assertRaises(ValueError):
            restore(self.p)

    def test_persisted_input_and_reversed_objects(self):
        self.assertEqual(CASES["C086.04"], (4, 5))
        self.assertEqual(CASES["C086.25"], (26,))
        with TemporaryDirectory() as name, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            root = Path(name)
            sample = prove(11)
            _write(root, sample)
            path = root / REPORT
            data = json.loads(path.read_bytes(), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
            self.assertEqual(encode(replay(data["fixture"])), encode(data["decision"]))
            raw = encode(data["fixture"])
            self.assertEqual(sha256(raw.encode()).hexdigest(), sample["input_sha256"])
            src, out = root / "input", root / "private"
            src.write_text(raw)
            args = ["recovery", "restore", "--input", str(src), "--out", str(out)]
            self.assertEqual(main(args), 0)
            self.assertEqual(json.loads((out / REPORT).read_bytes()), data["decision"])
            self.assertEqual(main(args), 1)
            src.write_text('{"backup":0,"backup":0}')
            self.assertEqual(main(args[:-1] + [str(root / "invalid")]), 1)

    def test_simultaneous_writers_and_symlinks(self):
        with TemporaryDirectory() as name:
            root = Path(name)
            def write(i):
                try:
                    _write(root, {"i": i})
                except FileExistsError:
                    return None
                return i
            with concurrent.futures.ThreadPoolExecutor(4) as pool:
                wins = [n for n in pool.map(write, range(8)) if n is not None]
            path = root / REPORT
            self.assertEqual(wins, [json.loads(path.read_bytes())["i"]])
            self.assertEqual(0o600, path.stat().st_mode & 0o777)
            self.assertEqual([path], list(root.iterdir()))
            (root / "alias").symlink_to(root)
            with self.assertRaises(OSError):
                _write(root / "alias" / "destination", {})
            self.assertFalse((root / "destination").exists())
