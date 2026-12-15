"""B04.06: at a host's request ceiling the next page waits, outstanding; it is never dropped or counted done."""
import unittest

import _b04_2_support as s

s.arm()

from live.traffic import ist_day  # noqa: E402  (imported after the tripwire)

HOSTS = {"h.example": dict(daily=3)}
PORTALS = {"p": ("h.example", 1)}
PAGES = [f"p{n}" for n in range(1, 6)]


class Ceilings(s.Base):
    def setUp(self):
        self.clock = s.Clock()
        self.led = s.ledger(HOSTS, PORTALS, self.clock)
        for page in PAGES:
            self.led.submit(page, "p", "discovery")

    def test_the_page_at_the_ceiling_waits_and_stays_outstanding(self):
        out = self.led.drain()
        self.assertEqual([(r["page"], r["at"]) for r in out],
                         [(p, "2026-12-15T17:30:00Z") for p in ("p1", "p2", "p3")])
        self.assertEqual(self.led.state["released"], ["p1", "p2", "p3"])
        self.assertEqual([o["page"] for o in self.led.state["outstanding"]], ["p4", "p5"])
        self.assertEqual(self.led.drain(), [])  # still waiting: not dropped, not done
        self.assertEqual([o["page"] for o in self.led.state["outstanding"]], ["p4", "p5"])

    def test_the_budget_day_resets_at_ist_midnight_and_the_waiting_pages_go(self):
        self.led.drain()
        self.clock.now = s.MIDNIGHT - 1
        self.assertEqual((ist_day(self.clock()), self.led.drain()), ("2026-12-15", []))
        self.clock.now = s.MIDNIGHT
        self.assertEqual(ist_day(self.clock()), "2026-12-16")
        self.assertEqual([r["page"] for r in self.led.drain()], ["p4", "p5"])
        self.assertEqual(self.led.state["outstanding"], [])

    def test_replay_of_the_same_input_adds_nothing(self):
        self.led.drain()
        before = self.led.snapshot()
        self.assertEqual([self.led.submit(p, "p", "discovery") for p in PAGES], [False] * 5)
        self.assertEqual(self.led.drain(), [])
        self.assertEqual(self.led.snapshot(), before)

    def test_a_mutated_page_is_rejected_with_no_state_change(self):
        self.assert_unchanged(self.led, lambda: self.led.submit("p9", "ghost", "discovery"), "Rejected page")

    def test_retry_after_holds_the_host_and_is_capped(self):
        self.led.backoff("h.example", 9999)
        self.assertEqual(self.led.state["until"], {"h.example": s.T0 + 300.0})
        self.assertEqual(self.led.drain(), [])
        self.clock.now += 300
        self.assertEqual(len(self.led.drain()), 3)
        self.assert_unchanged(self.led, lambda: self.led.backoff("h.example", -1), "Rejected back-off")

    def test_the_gap_between_requests_to_one_host_is_kept(self):
        led = s.ledger(HOSTS, PORTALS, self.clock, gap=8.0)
        for page in PAGES:
            led.submit(page, "p", "discovery")
        self.assertEqual([r["page"] for r in led.drain()], ["p1"])
        self.clock.now += 7
        self.assertEqual(led.drain(), [])
        self.clock.now += 1
        self.assertEqual([r["page"] for r in led.drain()], ["p2"])


if __name__ == "__main__":
    unittest.main()
