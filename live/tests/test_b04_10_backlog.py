"""B04.10: a resumed archive backlog cannot take the reserved discovery and amendment allowances."""
import unittest

import _b04_2_support as s

s.arm()

HOSTS = {"h.example": dict(daily=100, reserve=dict(discovery=30, amendment=20))}
PORTALS = {"p": ("h.example", 1)}


class Backlog(s.Base):
    def setUp(self):
        self.led = s.ledger(HOSTS, PORTALS)
        for n in range(200):
            self.led.submit(f"arch{n}", "p", "archive")

    def used(self):
        return self.led.state["used"]["h.example"]

    def test_archive_takes_only_what_the_reservations_leave(self):
        self.assertEqual(len(self.led.drain()), 50)  # 100 - 30 - 20
        for n in range(30):
            self.led.submit(f"d{n}", "p", "discovery")
        for n in range(20):
            self.led.submit(f"a{n}", "p", "amendment")
        out = self.led.drain()
        self.assertEqual((len(out), [r["cls"] for r in out[:1]]), (50, ["amendment"]))
        self.assertEqual(self.used(), dict(total=100, classes=dict(archive=50, discovery=30, amendment=20),
                                           portals=dict(p=100)))
        self.assertEqual(len(self.led.state["outstanding"]), 150)  # archive waits; nothing dropped

    def test_urgent_work_arriving_with_the_backlog_still_gets_its_share(self):
        for n in range(30):
            self.led.submit(f"d{n}", "p", "discovery")
        for n in range(20):
            self.led.submit(f"a{n}", "p", "amendment")
        out = self.led.drain()
        self.assertEqual({c: sum(r["cls"] == c for r in out) for c in ("archive", "discovery", "amendment")},
                         dict(archive=50, discovery=30, amendment=20))

    def test_replay_adds_no_writes(self):
        self.led.drain()
        before = self.led.snapshot()
        for n in range(200):
            self.led.submit(f"arch{n}", "p", "archive")
        self.assertEqual(self.led.drain(), [])
        self.assertEqual(self.led.snapshot(), before)

    def test_a_reserve_for_archive_or_beyond_the_ceiling_is_rejected(self):
        from live.traffic import Ledger
        for reserve, pattern in ((dict(archive=5), "only discovery and amendment"),
                                 (dict(discovery=80, amendment=30), "exceed the daily ceiling")):
            with self.assertRaisesRegex(ValueError, pattern):
                Ledger({"h": dict(daily=100, reserve=reserve)}, {}, s.Clock())
        self.assert_unchanged(self.led, lambda: self.led.submit("x", "p", "bulk"), "Rejected page")


if __name__ == "__main__":
    unittest.main()
