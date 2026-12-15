"""B04.05: after a worker dies holding a lease, a restart finds the window leased until the lease expires; then
exactly one of several concurrent claimants becomes the replacement."""
import fcntl
from itertools import permutations
import json
import os
import signal
import unittest

import _b04_1_support as s

s.arm()

T0, SOURCE = s.T0, s.SOURCE
KEY = f"{SOURCE}/changes"
CHANGES = s.wid(SOURCE, "changes", 3600, "IST", "2026-12-15T08:30:00Z")
EARLY, EXPIRY = "2026-12-15T09:16:59Z", "2026-12-15T09:17:00Z"
ABANDONED = dict(key=KEY, window=CHANGES, worker="w0", epoch=1, granted=T0, expires=EXPIRY)
# A worker that claims, reports its lease, then dies without committing or releasing.
CRASH = ("lease = Runner(sys.argv[3], sys.argv[4], worker='w0').claim('cppp', 'changes', sys.argv[5])\n"
         "print(json.dumps(lease), flush=True)\nos.kill(os.getpid(), signal.SIGKILL)\n")
# A worker killed inside its transaction: the new state is written to the temporary file, never moved in place.
TORN = ("os.replace = lambda *args: os.kill(os.getpid(), signal.SIGKILL)\n"
        "Runner(sys.argv[3], sys.argv[4], worker='w0').claim('cppp', 'changes', sys.argv[5])\n")


def never(source, lease):
    raise AssertionError("a check ran")


class Recovery(s.Store):
    def abandon(self):
        dead = self.child(CRASH, self.dir, self.token, T0)
        self.assertEqual((dead.returncode, dead.stderr), (-signal.SIGKILL, ""))
        return dead

    def test_tripwire_fires(self):
        s.prove_tripwire(self)

    def test_a_restart_during_an_abandoned_window_admits_a_single_replacement(self):
        self.assertEqual(json.loads(self.abandon().stdout), ABANDONED)
        early = self.assert_no_write(lambda: self.worker("w9").tick(EARLY, dict(changes=never)))
        self.assertEqual(early, dict(status="done", at=EARLY, ran=[], overdue=[
            f"{SOURCE}/{route}" for route in ("notices", "files", "archives", "awards")]))
        self.assertEqual([r["state"] for r in self.worker("w9").status(EARLY) if r["key"] == KEY], ["leased"])
        rev = self.state()["rev"]
        results = self.race("changes", 3600, [(f"r{n}", EXPIRY) for n in range(6)])
        self.assertEqual({derived for derived, _ in results}, {CHANGES})
        winners = [lease for _, lease in results if lease]
        self.assertEqual(len(winners), 1)
        winner = winners[0]
        self.assertEqual(winner, dict(key=KEY, window=CHANGES, worker=winner["worker"], epoch=2, granted=EXPIRY,
                                      expires="2026-12-15T09:27:00Z"))
        state = self.state()
        self.assertEqual((state["rev"], state["epoch"], state["jobs"][CHANGES]["attempts"]), (rev + 1, 2, 2))
        self.assertEqual(state["leases"][KEY]["worker"], winner["worker"])

    def test_a_worker_killed_inside_its_transaction_leaves_the_store_and_lock_usable(self):
        before = self.stored()
        torn = self.child(TORN, self.dir, self.token, T0)
        self.assertEqual(torn.returncode, -signal.SIGKILL)
        self.assertEqual(self.stored(), before)
        self.assertTrue((self.dir / "runner.json.tmp").exists())
        fd = os.open(self.dir / "runner.lock", os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)  # the kernel freed the dead worker's lock
        finally:
            os.close(fd)
        self.assertEqual(self.runner.claim(SOURCE, "changes", T0), dict(ABANDONED, worker="w1"))
        self.assertFalse((self.dir / "runner.json.tmp").exists())

    def test_in_every_order_of_three_claimants_only_the_first_replaces(self):
        for order in permutations(("r1", "r2", "r3")):
            folder = self.fresh("-".join(order))[0]
            self.worker("w0", folder).claim(SOURCE, "changes", T0)
            got = [self.worker(name, folder).claim(SOURCE, "changes", EXPIRY) for name in order]
            self.assertEqual([lease and (lease["worker"], lease["epoch"]) for lease in got],
                             [(order[0], 2), None, None])

    def test_the_dead_worker_cannot_renew_its_expired_lease_and_nothing_changes(self):
        lease = json.loads(self.abandon().stdout)
        self.assert_rejected("Fenced: the lease has expired", lambda: self.worker("w0").renew(lease, EXPIRY))
        self.assertEqual(self.state()["leases"][KEY]["expires"], EXPIRY)
        self.assertEqual(self.worker("r1").claim(SOURCE, "changes", EXPIRY)["epoch"], 2)

    def test_a_replayed_replacement_writes_nothing(self):
        self.abandon()
        replacement = self.worker("r1")
        self.assertEqual(replacement.tick(EXPIRY, dict(changes=s.ok))["ran"],
                         [dict(key=KEY, window=CHANGES, epoch=2, result="committed")])
        self.assertIsNone(self.assert_no_write(lambda: replacement.claim(SOURCE, "changes", EXPIRY)))
        self.assertEqual(self.assert_no_write(lambda: replacement.tick(EXPIRY, dict(changes=never)))["ran"], [])
        self.assertEqual(self.state()["checkpoints"][KEY]["epoch"], 2)


if __name__ == "__main__":
    unittest.main()
