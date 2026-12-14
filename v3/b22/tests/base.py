"""B22 test helpers: throwaway receipt ledgers, rejection capture and the A-prime replay assertion."""
import tempfile
import unittest
from pathlib import Path

from v3.b22.common import Ledger, Rejected, digest, review_record


class B22Case(unittest.TestCase):
    maxDiff = None

    def ledger(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Ledger(Path(tmp.name) / "receipts.jsonl")

    def rejected(self, call, *args, **kwargs):
        with self.assertRaises(Rejected) as caught:
            call(*args, **kwargs)
        return caught.exception

    def assert_replay(self, key, run, expected_digest, between):
        """Run A, then the changed B, then the untouched A again: equal digest, one receipt, duplicate on replay."""
        ledger = self.ledger()
        first = run()
        self.assertEqual(digest(first), expected_digest)
        self.assertEqual(ledger.put(key, first), "written")
        before = ledger.bytes()
        self.assertNotEqual(digest(between()), digest(first))
        again = run()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(ledger.put(key, again), "duplicate")
        self.assertEqual(ledger.bytes(), before)
        self.assertEqual(len(ledger.rows()), 1)
        return again

    def assert_group(self, check_id, run, expected_digest):
        """Group replay: unchanged original twice, an empty private diff and one pending review record."""
        first = run()
        again = run()
        self.assertEqual(digest(first), expected_digest)
        record = review_record(check_id, first, again)
        self.assertEqual((record["diff"], record["review"]), ([], "pending-private-review"))
        self.assertEqual(record["digest_a"], record["digest_a2"])
        ledger = self.ledger()
        self.assertEqual(ledger.put(check_id, record), "written")
        before = ledger.bytes()
        self.assertEqual(ledger.put(check_id, review_record(check_id, first, run())), "duplicate")
        self.assertEqual(ledger.bytes(), before)
        return first
