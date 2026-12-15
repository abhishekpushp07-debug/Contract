"""B04.03: a window's run identity is the SHA-256 of its source, route, interval, time zone and start; it is
persisted once, and a checkpoint commits with its lease release in one atomic write."""
import fcntl
import os
import threading
import unittest
from unittest.mock import patch

import _b04_1_support as s

s.arm()

from live.runner import window  # noqa: E402  (imported after the tripwire)

T0, SOURCE = s.T0, s.SOURCE
START, LAST = "2026-12-15T09:00:00Z", "2026-12-15T09:14:59Z"  # the first and last second of one window
NOTICES = s.wid(SOURCE, "notices", 900, "IST", START)
NEXT = s.wid(SOURCE, "notices", 900, "IST", "2026-12-15T09:15:00Z")
JOB = dict(source=SOURCE, route="notices", interval=900, tz="IST", start=START, end="2026-12-15T09:15:00Z",
           day="2026-12-15", attempts=1, error=None)
LEASE = dict(key=f"{SOURCE}/notices", window=NOTICES, worker="w1", epoch=1, granted=T0, expires="2026-12-15T09:17:00Z")
CHECKPOINT = dict(window=NOTICES, start=START, end="2026-12-15T09:15:00Z", day="2026-12-15", epoch=1, worker="w1",
                  at="2026-12-15T09:08:00Z", outcome=dict(found=2))


class Windows(s.Store):
    def test_tripwire_fires(self):
        s.prove_tripwire(self)

    def test_the_run_identity_is_the_sha256_of_its_five_keys(self):
        self.assertEqual({window(SOURCE, "notices", 900, "IST", at)["id"] for at in (START, T0, LAST)}, {NOTICES})
        self.assertEqual(window(SOURCE, "notices", 900, "IST", "2026-12-15T09:15:00Z")["id"], NEXT)
        self.assertNotEqual(window(SOURCE, "notices", 900, "UTC", T0)["id"], NOTICES)  # same instant, other zone
        self.assertEqual(self.runner.claim(SOURCE, "notices", T0), LEASE)
        self.assertEqual(self.state()["jobs"], {NOTICES: JOB})
        self.assertEqual(self.state()["leases"], {LEASE["key"]: {k: v for k, v in LEASE.items() if k != "key"}})

    def test_two_worker_processes_derive_one_run_identity(self):
        results = self.race("notices", 900, [("w1", T0), ("w2", LAST)])
        self.assertEqual([derived for derived, _ in results], [NOTICES, NOTICES])
        leases = [lease for _, lease in results if lease]
        self.assertEqual(len(leases), 1)
        self.assertEqual({k: v for k, v in leases[0].items() if k not in ("worker", "granted", "expires")},
                         dict(key=f"{SOURCE}/notices", window=NOTICES, epoch=1))
        state = self.state()
        self.assertEqual((list(state["jobs"]), state["epoch"], state["rev"]), ([NOTICES], 1, 3))

    def test_a_transaction_in_progress_holds_the_other_worker_out(self):
        first, second, results = self.worker("w1"), self.worker("w2"), {}
        entered, gate, load = threading.Event(), threading.Event(), first._load

        def paused():
            state = load()
            entered.set()
            gate.wait(60)
            return state
        first._load = paused
        a = threading.Thread(target=lambda: results.update(w1=first.claim(SOURCE, "notices", T0)))
        a.start()
        self.assertTrue(entered.wait(60))
        fd = os.open(self.dir / "runner.lock", os.O_RDWR)
        try:
            with self.assertRaises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(fd)
        b = threading.Thread(target=lambda: results.update(w2=second.claim(SOURCE, "notices", LAST)))
        b.start()
        gate.set()
        a.join(60)
        b.join(60)
        self.assertEqual(results, dict(w1=LEASE, w2=None))

    def test_a_checkpoint_commits_with_its_lease_release_in_one_atomic_write(self):
        lease = self.runner.claim(SOURCE, "notices", T0)
        before = self.stored()
        with patch("os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.runner.commit(lease, dict(found=2), CHECKPOINT["at"])
        self.assertEqual(self.stored(), before)
        self.assertFalse((self.dir / "runner.json.tmp").exists())
        self.assertEqual(self.runner.commit(lease, dict(found=2), CHECKPOINT["at"]), CHECKPOINT)
        state = self.state()
        self.assertEqual((state["rev"], state["checkpoints"], state["leases"], state["jobs"]),
                         (4, {LEASE["key"]: CHECKPOINT}, {}, {}))

    def test_a_commit_for_another_window_is_refused_and_nothing_changes(self):
        lease = self.runner.claim(SOURCE, "notices", T0)
        self.assert_rejected("Window mismatch", lambda: self.runner.commit(dict(lease, window=NEXT), dict(found=2), T0))
        self.assertEqual((self.state()["checkpoints"], self.state()["jobs"]), ({}, {NOTICES: JOB}))

    def test_a_replayed_commit_and_claim_write_nothing(self):
        lease = self.runner.claim(SOURCE, "notices", T0)
        self.runner.commit(lease, dict(found=2), CHECKPOINT["at"])
        self.assertEqual(self.assert_no_write(lambda: self.runner.commit(lease, dict(found=2), CHECKPOINT["at"])),
                         CHECKPOINT)
        self.assertIsNone(self.assert_no_write(lambda: self.worker("w2").claim(SOURCE, "notices", LAST)))
        self.assertEqual(self.state()["rev"], 4)


if __name__ == "__main__":
    unittest.main()
