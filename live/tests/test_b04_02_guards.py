"""B04.02 guards: a schedule names a known route and zone and tiles the day; an overdue route is due from the end
of its last checkpointed window, however many windows it missed."""
import unittest

import _b04_1_support as s

s.arm()

T0, SOURCE = s.T0, s.SOURCE


class ScheduleGuards(s.Store):
    def test_tripwire_fires(self):
        s.prove_tripwire(self)

    def test_an_unknown_route_zone_or_too_short_interval_is_refused_and_nothing_changes(self):
        for pattern, call in (("^Unknown route$", lambda: self.runner.schedule("bids", 900)),
                              ("^Unknown time zone$", lambda: self.runner.schedule("files", 10800, "PST")),
                              ("^An interval must tile the calendar day$", lambda: self.runner.schedule("notices", 30))):
            with self.subTest(pattern=pattern):
                self.assert_rejected(pattern, call)
        self.runner.schedule("notices", 60)
        self.assertEqual(self.state()["schedules"]["notices"], dict(interval=60, tz="IST"))

    def test_a_route_that_missed_windows_is_due_from_its_last_checkpoint(self):
        self.runner.tick(T0, dict(notices=s.ok))
        later = "2026-12-15T09:47:00Z"
        notices, = (r for r in self.runner.status(later) if r["route"] == "notices")
        self.assertEqual((notices["start"], notices["state"], notices["due_at"], notices["late_seconds"]),
                         ("2026-12-15T09:45:00Z", "overdue", "2026-12-15T09:15:00Z", 1920))


if __name__ == "__main__":
    unittest.main()
