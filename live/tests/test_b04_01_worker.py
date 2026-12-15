"""B04.01: an authorised worker, a durable job store and an explicit per-source switch. Cron triggers a due
check after the interactive session that set it up has ended."""
from contextlib import redirect_stdout
import io
import json
import os
import unittest

import _b04_1_support as s

s.arm()

from live.runner import KILL, ROUTES, main  # noqa: E402  (imported after the tripwire)

T0, SOURCE = s.T0, s.SOURCE
NOTICES = s.wid(SOURCE, "notices", 900, "IST", "2026-12-15T09:00:00Z")
REST = [f"{SOURCE}/{route}" for route in ("changes", "files", "archives", "awards")]
# The operator's interactive session: each command is a process that exits.
SESSION = "sys.exit(main(sys.argv[3:]))\n"
# Cron: a new session with no terminal runs the tick command at T0. Its check reports how it was started.
CRON = ("sys.exit(main(['tick', '--state-dir', sys.argv[3], '--token', sys.argv[4], '--worker', 'cron',\n"
        "               '--checks', '_b04_1_support:CRON_CHECKS'], clock=lambda: float(sys.argv[5])))\n")


def never(source, lease):
    raise AssertionError("a check ran")


class Worker(s.Store):
    def test_tripwire_fires(self):
        s.prove_tripwire(self)

    def test_cron_runs_the_due_check_after_the_interactive_session_ends(self):
        state, token = self.tmp / "cli", self.tmp / "cli.token"
        session = [self.child(SESSION, "init", "--state-dir", state, "--token", token),
                   self.child(SESSION, "enable", "--state-dir", state, "--token", token, "--source", SOURCE),
                   self.child(SESSION, "disable", "--state-dir", state, "--token", token, "--source", "gem")]
        self.assertEqual([(p.returncode, json.loads(p.stdout)) for p in session],
                         [(0, dict(status="enrolled")), (0, dict(status="enabled", source=SOURCE)),
                          (0, dict(status="disabled", source="gem"))])
        self.assertEqual(token.stat().st_mode & 0o777, 0o600)
        cron = self.child(CRON, state, token, s.T0_SECONDS, detached=True)
        self.assertEqual((cron.returncode, cron.stderr), (0, ""))
        self.assertEqual(json.loads(cron.stdout), dict(status="done", at=T0, overdue=REST, ran=[
            dict(key=f"{SOURCE}/notices", window=NOTICES, epoch=1, result="committed")]))
        self.assertEqual(json.loads((state / "runner.json").read_text())["checkpoints"], {f"{SOURCE}/notices": dict(
            window=NOTICES, start="2026-12-15T09:00:00Z", end="2026-12-15T09:15:00Z", day="2026-12-15", epoch=1,
            worker="cron", at=T0, outcome=dict(source=SOURCE, leader=True, tty=False))})

    def test_only_a_source_switched_on_runs(self):
        self.runner.enable("gem", False)
        calls = []
        checks = {route: lambda source, lease, route=route: calls.append((source, route)) or s.ok(source, lease)
                  for route in ROUTES}
        result = self.runner.tick(T0, checks)
        self.assertEqual(calls, [(SOURCE, route) for route in ROUTES])
        self.assertEqual([(e["key"], e["epoch"], e["result"]) for e in result["ran"]],
                         [(f"{SOURCE}/{route}", n, "committed") for n, route in enumerate(ROUTES, 1)])
        self.assertEqual([(row["key"], row["state"]) for row in self.runner.status(T0)],
                         [(f"{SOURCE}/{r}", "done") for r in ROUTES] + [(f"gem/{r}", "off") for r in ROUTES])
        self.assertIsNone(self.runner.claim("gem", "notices", T0))
        self.assertIsNone(self.runner.claim("never-named", "notices", T0))
        self.assertEqual(self.state()["sources"], {SOURCE: dict(enabled=True), "gem": dict(enabled=False)})

    def test_the_crawl_kill_switch_stops_a_tick_before_any_check(self):
        (self.dir / KILL).write_text("")
        result = self.assert_no_write(lambda: self.runner.tick(T0, dict(notices=never)))
        self.assertEqual(result, dict(status="stopped", stopped="kill-switch", at=T0, ran=[]))

    def test_a_token_others_can_read_is_refused_and_nothing_changes(self):
        os.chmod(self.token, 0o644)
        out = io.StringIO()
        argv = ["tick", "--state-dir", str(self.dir), "--token", str(self.token)]
        with redirect_stdout(out):
            code = self.assert_no_write(lambda: main(argv, clock=lambda: s.T0_SECONDS, checks=dict(notices=never)))
        self.assertEqual((code, json.loads(out.getvalue())), (3, dict(
            status="refused", reason="Unauthorised: the token must be a 0600 file of this user")))

    def test_a_replayed_tick_writes_nothing(self):
        first = self.runner.tick(T0, dict(notices=s.ok))
        self.assertEqual(first["ran"], [dict(key=f"{SOURCE}/notices", window=NOTICES, epoch=1, result="committed")])
        again = self.assert_no_write(lambda: self.runner.tick(T0, dict(notices=never)))
        self.assertEqual(again, dict(status="done", at=T0, ran=[], overdue=REST))
        self.assert_no_write(self.runner.enrol)
        self.assert_no_write(lambda: self.runner.enable(SOURCE, True))
        self.assertEqual((self.state()["rev"], self.state()["epoch"]), (4, 1))


if __name__ == "__main__":
    unittest.main()
