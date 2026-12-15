"""B04.04: leases expire, and a commit is fenced by the lease epoch inside its transaction, so a worker that
returns after its lease expired cannot replace its successor's newer checkpoint."""
from itertools import permutations
import threading
import unittest

import _b04_1_support as s

s.arm()

T0, SOURCE = s.T0, s.SOURCE
KEY = f"{SOURCE}/files"
FILES = s.wid(SOURCE, "files", 10800, "IST", "2026-12-15T06:30:00Z")
EXPIRY, TAKEN, LATE = "2026-12-15T09:17:00Z", "2026-12-15T09:18:00Z", "2026-12-15T09:19:00Z"
SUCCESSOR = dict(window=FILES, start="2026-12-15T06:30:00Z", end="2026-12-15T09:30:00Z", day="2026-12-15", epoch=2,
                 worker="w2", at=TAKEN, outcome=dict(found=7))


class Fencing(s.Store):
    def handover(self, folder=None):
        """w1 claims files at T0 and goes quiet; at expiry w2 claims. Returns (w1, its lease, w2, w2's lease)."""
        first, second = self.worker("w1", folder), self.worker("w2", folder)
        old = first.claim(SOURCE, "files", T0)
        return first, old, second, second.claim(SOURCE, "files", EXPIRY)

    def test_tripwire_fires(self):
        s.prove_tripwire(self)

    def test_the_successor_holds_the_next_epoch_and_commits_its_checkpoint(self):
        first, old, second, new = self.handover()
        self.assertEqual((old["epoch"], old["expires"], new["epoch"], new["expires"]),
                         (1, EXPIRY, 2, "2026-12-15T09:27:00Z"))
        self.assertEqual(second.commit(new, dict(found=7), TAKEN), SUCCESSOR)
        self.assertEqual(self.state()["checkpoints"], {KEY: SUCCESSOR})

    def test_a_worker_back_after_its_lease_expired_cannot_replace_the_newer_checkpoint(self):
        first, old, second, new = self.handover()
        second.commit(new, dict(found=7), TAKEN)
        self.assert_rejected("Fenced: the lease is not current", lambda: first.commit(old, dict(found=1), LATE))
        self.assertEqual(self.state()["checkpoints"], {KEY: SUCCESSOR})

    def test_every_interleaving_ends_with_the_successor_checkpoint(self):
        steps = dict(late=lambda w: w["first"].commit(w["old"], dict(found=1), "2026-12-15T09:17:30Z"),
                     claim=lambda w: w.update(new=w["second"].claim(SOURCE, "files", EXPIRY)),
                     commit=lambda w: w["second"].commit(w["new"], dict(found=7), TAKEN))
        finals, refusals = set(), []
        for order in (o for o in permutations(steps) if o.index("claim") < o.index("commit")):
            folder = self.fresh("-".join(order))[0]
            first, second = self.worker("w1", folder), self.worker("w2", folder)
            world = dict(first=first, second=second, old=first.claim(SOURCE, "files", T0))
            for step in order:
                if step == "late":
                    with self.assertRaises(ValueError) as caught:
                        steps[step](world)
                    refusals.append(str(caught.exception))
                else:
                    steps[step](world)
            self.assertEqual(self.state(folder)["checkpoints"], {KEY: SUCCESSOR})
            finals.add(self.stored(folder).replace(self.state(folder)["auth"].encode(), b""))
        self.assertEqual(refusals, ["Fenced: the lease has expired", "Fenced: the lease is not current",
                                    "Fenced: the lease is not current"])
        self.assertEqual(len(finals), 1)

    def test_the_epoch_fences_a_restarted_worker_with_the_same_name(self):
        old = self.runner.claim(SOURCE, "files", T0)
        again = self.worker("w1")  # the same name after a restart
        new = again.claim(SOURCE, "files", EXPIRY)
        self.assert_rejected("Fenced: the lease is not current",
                             lambda: self.runner.commit(old, dict(found=1), "2026-12-15T09:17:30Z"))
        self.assertEqual(again.commit(new, dict(found=7), TAKEN), dict(SUCCESSOR, worker="w1"))

    def test_a_slow_check_in_one_thread_loses_to_its_successor_in_another(self):
        started, resume, results = threading.Event(), threading.Event(), {}

        def slow(source, lease):
            started.set()
            resume.wait(60)
            return dict(found=1)
        a = threading.Thread(target=lambda: results.update(w1=self.runner.tick(T0, dict(files=slow),
                                                                                clock=lambda: LATE)))
        a.start()
        self.assertTrue(started.wait(60))
        results["w2"] = self.worker("w2").tick(EXPIRY, dict(files=lambda source, lease: dict(found=7)),
                                               clock=lambda: TAKEN)
        resume.set()
        a.join(60)
        self.assertEqual([r["ran"] for r in (results["w1"], results["w2"])], [
            [dict(key=KEY, window=FILES, epoch=1, result="refused: Fenced: the lease is not current")],
            [dict(key=KEY, window=FILES, epoch=2, result="committed")]])
        self.assertEqual(self.state()["checkpoints"], {KEY: SUCCESSOR})

    def test_replayed_commits_write_nothing(self):
        first, old, second, new = self.handover()
        second.commit(new, dict(found=7), TAKEN)
        self.assertEqual(self.assert_no_write(lambda: second.commit(new, dict(found=7), LATE)), SUCCESSOR)
        for _ in range(2):
            self.assert_rejected("Fenced", lambda: first.commit(old, dict(found=1), LATE))
        self.assertEqual(self.state()["rev"], 5)


if __name__ == "__main__":
    unittest.main()
