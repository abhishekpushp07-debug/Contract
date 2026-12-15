"""B24 test helpers: throwaway receipt ledgers, rejection capture and the A-prime replay assertion."""
import tempfile
import unittest
from pathlib import Path

from v3.b24.common import Ledger, Rejected, digest


class B24Case(unittest.TestCase):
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
