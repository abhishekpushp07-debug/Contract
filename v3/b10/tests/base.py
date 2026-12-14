"""B10 test helpers: throwaway receipt ledgers, rejection capture and the A-prime replay assertion."""
import tempfile
import unittest
from pathlib import Path

from v3.b10.common import Ledger, Rejected, digest


class B10Case(unittest.TestCase):
    maxDiff = None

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
                other = changed()
                self.assertNotEqual(digest(other), expected_digest)
            except Rejected:
                pass
        again = run()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(ledger.put(key, again), "duplicate")
        self.assertEqual(ledger.bytes(), before)
        self.assertEqual(len(ledger.rows()), 1)
        return again
