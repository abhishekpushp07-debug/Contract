"""B27 test helpers: throwaway receipt ledgers, rejection capture and the A-prime replay assertion."""
import tempfile
import unittest
from pathlib import Path

from v3.b27.common import Ledger, Rejected, digest


class B27Case(unittest.TestCase):
    maxDiff = None

    def ledger(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Ledger(Path(tmp.name) / "receipts.jsonl")

    def rejected(self, call, *args, **kwargs):
        with self.assertRaises(Rejected) as caught:
            call(*args, **kwargs)
        return caught.exception

    def assert_replay(self, key, run, expected_digest, between, same=False):
        """Run A, the changed B (a refusal is its outcome; same=True when B must equal A), then untouched A again."""
        ledger = self.ledger()
        first = run()
        self.assertEqual(digest(first), expected_digest)
        self.assertEqual(ledger.put(key, first), "written")
        before = ledger.bytes()
        try:
            changed = between()
        except Rejected as err:
            changed = {"rejected": err.reason, "detail": err.detail}
        (self.assertEqual if same else self.assertNotEqual)(digest(changed), digest(first))
        self.assertEqual(ledger.bytes(), before)
        again = run()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(ledger.put(key, again), "duplicate")
        self.assertEqual(ledger.bytes(), before)
        self.assertEqual(len(ledger.rows()), 1)
        return again

    def assert_group_replay(self, check, run, expected_digest, between):
        """Group replay: A, the changed B, then A again; empty private diff kept as a builder-side review record."""
        from v3.b27.checks import review_record
        first = run()
        again = self.assert_replay(check.lower(), run, expected_digest, between)
        record = review_record(check, first, again)
        ledger = self.ledger()
        self.assertEqual(ledger.put(check + "-review", record), "written")
        self.assertEqual(ledger.put(check + "-review", record), "duplicate")
        self.assertEqual(record["diff"], [])
        self.assertEqual(record["first"], record["again"])
        return again
