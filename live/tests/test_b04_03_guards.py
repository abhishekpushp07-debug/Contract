"""B04.03 guards: a replayed commit must carry the same outcome, an outcome is a small JSON object, a lease is the
object a claim returned, and a lease lasts 1 to 86400 seconds. Each refusal changes nothing."""
import unittest

import _b04_1_support as s

s.arm()

T0, SOURCE = s.T0, s.SOURCE
AT = "2026-12-15T09:08:00Z"
OUTCOME = "^An outcome must be a JSON object of at most 4 KiB$"
LENGTH = "^A lease lasts 1 to 86400 seconds$"


class CommitGuards(s.Store):
    def test_tripwire_fires(self):
        s.prove_tripwire(self)

    def test_a_replayed_commit_with_another_outcome_is_refused(self):
        lease = self.runner.claim(SOURCE, "notices", T0)
        self.runner.commit(lease, dict(found=2), AT)
        self.assert_rejected("^Checkpoint already committed with another outcome$",
                             lambda: self.runner.commit(lease, dict(found=3), AT))
        self.assertEqual(self.state()["checkpoints"][f"{SOURCE}/notices"]["outcome"], dict(found=2))

    def test_an_outcome_that_is_not_a_small_object_is_refused(self):
        lease = self.runner.claim(SOURCE, "notices", T0)
        for outcome in ([1], dict(text="a" * 4085), dict(when={1}), "found"):  # 4085: 4097 bytes
            with self.subTest(outcome=type(outcome).__name__):
                self.assert_rejected(OUTCOME, lambda: self.runner.commit(lease, outcome, AT))
        self.assertEqual(self.runner.commit(lease, dict(text="a" * 4084), AT)["epoch"], 1)  # exactly 4096 bytes

    def test_a_check_returning_no_object_fails_and_frees_its_lease(self):
        result = self.runner.tick(T0, dict(notices=lambda source, lease: ["found"]))
        self.assertEqual([(e["epoch"], e["result"]) for e in result["ran"]], [(1, "failed")])
        notices, = (r for r in self.runner.status(T0) if r["route"] == "notices")
        self.assertEqual((notices["state"], notices["error"]), ("overdue", dict(at=T0, epoch=1, error="ValueError")))

    def test_a_lease_that_is_not_a_claim_result_is_refused(self):
        self.runner.claim(SOURCE, "notices", T0)
        self.assert_rejected("^A lease is the object a claim returned$",
                             lambda: self.runner.commit("cppp/notices", dict(found=2), AT))

    def test_a_lease_length_outside_1_to_86400_seconds_is_refused(self):
        lease = self.runner.claim(SOURCE, "notices", T0, seconds=1)
        self.assertEqual(lease["expires"], "2026-12-15T09:07:01Z")
        for seconds in (0, 86401, 60.0):
            with self.subTest(seconds=seconds):
                self.assert_rejected(LENGTH, lambda: self.runner.claim(SOURCE, "files", T0, seconds))
                self.assert_rejected(LENGTH, lambda: self.runner.renew(lease, T0, seconds))
                self.assert_rejected(LENGTH, lambda: self.runner.tick(T0, dict(files=s.ok), seconds=seconds))


if __name__ == "__main__":
    unittest.main()
