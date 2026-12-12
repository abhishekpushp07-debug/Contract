from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest

from revisions import Ledger, publish
from revisions.cli import CASES
from revisions.fixtures import amend, correction, notice
from revisions.proofs import prove


AT = "2026-03-15T10:00:00Z"
LATER = "2026-03-15T10:01:00Z"


class Revisions(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.path = self.home / "private.sqlite"
        self.base = notice("Other-17")
        self.event = amend(self.base, "p1 | 4 | emd | INR 9200 | INR 6600", eid="deposit")
        self.scope = self.base["scope"]

    def address(self, db):
        db.publish(self.base)
        event = db.publish(self.event)
        return self.scope, event["event_id"], "ann", "inbox"

    def test_two_restarts_and_replaying_old_request(self):
        with Ledger(self.path) as db:
            address = self.address(db)
        for _ in range(2):
            with Ledger(self.path) as db:
                self.assertEqual(db.audit(self.scope)["unresolved"][0]["event"], address[1])
                self.assertEqual(db.publish(self.base)["revision"], 1)
                self.assertEqual(db.publish(self.event)["event_id"], address[1])
                self.assertEqual(len(db.timeline(self.scope)), 2)
                self.assertEqual(len(db.audit(self.scope)["deliveries"]), 1)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_atomic_interruption_and_crash(self):
        self.assertEqual(prove(14)["decision"]["counts"], [1, 0])
        self.assertEqual(prove(24)["decision"]["recovered"], ["ann"])

    def test_distinct_watches_with_sibling_tenant_and_channels(self):
        original = self.event["watches"][0]
        self.event["watches"].extend([original, dict(original, channel="email"),
                                      dict(original, watcher="cyril")])
        for key in self.scope:
            self.event["watches"].append(dict(original, watcher="other",
                                               scope=dict(self.scope, **{key: "other"})))
        with Ledger(self.path) as db:
            self.address(db)
            alerts = db.audit(self.scope)["deliveries"]
            self.assertEqual([(a["watcher"], a["channel"]) for a in alerts],
                             [("ann", "email"), ("ann", "inbox"), ("cyril", "inbox")])
            sibling = notice("Other-17", lot="8")
            sibling_event = amend(sibling)
            db.publish(sibling)
            db.publish(sibling_event)
            self.assertEqual(len(db.audit(sibling["scope"])["deliveries"]), 1)
            self.assertEqual(db.audit(self.scope)["deliveries"], alerts)

    def test_independent_amendments_share_full_register(self):
        sibling = notice("Other-17", lot="8")
        extension = amend(sibling, eid="span8")
        deposit = deepcopy(self.event)
        deposit["panel"]["orders"].insert(0, extension["panel"]["orders"][0])
        deposit["watches"].append(dict(watcher="other", channel="push", scope=sibling["scope"]))
        with Ledger(self.path) as db:
            db.publish(self.base)
            db.publish(sibling)
            changed = db.publish(deposit)
            self.assertEqual(changed["source_event"], "deposit")
            self.assertEqual(changed["material"], {"emd": {"before": "INR 9200", "after": "INR 6600"}})
            self.assertEqual(changed["eligible"], [{"watcher": "ann", "channel": "inbox"}])
            self.assertEqual(db.audit(sibling["scope"])["deliveries"], [])
            extension["panel"] = deposit["panel"]
            other = db.publish(extension)
            self.assertEqual(other["source_event"], "span8")
            self.assertEqual(list(other["material"]), ["deadline"])
            self.assertEqual(other["facts"]["emd"], "INR 9200")
            self.assertEqual(len(db.audit(self.scope)["deliveries"]), 1)
            self.assertEqual(len(db.audit(sibling["scope"])["deliveries"]), 1)

    def test_interleaving_keeps_superseded_signed_history(self):
        sibling = amend(self.base, eid="span8", local="8")["panel"]["orders"][0]
        change = amend(self.event, "p2 | 4 | emd | INR 6600 | INR 6200", eid="lower")
        change["panel"]["orders"].insert(1, sibling)
        with Ledger(self.path) as db:
            self.address(db)
            # Both wrong panels are independently valid registers. The first
            # omits the earlier deposit change, the second alters its signature.
            missing = amend(self.base, "p2 | 4 | emd | INR 9200 | INR 6200", eid="lower")
            missing["prior"] = 2
            missing["panel"]["orders"].insert(0, sibling)
            altered = deepcopy(change)
            altered["panel"]["orders"][0]["signature"]["citation"] = "Different signed copy"
            for wrong in (missing, altered):
                with self.assertRaisesRegex(ValueError, "Detached amendment"):
                    db.publish(wrong)
            result = db.publish(change)
            self.assertEqual(result["material"]["emd"], dict(before="INR 6600", after="INR 6200"))
            self.assertEqual(result["revision"], 3)
            self.assertEqual(len(db.audit(self.scope)["deliveries"]), 2)
            self.assertEqual(db.timeline(self.scope)[-1], result)

    def test_competing_publishes_and_leases(self):
        def write(_):
            with Ledger(self.path) as db:
                return self.address(db)

        def claim(i):
            with Ledger(self.path) as db:
                return db.claim(*addresses[0], worker=f"worker{i}", at=AT)

        with ThreadPoolExecutor(max_workers=6) as pool:
            addresses = list(pool.map(write, range(6)))
            self.assertTrue(all(addr == addresses[0] for addr in addresses))
            leases = list(pool.map(claim, range(6)))
            self.assertEqual(leases.count(None), 5)
        with Ledger(self.path) as db:
            self.assertEqual(db.audit(self.scope)["eligible"], 1)

    def test_lease_clock_and_fence(self):
        with Ledger(self.path) as db:
            address = self.address(db)
            with self.assertRaises(ValueError):
                db.claim(*address, at=AT, worker="worker", seconds=True)
            lease = db.claim(*address, at=AT, worker="worker")
            with self.assertRaisesRegex(ValueError, "Lease"):
                db.record(*address, at=LATER, worker="worker", fence=lease["fence"], outcome="confirmed")
            current = db.claim(*address, at=LATER, worker="worker")
            with self.assertRaisesRegex(ValueError, "Lease"):
                db.record(*address, at=LATER, worker="worker", fence=lease["fence"], outcome="confirmed")
            with self.assertRaisesRegex(ValueError, "Lease"):
                db.record(*address, at=LATER, worker="other", fence=current["fence"], outcome="confirmed")
            db.record(*address, at=LATER, worker="worker", fence=current["fence"], outcome="ambiguous")
        with Ledger(self.path) as db:
            self.assertIsNone(db.claim(*address, at=LATER, worker="other"))
            self.assertEqual(db.audit(self.scope)["unresolved"][0]["attempt"]["fence"], 2)

    def test_cancel_revokes_lease_and_replay_does_not_restore(self):
        with Ledger() as db:
            address = self.address(db)
            lease = db.claim(*address, at=AT, worker="ann")
            with self.assertRaisesRegex(ValueError, "Unknown watch"):
                db.cancel(dict(self.scope, tenant="new"), *address[1:], at=AT)
            db.cancel(*address, at=AT)
            with self.assertRaisesRegex(ValueError, "Lease"):
                db.record(*address, at=AT, worker="ann", fence=lease["fence"], outcome="confirmed")
            db.publish(self.event)
            self.assertEqual(db.audit(self.scope)["unresolved"], [])

    def test_binding_replay_and_stale_writer(self):
        with Ledger() as db:
            self.address(db)
            with self.assertRaisesRegex(ValueError, "Conflicting replay"):
                db.publish(dict(self.event, watches=[]))
            with self.assertRaisesRegex(ValueError, "Stale prior"):
                db.publish(amend(self.base))
            with self.assertRaisesRegex(ValueError, "Wrong source"):
                db.publish(dict(self.base, scope=dict(self.scope, tenant="west")))
            with self.assertRaisesRegex(ValueError, "Missing change"):
                db.publish(amend(self.base, local="8"))
            self.assertEqual(db.audit(self.scope)["revisions"], 2)

    def test_reject_changed_issuer_chain_and_false_attribution(self):
        with Ledger() as db:
            db.publish(self.base)
            changed = deepcopy(self.event)
            changed["panel"]["invitation"]["events"][0]["add"][0]["estimate"] = 1
            with self.assertRaisesRegex(ValueError, "Detached amendment"):
                db.publish(changed)
            bad = correction(self.base, parser=True, estimate=110000)
            bad["panel"]["invitation"]["events"][0]["evidence"]["sha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "Parser correction"):
                db.publish(bad)
            with self.assertRaisesRegex(ValueError, "Detached correction"):
                db.publish(dict(correction(self.base, estimate=80000), corrects="other"))

    def test_read_effective_day_separate_from_processing(self):
        with Ledger() as db:
            self.address(db)
            self.assertIsNone(db.as_of(self.scope, "2026-03-01", AT)["revision"])
            for day, known, amount in [("2026-03-11", AT, "9200"),
                                       ("2026-03-12", "2026-03-13T11:00:00Z", "9200"),
                                       ("2026-03-12", AT, "6600")]:
                event = db.as_of(self.scope, day, known)["revision"]
                self.assertEqual(event["facts"]["emd"], "INR " + amount)
            db.db.execute("DELETE FROM history WHERE number = 1")
            with self.assertRaisesRegex(ValueError, "Broken revision"):
                db.as_of(self.scope, "2026-03-10", AT)

    def test_missing_watch_fails_audit(self):
        with Ledger() as db:
            self.address(db)
            db.db.execute("DELETE FROM outbox")
            with self.assertRaisesRegex(ValueError, "Incomplete outbox"):
                db.audit(self.scope)
            with self.assertRaisesRegex(ValueError, "Incomplete outbox"):
                db.publish(self.event)

    def test_missing_zone_or_private_receipt_fails(self):
        no_zone = deepcopy(self.base)
        del no_zone["panel"]["timezone"]
        with self.assertRaisesRegex(ValueError, "Review disputed"):
            publish(no_zone)
        restricted = deepcopy(self.base)
        restricted["panel"]["invitation"]["events"][0]["evidence"]["access"] = "bidder"
        with self.assertRaises(ValueError):
            publish(restricted)
        with self.assertRaisesRegex(ValueError, "Too many watches"):
            publish(dict(self.base, watches=self.base["watches"] * 129))

    def test_unrelated_database_and_symlink(self):
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE unrelated(value)")
        db.close()
        os.chmod(self.path, 0o600)
        with self.assertRaisesRegex(ValueError, "Unrecognized"):
            Ledger(self.path)
        link = self.home / "link"
        link.symlink_to(self.path)
        with self.assertRaises(OSError):
            Ledger(link)

    def test_cli_private_concurrent_no_overwrite(self):
        source = self.home / "publication.json"
        source.write_text(json.dumps(self.base))
        report = self.home / "revision-outbox.json"
        args = ["./tenderctl", "revisions", "publish", "--input", source, "--out", self.home]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: subprocess.run(args, capture_output=True), range(2)))
        self.assertEqual(sorted(r.returncode for r in results), [0, 1])
        self.assertEqual(json.loads(report.read_text())["event"]["revision"], 1)
        self.assertEqual(report.stat().st_mode & 0o777, 0o600)
        report.unlink()
        source.write_text('{"secret":"private-text","secret":1}')
        error = subprocess.run(args, capture_output=True)
        self.assertEqual(error.returncode, 1)
        self.assertNotIn(b"private-text", error.stderr)
        self.assertFalse(report.exists())

    def test_case_aliases(self):
        self.assertEqual(CASES["C040.05"], (5, 6))
        self.assertEqual([i for n in range(1, 26) for i in CASES[f"C040.{n:02}"]], list(range(1, 27)))
