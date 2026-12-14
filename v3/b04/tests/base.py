"""B04 test helpers: throwaway store folders, receipt ledgers and the A-prime replay assertion."""
import tempfile
import unittest
from pathlib import Path

from v3.b04.common import Ledger, digest


class B04Case(unittest.TestCase):
    def folder(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def ledger(self):
        return Ledger(self.folder() / "receipts.jsonl")

    def assert_replay(self, key, run, expected_digest):
        """Run the untouched original twice on fresh state: equal digest, one receipt, duplicate on replay."""
        ledger = self.ledger()
        first = run(self.folder())
        self.assertEqual(digest(first), expected_digest)
        self.assertEqual(ledger.put(key, first), "written")
        before = ledger.bytes()
        again = run(self.folder())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(ledger.put(key, again), "duplicate")
        self.assertEqual(ledger.bytes(), before)
        self.assertEqual(len(ledger.rows()), 1)
        return again
