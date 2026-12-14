"""R39 exit (offline stand-in): shell reports end as a correction, a bounded backfill and an exclusion."""
import socket
import tempfile
import unittest
import urllib.request
from unittest import mock

from v3.r39.core import PrivateRecord, digest
from v3.r39.exit_check import run

T = "bsbccl-nit04-2026"


def trace(records):
    with tempfile.TemporaryDirectory() as root, \
            mock.patch.object(socket.socket, "connect", side_effect=AssertionError("network")) as net, \
            mock.patch.object(urllib.request, "urlopen", side_effect=AssertionError("fetch")) as fetch:
        out = run(root)
        out["network"] = net.call_count + fetch.call_count
    rec = PrivateRecord(records)
    wrote = (rec.write("r39-exit-diff", out),
             rec.write("r39-exit-review", {"check": "R39-exit", "result": out["digest"], "reviewer": "pending"}))
    return out, wrote


class TestExitR39(unittest.TestCase):
    """R39-exit Three authorised reports reach a correction, a bounded backfill and an exclusion."""

    def test_exit(self):
        with tempfile.TemporaryDirectory() as records:
            out, wrote = trace(records)
            fix, backfill, excluded = (out["flows"][k] for k in
                                       ("NIT-04/2026-27/01", "NIT-04/2026-27/02", "UPI/LKO/03/2026-27"))
            self.assertEqual((fix["diagnosis"], fix["queue"], fix["correction"], fix["projection"]["verified"]),
                             ("indexing_lag", "search-index", [(1, "indexed")], True))
            self.assertEqual((fix["outcome"], fix["status"]), ("recovered", "Recovered and searchable"))
            self.assertEqual((backfill["diagnosis"], backfill["identity"], backfill["submitted_url_used"]),
                             ("collection_failure", "verified", False))
            self.assertEqual(backfill["backfill"]["gap"], ["capture", "2026-12-01T04:00:00Z", "2026-12-02T04:00:00Z"])
            self.assertEqual(backfill["backfill"]["pages"], ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"])
            self.assertEqual(backfill["backfill"]["clipped"], [["2026-12-05", "2026-12-08"]])
            self.assertEqual(backfill["backfill"]["requests"], 4)
            self.assertEqual(backfill["backfill"]["writes"], [(1, "indexed"), (2, "indexed"), (3, "indexed")])
            self.assertEqual((backfill["outcome"], backfill["projection"]["problems"]), ("recovered", []))
            self.assertEqual((excluded["diagnosis"], excluded["queue"], excluded["outcome"], excluded["status"]),
                             ("published_exclusion", "rights-review", "documented_exclusion",
                              "Closed: source not collected"))
            self.assertEqual(excluded["intervals"]["diagnosis_to_recovery"], {"seconds": None, "open": True})
            self.assertEqual(out["coverage"], {"recovered": 2, "excluded": 1, "gaps_open": 1})
            self.assertEqual(out["known"], [((T, "01"), 1), ((T, "02"), 3)])
            self.assertEqual((out["acquisition"], out["network"], out["queue"]), ([], 0, 3))
            self.assertEqual(out["log_events"], ["case_received"] * 3)
            self.assertEqual(wrote, (True, True))
            again, rewrote = trace(records)  # untouched replay: same digest, no duplicate record
            self.assertEqual(again["digest"], out["digest"])
            self.assertEqual(digest(again), digest(out))
            self.assertEqual(rewrote, (False, False))


if __name__ == "__main__":
    unittest.main()
