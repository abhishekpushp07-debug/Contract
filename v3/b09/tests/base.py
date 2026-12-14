"""B09 test helpers: throwaway receipt ledgers, rejection capture and the A-prime replay assertion."""
import tempfile
import unittest
from pathlib import Path

from v3.b09.common import Ledger, Rejected, digest, review_record


class B09Case(unittest.TestCase):
    def ledger(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Ledger(Path(tmp.name) / "receipts.jsonl")

    def rejected(self, call, *args, **kwargs):
        with self.assertRaises(Rejected) as caught:
            call(*args, **kwargs)
        return caught.exception

    def assert_replay(self, key, run, expected_digest, changed=None):
        """Original, then the changed run, then the untouched original on fresh state: equal digest, one receipt."""
        ledger = self.ledger()
        first = run()
        self.assertEqual(digest(first), expected_digest)
        self.assertEqual(ledger.put(key, first), "written")
        before = ledger.bytes()
        if changed is not None:
            try:
                changed()
            except Rejected:
                pass
        again = run()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(ledger.put(key, again), "duplicate")
        self.assertEqual(ledger.bytes(), before)
        self.assertEqual(len(ledger.rows()), 1)
        return again

    def assert_review(self, check, run, changed, expected_diff):
        """Group check: original, one changed variant, untouched replay; keep the private review record once."""
        original = run()
        variant = changed()
        replay = run()
        record = review_record(check, original, variant, replay)
        self.assertTrue(record["replay_equal"])
        self.assertNotEqual(record["original"], record["changed"])
        self.assertEqual(record["diff"], expected_diff)
        ledger = self.ledger()
        self.assertEqual(ledger.put(check + "-review", record), "written")
        self.assertEqual(ledger.put(check + "-review", review_record(check, run(), changed(), run())), "duplicate")
        self.assertEqual(len(ledger.rows()), 1)
        return record
