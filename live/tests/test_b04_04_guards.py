"""B04.04 guards: a commit is fenced by worker, epoch, grant time, expiry and the source switch, and a checkpoint
that a restored or hand-edited store shows as newer is never replaced. Each refusal changes nothing."""
import unittest

import _b04_1_support as s

s.arm()

T0, SOURCE = s.T0, s.SOURCE
KEY = f"{SOURCE}/notices"
NEXT, AT = "2026-12-15T09:22:00Z", "2026-12-15T09:23:00Z"  # inside the next notices window, 09:15 to 09:30
NEWER = "^Fenced: a newer checkpoint exists$"


class FenceGuards(s.Store):
    def next_lease(self):
        """notices is checkpointed for 09:00 by epoch 1; then w1 holds epoch 2 for the 09:15 window."""
        self.runner.commit(self.runner.claim(SOURCE, "notices", T0), dict(found=1), T0)
        return self.runner.claim(SOURCE, "notices", NEXT)

    def test_tripwire_fires(self):
        s.prove_tripwire(self)

    def test_a_checkpoint_with_a_higher_epoch_is_never_replaced(self):
        lease = self.next_lease()
        self.edit(lambda state: state["checkpoints"][KEY].update(epoch=5))
        self.assert_rejected(NEWER, lambda: self.runner.commit(lease, dict(found=2), AT))

    def test_a_checkpoint_for_a_later_window_is_never_replaced(self):
        lease = self.next_lease()
        self.edit(lambda state: state["checkpoints"][KEY].update(start="2026-12-15T09:30:00Z",
                                                                  end="2026-12-15T09:45:00Z"))
        self.assert_rejected(NEWER, lambda: self.runner.commit(lease, dict(found=2), AT))

    def test_the_successor_commit_replaces_an_older_checkpoint(self):
        lease = self.next_lease()
        self.assertEqual({k: v for k, v in self.runner.commit(lease, dict(found=2), AT).items() if k != "window"},
                         dict(start="2026-12-15T09:15:00Z", end="2026-12-15T09:30:00Z", day="2026-12-15", epoch=2,
                              worker="w1", at=AT, outcome=dict(found=2)))

    def test_a_lease_presented_by_another_worker_is_refused(self):
        lease = self.runner.claim(SOURCE, "notices", T0)
        self.assert_rejected("^Fenced: the lease is not current$",
                             lambda: self.worker("w2").commit(lease, dict(found=2), T0))

    def test_a_commit_dated_before_its_lease_was_granted_is_refused(self):
        lease = self.runner.claim(SOURCE, "notices", T0)
        self.assert_rejected("^Clock went back: this time is before the lease was granted$",
                             lambda: self.runner.commit(lease, dict(found=2), "2026-12-15T09:06:59Z"))

    def test_a_commit_at_the_expiry_instant_is_refused(self):
        lease = self.runner.claim(SOURCE, "notices", T0)
        self.assert_rejected("^Fenced: the lease has expired$",
                             lambda: self.runner.commit(lease, dict(found=2), lease["expires"]))
        self.assertEqual(self.runner.commit(lease, dict(found=2), "2026-12-15T09:16:59Z")["epoch"], 1)

    def test_a_commit_after_the_source_was_switched_off_is_refused(self):
        lease = self.runner.claim(SOURCE, "notices", T0)
        self.runner.enable(SOURCE, False)
        self.assert_rejected("^Switched off: the source is no longer enabled$",
                             lambda: self.runner.commit(lease, dict(found=2), T0))


if __name__ == "__main__":
    unittest.main()
