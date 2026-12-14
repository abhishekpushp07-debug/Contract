"""B20 test helpers: throwaway receipt ledgers, rejection capture and the A-prime replay assertion."""
import tempfile
import unittest
from pathlib import Path

from v3.b20.common import Ledger, Rejected, digest


class B20Case(unittest.TestCase):
    maxDiff = None

    def tmpdir(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def ledger(self):
        return Ledger(self.tmpdir() / "receipts.jsonl")

    def rejected(self, call, *args, **kwargs):
        with self.assertRaises(Rejected) as caught:
            call(*args, **kwargs)
        return caught.exception

    def assert_replay(self, key, run, expected_digest, between=None):
        """Run A, then the changed B, then the untouched A again: equal digest, one receipt, duplicate on replay."""
        ledger = self.ledger()
        first = run()
        if expected_digest is not None:
            self.assertEqual(digest(first), expected_digest)
        self.assertEqual(ledger.put(key, first), "written")
        before = ledger.bytes()
        if between is not None:
            self.assertNotEqual(digest(between()), digest(first))
        again = run()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(ledger.put(key, again), "duplicate")
        self.assertEqual(ledger.bytes(), before)
        self.assertEqual(len(ledger.rows()), 1)
        return again
