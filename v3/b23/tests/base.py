"""B23 test helpers: throwaway receipt ledgers, rejection capture and the A-prime replay assertion."""
import tempfile
import unittest
from pathlib import Path

from v3.b23.common import Ledger, Rejected, digest


class B23Case(unittest.TestCase):
    def ledger(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Ledger(Path(tmp.name) / "receipts.jsonl")

    def rejected(self, call, *args, **kwargs):
        with self.assertRaises(Rejected) as caught:
            call(*args, **kwargs)
        return caught.exception

    def assert_replay(self, key, run, expected_digest, between=None):
        """Run A, then the changed input B when given, then the untouched A again: same digest, one receipt."""
        ledger = self.ledger()
        first = run()
        self.assertEqual(digest(first), expected_digest)
        self.assertEqual(ledger.put(key, first), "written")
        before = ledger.bytes()
        if between is not None:
            self.assertNotEqual(digest(between()), digest(first))
            self.assertEqual(ledger.bytes(), before)
        again = run()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(ledger.put(key, again), "duplicate")
        self.assertEqual(ledger.bytes(), before)
        self.assertEqual(len(ledger.rows()), 1)
        return again

    def assert_group_replay(self, check, run, expected_digest):
        """Group replay: unchanged original twice, empty private diff kept as a builder-side review record."""
        from v3.b23.checks import review_record
        first = run()
        again = self.assert_replay(check.lower(), run, expected_digest)
        record = review_record(check, first, again)
        ledger = self.ledger()
        self.assertEqual(ledger.put(check + "-review", record), "written")
        self.assertEqual(record["diff"], [])
        self.assertEqual(record["first"], record["again"])
        return again
