"""B04.02: new notices, changes, files, archives and awards each keep their own schedule, so a successful
invitation (new notices) run leaves every other route's overdue check visible on its own."""
import unittest

import _b04_1_support as s

s.arm()

from live.runner import window  # noqa: E402  (imported after the tripwire)

T0, SOURCE = s.T0, s.SOURCE
# route: (interval, window start UTC, end UTC); every window here falls on the IST day 2026-12-15.
PLAN = dict(notices=(900, "2026-12-15T09:00:00Z", "2026-12-15T09:15:00Z"),
            changes=(3600, "2026-12-15T08:30:00Z", "2026-12-15T09:30:00Z"),
            files=(10800, "2026-12-15T06:30:00Z", "2026-12-15T09:30:00Z"),
            archives=(86400, "2026-12-14T18:30:00Z", "2026-12-15T18:30:00Z"),
            awards=(43200, "2026-12-15T06:30:00Z", "2026-12-15T18:30:00Z"))
LATE = dict(changes=2220, files=9420, archives=52620, awards=9420)  # seconds from window start to T0


def row(route, state, due_at, late, error=None):
    interval, start, _ = PLAN[route]
    return dict(key=f"{SOURCE}/{route}", source=SOURCE, route=route, interval=interval, tz="IST",
                window=s.wid(SOURCE, route, interval, "IST", start), start=start, day="2026-12-15", state=state,
                due_at=due_at, error=error, late_seconds=late)


def failing(source, lease):
    raise TimeoutError("synthetic")


class Routes(s.Store):
    def test_tripwire_fires(self):
        s.prove_tripwire(self)

    def test_an_invitation_run_leaves_each_other_route_overdue_on_its_own(self):
        result = self.runner.tick(T0, dict(notices=s.ok))
        self.assertEqual(result["overdue"], [f"{SOURCE}/{r}" for r in ("changes", "files", "archives", "awards")])
        self.assertEqual(self.runner.status(T0), [row("notices", "done", PLAN["notices"][2], 0)] + [
            row(route, "overdue", PLAN[route][1], LATE[route]) for route in ("changes", "files", "archives", "awards")])
        self.assertEqual(len({r["window"] for r in self.runner.status(T0)}), 5)
        # The next invitation window opens; files is still owed from 06:30 and is not hidden by it.
        later = "2026-12-15T09:22:00Z"
        self.assertEqual(self.runner.tick(later, dict(notices=s.ok))["ran"][0]["result"], "committed")
        files = [r for r in self.runner.status(later) if r["route"] == "files"]
        self.assertEqual(files, [row("files", "overdue", PLAN["files"][1], 10320)])

    def test_windows_tile_the_ist_day_and_instants_stay_utc(self):
        before, after = "2026-12-14T18:29:59Z", "2026-12-14T18:30:00Z"  # 23:59:59 and 00:00 IST
        self.assertEqual([(w["start"], w["end"], w["day"]) for w in
                          (window(SOURCE, "archives", 86400, "IST", at) for at in (before, after))],
                         [("2026-12-13T18:30:00Z", "2026-12-14T18:30:00Z", "2026-12-14"),
                          ("2026-12-14T18:30:00Z", "2026-12-15T18:30:00Z", "2026-12-15")])
        self.runner.schedule("archives", 86400, "UTC")
        archives = [r for r in self.runner.status(after) if r["route"] == "archives"]
        self.assertEqual([(r["start"], r["day"], r["window"]) for r in archives],
                         [("2026-12-14T00:00:00Z", "2026-12-14", s.wid(SOURCE, "archives", 86400, "UTC",
                                                                       "2026-12-14T00:00:00Z"))])

    def test_a_failed_route_stays_overdue_while_the_others_are_done(self):
        checks = {route: s.ok for route in PLAN} | dict(files=failing)
        result = self.runner.tick(T0, checks)
        self.assertEqual([(e["key"], e["result"]) for e in result["ran"]],
                         [(f"{SOURCE}/{r}", "failed" if r == "files" else "committed") for r in PLAN])
        self.assertEqual(result["overdue"], [f"{SOURCE}/files"])
        files = [r for r in self.runner.status(T0) if r["route"] == "files"]
        self.assertEqual(files, [row("files", "overdue", PLAN["files"][1], LATE["files"],
                                     error=dict(at=T0, epoch=3, error="TimeoutError"))])

    def test_an_interval_that_does_not_tile_the_day_is_refused_and_nothing_changes(self):
        self.assert_rejected("An interval must tile the calendar day", lambda: self.runner.schedule("files", 7 * 60))
        self.assertEqual(self.state()["schedules"]["files"], dict(interval=10800, tz="IST"))

    def test_a_replayed_run_and_schedule_write_nothing(self):
        self.runner.tick(T0, dict(notices=s.ok))
        self.runner.schedule("files", 10800)  # already the default, so nothing is written
        again = self.assert_no_write(lambda: self.runner.tick(T0, dict(notices=s.ok)))
        self.assertEqual(again["ran"], [])
        self.assert_no_write(lambda: self.runner.schedule("files", 10800))
        self.assertEqual(self.state()["rev"], 4)


if __name__ == "__main__":
    unittest.main()
