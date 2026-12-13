"""Offline file, retention, interruption and restart checks with independent byte comparisons."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from blobs import BlobStore, commit_stream, replay, validate, save_checkpoint, restore_checkpoint
from blobs.cli import main, NAME
from blobs.fixtures import action, commit, fixture, manifest, SCOPE, BODY, OTHER, NOW, LATER


class Integrity(unittest.TestCase):
    def test_caller_sizes_and_order(self):
        body = b"%PDF-1.4\n" + bytes(range(100)) * 800 + b"\n%%EOF"
        m = manifest("docks", body)
        del m["content_length"]
        blocks = [body[:1], body[1:60000], body[60000:]]
        report = commit_stream(m, iter(blocks))
        self.assertEqual(report["sha256"], sha256(body).hexdigest())
        self.assertTrue(report["committed"])
        self.assertEqual(commit_stream(m, reversed(blocks))["status"], "checksum_mismatch")
        self.assertEqual(commit_stream(m, [b"x"])["status"], "truncated")
        self.assertFalse(commit_stream(m, [])["committed"])
        for invalid in ([True], [b""], [b"z"*65537], [b"n"]*1025):
            with self.assertRaises(ValueError):
                commit_stream(m, invalid)

    def test_status_and_declared_length(self):
        m = manifest()
        self.assertEqual(commit_stream(dict(m, content_length=2), [BODY])["status"], "excess")
        self.assertEqual(commit_stream(dict(m, status=403), [BODY])["status"], "http_error")
        html = [b" \xef\xbb\xbf<ht", b"ml>Access denied</html>"]
        result = commit_stream(m, html)
        self.assertEqual(result["status"], "login_or_error_body")
        self.assertFalse(result["inventory"]["objects"])

    def test_transfer_policy_scope_before_iteration(self):
        def blocked():
            self.fail("Unjustified stream consumed")
            yield BODY
        m = manifest()
        for key, value in [("algorithm", "none"), ("digest", "0"*64), ("kind", "extracted"),
                           ("name", "Pier.zip"), ("url", "https://different.example/docs")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                commit_stream(dict(m, source=dict(m["source"], **{key: value})), blocked())
        with BlobStore(SCOPE) as store:
            for field in SCOPE:
                other = dict(SCOPE, **{field: "other"})
                with self.subTest(field=field), self.assertRaises(ValueError):
                    store.commit_stream(dict(m, scope=other), blocked())
            for field in ("tenant", "buyer", "source_id"):
                with self.assertRaises(ValueError):
                    commit_stream(dict(m, scope=dict(SCOPE, **{field: "unrelated"})), blocked())
        n = deepcopy(m)
        n["source"]["policy"]["snapshots"][0]["rules"].pop(0)
        with self.assertRaises(ValueError):
            commit_stream(n, blocked())
        with self.assertRaises(ValueError):
            commit_stream(dict(manifest(restricted=True), zone="public"), blocked())

    def test_interrupt_then_idempotent_retry(self):
        def broken():
            yield BODY[:4]
            yield BODY[4:12]
            raise EOFError("untrusted stream error")
        m = manifest()
        with BlobStore(SCOPE) as store:
            denied = []
            result = store.commit_stream(m, broken())
            self.assertEqual(result["parts"], 2)
            self.assertEqual(result["sha256"], sha256(BODY[:12]).hexdigest())
            self.assertEqual(store._staging["pier"]["path"].read_bytes(), BODY[:12])
            request = store.request(action(m, "download"), deliver=lambda *a: denied.append(a))
            self.assertEqual(request["reason"], "partial")
            self.assertEqual(denied, [])
            self.assertFalse(store.action(action(None, "clean"))["reclaimed"])
            retry = dict(m, at=LATER)
            self.assertTrue(store.commit_stream(retry, [BODY])["committed"])
            self.assertEqual(store.commit_stream(retry, [BODY])["status"], "already_committed")
            inventory = store.report()
            self.assertEqual(len(inventory["ledger"]), 1)
            self.assertEqual(len(inventory["objects"]), 1)
            self.assertEqual(inventory["staging"], [])

    def test_actual_corruption_after_ticket(self):
        m = manifest()
        other = manifest("quay", tender="HAR-084")
        sound = manifest("fresh", OTHER)
        transfers = []
        with BlobStore(SCOPE) as store:
            for row, body in [(m, BODY), (other, BODY), (sound, OTHER)]:
                store.commit_stream(row, [body])
            self.assertTrue(store.request(action(m, "issue", ticket="read"))["signed"])
            p = store._parts["public"]
            path = p.path("sha256:" + sha256(BODY).hexdigest())
            path.chmod(0o600)
            path.write_bytes(BODY[:-1] + b"!")
            path.chmod(0o400)
            for query in [action(m, "redeem", ticket="read"), action(other, "download"),
                          action(m, "issue", ticket="again")]:
                receipt = store.request(query, deliver=lambda *args: transfers.append(args))
                self.assertEqual((receipt["reason"], receipt["bytes"]), ("quarantined", 0))
            self.assertEqual(store.report()["incidents"][0]["affected_refs"], ["pier", "quay"])
            store.request(action(sound, "download"), deliver=lambda *args: transfers.append(args))
            self.assertEqual(transfers, [("fresh", OTHER)])

    def test_job_and_reference_bound_grants(self):
        m = manifest()
        other = manifest("other", OTHER)
        with BlobStore(SCOPE) as store:
            store.commit_stream(m, [BODY])
            store.commit_stream(other, [OTHER])
            store.request(action(m, "issue", ticket="short"))
            step = action(m, "redeem", ticket="short")
            for change in [dict(binding="other"), dict(scope=dict(SCOPE, tenant="other")),
                           dict(scope=dict(SCOPE, job="wrong"))]:
                self.assertFalse(store.request(dict(step, **change))["allowed"])
            self.assertFalse(store.request(action(other, "redeem", ticket="short"))["allowed"])
            self.assertTrue(store.request(dict(step, at="2026-04-07T12:09:59Z"))["allowed"])
            self.assertFalse(store.request(dict(step, at=LATER))["allowed"])
            with self.assertRaises(ValueError):
                store.request(step)

    def test_hold_receipts_cannot_shorten_or_extend_retention(self):
        original = dict(id="order-72", until="2026-04-07T12:20:00Z")
        m = dict(manifest(), expires_at=LATER, hold=dict(original))
        check = action(m, "retention", LATER)
        query = action(m, "download", "2026-04-07T12:15:00Z")
        scope = dict(SCOPE)
        with BlobStore(scope) as store:
            receipt = store.commit_stream(m, [BODY])
            receipt["trace"].clear()
            # Edits to the input after admission cannot change the recorded authority.
            scope.clear()
            m["hold"].clear()
            m["scope"].clear()
            m["source"]["policy"]["snapshots"].clear()
            first = store.action(check)
            self.assertEqual(first["hold"], original)
            first["hold"].update(id="shortened", until="2026-04-07T12:11:00Z")
            report = store.report()
            report["ledger"][0]["hold"].clear()
            report["scope"].clear()
            report["objects"][0]["refs"].clear()
            check["scope"].clear()

            self.assertEqual(store.request(query)["reason"], "held")
            current = store.report()
            self.assertEqual(current["ledger"][0]["hold"], original)
            self.assertEqual(current["objects"][0]["refs"], ["pier"])
            self.assertEqual(current["scope"], SCOPE)
            second = store.action(dict(query, op="retention"))
            self.assertEqual(second["hold"], original)
            second["hold"].update(id="extended", until="2026-06-01T12:00:00Z")
            end = store.action(dict(query, op="retention", at=original["until"]))
            self.assertEqual(end["status"], "retention_elapsed")
            self.assertFalse(end["retained"])
            self.assertIsNone(end["hold"])
            self.assertEqual(store.report()["objects"], [])
            self.assertEqual(store.report()["removals"][0]["at"], original["until"])

    def test_ticket_and_incident_receipts_are_snapshots(self):
        m = manifest()
        issue = action(m, "issue", ticket="sample")
        redeem = action(m, "redeem", LATER, ticket="sample")
        with BlobStore(SCOPE) as store:
            store.commit_stream(m, [BODY])
            issued = store.request(issue)
            issued["expires"] = "2026-05-01T00:00:00Z"
            issue.clear()
            self.assertEqual(store.request(redeem)["reason"], "ticket_expired")
            store.action(action(m, "damage", LATER, copy=0))
            store.action(action(m, "scrub", LATER))
            report = store.report()
            expected = deepcopy(report)
            report["incidents"][0]["faults"][0].clear()
            report["incidents"][0]["affected_refs"].clear()
            self.assertEqual(store.report(), expected)
            self.assertFalse(store.request(action(m, "download", LATER))["allowed"])

    def test_proof_results_do_not_edit_later_expectations(self):
        from blobs.proofs import prove
        first = prove(5)
        original = deepcopy(first["expected"])
        first["expected"]["events.0.trace"].clear()
        self.assertEqual(prove(5)["expected"], original)

    def test_hold_never_renews_expiring_source_or_sibling(self):
        m = manifest()
        m.update(expires_at="2026-04-07T12:01:00Z",
                 hold=dict(id="order-2", until="2026-04-07T14:00:00Z"))
        m["source"]["policy"]["snapshots"][0]["rules"][0].update(end=LATER)
        sibling = manifest("other", tender="HAR-110")
        with BlobStore(SCOPE) as store:
            store.commit_stream(m, [BODY])
            store.commit_stream(sibling, [BODY])
            self.assertEqual(store.action(action(m, "retention", "2026-04-07T12:03:00Z"))["status"], "held")
            self.assertFalse(store.action(action(m, "retention", LATER))["retained"])
            self.assertFalse(store.request(action(m, "download", LATER))["allowed"])
            self.assertTrue(store.request(action(sibling, "download", LATER))["allowed"])
            self.assertEqual(store.report()["objects"][0]["refs"], ["other"])

    def test_no_early_transition_and_no_invented_restore(self):
        m = manifest()
        with BlobStore(SCOPE) as store:
            store.commit_stream(m, [BODY])
            event = store.action(action(m, "transition", "2026-07-06T11:59:59Z", after_days=90))
            self.assertFalse(event["eligible"])
            self.assertEqual(event["tier"], "hot")
            with self.assertRaises(ValueError):
                store.action(action(m, "restore_finish", "2026-07-06T12:00:00Z"))

    def test_recovery_validates_supplied_pointer_and_real_bytes(self):
        m = manifest()
        with BlobStore(SCOPE) as store:
            store.commit_stream(m, [BODY])
            store.action(action(m, "detach"))
            with self.assertRaises(ValueError):
                store.action(action(m, "recover", sha256=sha256(OTHER).hexdigest()))
            store.action(action(m, "damage", copy=0))
            with self.assertRaises(ValueError):
                store.action(action(m, "recover", sha256=sha256(BODY).hexdigest()))
            self.assertFalse(store.request(action(m, "download"))["allowed"])

    def test_exclusive_pinned_restart_and_bad_copy(self):
        m, other = manifest(), manifest("item", role="annexure")
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d).resolve() / "sealed"
            with BlobStore(SCOPE) as store:
                for row in [m, other]:
                    store.commit_stream(row, [BODY])
                pin = save_checkpoint(store, dest, at=NOW)
                self.assertEqual((pin["objects"], pin["references"]), (1, 2))
                with self.assertRaises(FileExistsError):
                    save_checkpoint(store, dest, at=NOW)

            def restart(**change):
                args = dict(at=LATER, expected_sha256=pin["sha256"], scope=SCOPE, manifests=[other, m])
                args.update(change)
                return restore_checkpoint(dest, **args)
            with restart() as store:
                self.assertEqual(store.request(action(other, "download", LATER))["bytes"], len(BODY))
                self.assertEqual(store.commit_stream(dict(m, at=LATER), [BODY])["status"], "already_committed")
                self.assertEqual(len(store.report()["ledger"]), 2)
            for changed in [dict(expected_sha256="a"*64), dict(scope=dict(SCOPE, job="wrong")),
                            dict(at=pin["verify_before"]), dict(manifests=[m]),
                            dict(manifests=[other, dict(m, region="D")])]:
                with self.subTest(keys=list(changed)), self.assertRaises(ValueError), restart(**changed):
                    self.fail("Invalid checkpoint opened")
            path = next(dest.glob("public-*"))
            path.chmod(0o600)
            path.write_bytes(BODY[:-1])
            path.chmod(0o400)
            with self.assertRaises(ValueError), restart():
                self.fail("Damaged copy opened")

    def test_supplied_meter_does_not_claim_network_activity(self):
        panel = fixture(23)
        panel["steps"][-1].update(outbound_bytes=1_500_000_000, paise_per_gb=117)
        result = replay(panel)
        self.assertEqual(result["events"][-1]["cost_paise"], 176)
        self.assertEqual(result["delivered_bytes"], 0)
        self.assertFalse(result["network_started"])

    def test_bounded_replay_and_safe_cli(self):
        malformed = [dict(scope=SCOPE, steps=[]), dict(scope=SCOPE, steps=[commit(manifest())]*257)]
        for changed in [dict(parts_b64=["##"]), dict(interrupted=1), dict(rollback=1), dict(path="file")]:
            panel = fixture(5)
            panel["steps"][0].update(changed)
            malformed.append(panel)
        for panel in malformed:
            with self.assertRaises(ValueError):
                replay(panel)
        with tempfile.TemporaryDirectory() as d, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(d)
            source, dest = root/"private.json", root/"result"
            panel = fixture(16)
            source.write_text(json.dumps(panel))
            args = ["blobs", "commit-stream", "--input", str(source), "--out", str(dest)]
            self.assertEqual(main(args), 0)
            raw = (dest/NAME).read_bytes()
            for hidden in [b"body_b64", b"https://", b"parts_b64", b"/copies/"]:
                self.assertNotIn(hidden, raw)
            self.assertTrue(validate(panel, json.loads(raw)))
            self.assertEqual(main(args), 1)
            self.assertEqual((dest/NAME).read_bytes(), raw)
            source.write_text('{"steps":[],"steps":[]}')
            self.assertEqual(main([*args[:-1], str(root/"invalid")]), 1)

    def test_saved_cases_and_paired_pocket(self):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(StringIO()):
            self.assertEqual(main(["blobs", "commit-stream", "--case", "C083.07", "--out", d]), 0)
            for case in ("P083.07", "P083.08"):
                row = json.loads((Path(d)/case/NAME).read_bytes())
                self.assertEqual(row["pocket"], "C083.07")
                self.assertEqual(replay(row["fixture"]), row["decision"])
                self.assertTrue(row["mutation_detected"])
                row["decision"]["events"][0]["committed"] = 1
                with self.assertRaisesRegex(ValueError, "events.0.committed"):
                    validate(row["fixture"], row["decision"])
