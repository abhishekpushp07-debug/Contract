"""Group check B04-2: the traffic budget holds per host, shares by portal, spares unchanged notices, plans the
final day at 112 checks and keeps reserved allowances when an archive backlog resumes."""
import unittest

import _b04_2_support as s

s.arm()

from live.traffic import checks_in_final_day, plan_detail_fetches, plan_final_day  # noqa: E402

HOSTS = {"nic.example": dict(daily=100, reserve=dict(discovery=30, amendment=20))}
PORTALS = {"a": ("nic.example", 1), "b": ("nic.example", 1)}


class GroupCheck(s.Base):
    def test_the_pockets_hold_together(self):
        led = s.ledger(HOSTS, PORTALS)
        for n in range(300):
            led.submit(f"arch-a{n}", "a", "archive")
            led.submit(f"arch-b{n}", "b", "archive")
        for n in range(10):
            led.submit(f"disc{n}", "a", "discovery")
            led.submit(f"amend{n}", "b", "amendment")
        led.drain()
        used = led.state["used"]["nic.example"]
        self.assertEqual(used["total"], 100)  # the host ceiling holds
        self.assertEqual(used["portals"], dict(a=50, b=50))  # neither portal took the whole host
        self.assertEqual((used["classes"]["discovery"], used["classes"]["amendment"]), (10, 10))
        self.assertEqual(len(led.state["outstanding"]), 600 + 20 - 100)  # the rest wait; none dropped
        plan = plan_detail_fetches("cppp", {"cppp": True}, {"n1": "2", "n2": "1"}, {"n1": "1", "n2": "1"})
        self.assertEqual((plan["fetch"], plan["skipped"]), (["n1"], ["n2"]))
        self.assertEqual(checks_in_final_day()["total"], 112)
        self.assertTrue(plan_final_day(300, 1, extra_pages=2)["over_budget"])

    def test_each_pocket_mutation_is_rejected_without_a_change(self):
        led = s.ledger(HOSTS, PORTALS)
        led.submit("x", "a", "archive")
        for call, pattern in ((lambda: led.submit("y", "ghost", "archive"), "Rejected page"),
                              (lambda: led.backoff("nowhere", 1), "Rejected back-off")):
            self.assert_unchanged(led, call, pattern)
        for call, pattern in ((lambda: plan_detail_fetches("cppp", {"cppp": 1}, {}, {}), "permission"),
                              (lambda: checks_in_final_day(slow=700), "divide an hour")):
            with self.assertRaisesRegex(ValueError, pattern):
                call()


if __name__ == "__main__":
    unittest.main()
