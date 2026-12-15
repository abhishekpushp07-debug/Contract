"""B04.07: budgets are keyed by host; two portals on one host share its allowance by weight."""
import unittest

import _b04_2_support as s

s.arm()

HOSTS = {"nic.example": dict(daily=10), "other.example": dict(daily=4)}
PORTALS = {"a": ("nic.example", 3), "b": ("nic.example", 2), "c": ("other.example", 1)}


class Shared(s.Base):
    def setUp(self):
        self.led = s.ledger(HOSTS, PORTALS)

    def fill(self):
        for n in range(10):
            self.led.submit(f"a{n}", "a", "discovery")
            self.led.submit(f"b{n}", "b", "discovery")
            self.led.submit(f"c{n}", "c", "discovery")

    def test_two_portals_cannot_each_spend_the_whole_host_allowance(self):
        self.fill()
        out = self.led.drain()
        by = {k: sorted(r["page"] for r in out if r["portal"] == k) for k in "abc"}
        self.assertEqual({k: len(v) for k, v in by.items()}, dict(a=6, b=4, c=4))  # 10*3/5, 10*2/5, other host
        self.assertEqual(self.led.state["used"]["nic.example"]["total"], 10)
        self.assertEqual(self.led.cap("a") + self.led.cap("b"), 10)
        self.assertEqual(len(self.led.state["outstanding"]), 30 - 14)

    def test_replay_changes_nothing(self):
        self.fill()
        self.led.drain()
        before = self.led.snapshot()
        self.fill()
        self.assertEqual(self.led.drain(), [])
        self.assertEqual(self.led.snapshot(), before)

    def test_a_portal_on_an_unknown_host_is_rejected(self):
        from live.traffic import Ledger
        with self.assertRaisesRegex(ValueError, "Unknown host for portal z"):
            Ledger(HOSTS, {"z": ("nowhere.example", 1)}, s.Clock())
        self.assert_unchanged(self.led, lambda: self.led.submit("a1", "z", "discovery"), "Rejected page")


if __name__ == "__main__":
    unittest.main()
