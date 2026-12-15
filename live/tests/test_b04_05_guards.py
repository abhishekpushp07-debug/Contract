"""B04.05 guards: a renewal only ever extends a current lease; renewals and releases are fenced like commits; a long
tick keeps its waiting leases alive between batches and never runs a check whose lease it lost."""
from datetime import UTC, datetime
import itertools
import unittest

import _b04_1_support as s

s.arm()

from live.runner import ROUTES  # noqa: E402  (imported after the tripwire)

T0, SOURCE = s.T0, s.SOURCE
LATER = "2026-12-15T09:08:00Z"


def moving(step):
    """A clock that reads `step` seconds later each time it is read: T0 + step first."""
    seconds = itertools.count(s.T0_SECONDS + step, step)
    return lambda: datetime.fromtimestamp(next(seconds), UTC).isoformat().replace("+00:00", "Z")


class RenewGuards(s.Store):
    def test_tripwire_fires(self):
        s.prove_tripwire(self)

    def test_a_renewal_extends_but_never_shortens(self):
        lease = self.runner.claim(SOURCE, "changes", T0)
        kept = self.assert_no_write(lambda: self.runner.renew(lease, LATER, 60))
        self.assertEqual(kept["expires"], "2026-12-15T09:17:00Z")
        self.assertEqual(self.runner.renew(lease, LATER, 600)["expires"], "2026-12-15T09:18:00Z")
        self.assertEqual(self.state()["leases"][f"{SOURCE}/changes"]["expires"], "2026-12-15T09:18:00Z")

    def test_renewal_and_release_are_fenced_like_a_commit(self):
        lease = self.runner.claim(SOURCE, "changes", T0)
        early = "2026-12-15T09:06:59Z"
        for pattern, call in (("^Clock went back: this time is before the lease was granted$",
                               lambda: self.runner.renew(lease, early)),
                              ("^Clock went back: this time is before the lease was granted$",
                               lambda: self.runner.release(lease, "Timeout", early)),
                              ("^Fenced: the lease is not current$",
                               lambda: self.worker("w2").release(lease, "Timeout", LATER))):
            with self.subTest(pattern=pattern):
                self.assert_rejected(pattern, call)
        self.runner.enable(SOURCE, False)
        for call in (lambda: self.runner.renew(lease, LATER), lambda: self.runner.release(lease, "Timeout", LATER)):
            self.assert_rejected("^Switched off: the source is no longer enabled$", call)

    def test_a_long_tick_renews_the_leases_still_waiting(self):
        slow = {route: s.ok for route in ("notices", "changes", "files")}
        result = self.runner.tick(T0, slow, clock=moving(250))  # a check takes 250 s; a lease lasts 600 s
        self.assertEqual([(e["key"], e["epoch"], e["result"]) for e in result["ran"]],
                         [(f"{SOURCE}/{route}", n, "committed") for n, route in enumerate(slow, 1)])
        self.assertEqual([self.state()["checkpoints"][f"{SOURCE}/{r}"]["at"] for r in slow],
                         ["2026-12-15T09:11:10Z", "2026-12-15T09:15:20Z", "2026-12-15T09:19:30Z"])

    def test_a_short_lease_commits_a_batch_every_quarter_lease(self):
        quick = {route: s.ok for route in ("notices", "changes", "files")}
        self.runner.tick(T0, quick, clock=moving(20), seconds=60)  # batches every 15 s, not every FLUSH (30 s)
        self.assertEqual([self.state()["checkpoints"][f"{SOURCE}/{r}"]["at"] for r in quick],
                         ["2026-12-15T09:07:20Z", "2026-12-15T09:07:40Z", "2026-12-15T09:08:00Z"])

    def test_a_tick_never_runs_a_check_whose_lease_it_lost(self):
        ran, other = [], self.worker("w2")

        def notices(source, lease):
            ran.append("notices")
            other.enable(SOURCE, False)  # an operator switches the source off mid-tick
            return dict(found=1)
        checks = {route: (lambda source, lease, route=route: ran.append(route) or {}) for route in ROUTES}
        result = self.runner.tick(T0, checks | dict(notices=notices), clock=moving(40))
        refused = "refused: Switched off: the source is no longer enabled"
        self.assertEqual(ran, ["notices"])
        self.assertEqual([(e["key"], e["result"]) for e in result["ran"]],
                         [(f"{SOURCE}/{route}", refused) for route in ROUTES])
        self.assertEqual(sorted(self.state()["leases"]), sorted(f"{SOURCE}/{route}" for route in ROUTES))


if __name__ == "__main__":
    unittest.main()
