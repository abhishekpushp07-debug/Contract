"""Group check B04-1: after the session ends, cron runs due checks, each route on its own window. A worker that
dies holding a lease blocks its window until expiry; then one replacement takes the run identity and the dead
worker's late commit is fenced out."""
import json
import signal
import unittest

import _b04_1_support as s

s.arm()

from live.runner import Runner, make_token  # noqa: E402  (imported after the tripwire)

T0, SOURCE = s.T0, s.SOURCE
KEY = f"{SOURCE}/changes"
FLUSHED = "2026-12-15T09:07:30Z"  # the cron clock reads 30 s later after each check: the first batch commits
EARLY, EXPIRY, TAKEN = "2026-12-15T09:17:29Z", "2026-12-15T09:17:30Z", "2026-12-15T09:18:00Z"
WINDOWS = dict(notices=s.wid(SOURCE, "notices", 900, "IST", "2026-12-15T09:00:00Z"),
               changes=s.wid(SOURCE, "changes", 3600, "IST", "2026-12-15T08:30:00Z"),
               files=s.wid(SOURCE, "files", 10800, "IST", "2026-12-15T06:30:00Z"),
               archives=s.wid(SOURCE, "archives", 86400, "IST", "2026-12-14T18:30:00Z"),
               awards=s.wid(SOURCE, "awards", 43200, "IST", "2026-12-15T06:30:00Z"))
# Cron, in a new session with no terminal, on a clock that moves 30 s per reading: the notices check succeeds and
# its batch commits (renewing the waiting changes lease); then the changes check dies mid-run.
CRON = ("import itertools\nticks = itertools.count(int(sys.argv[5]), 30)\n"
        "def notices(source, lease):\n    return dict(found=3)\n"
        "def changes(source, lease):\n    os.kill(os.getpid(), signal.SIGKILL)\n"
        "main(['tick', '--state-dir', sys.argv[3], '--token', sys.argv[4], '--worker', 'cron'],\n"
        "     clock=lambda: float(next(ticks)), checks=dict(notices=notices, changes=changes))\n")


def never(source, lease):
    raise AssertionError("a check ran")


class GroupCheck(s.Store):
    def setUp(self):
        super().setUp()  # the interactive session: enrol the token, switch cppp on and gem off
        self.runner.enable("gem", False)
        cron = self.child(CRON, self.dir, self.token, s.T0_SECONDS, detached=True)
        self.assertEqual((cron.returncode, cron.stdout, cron.stderr), (-signal.SIGKILL, "", ""))
        self.dead = dict(key=KEY, **self.state()["leases"][KEY])

    def test_tripwire_fires(self):
        s.prove_tripwire(self)

    def test_routes_run_on_their_own_windows_and_one_replacement_takes_the_abandoned_one(self):
        self.assertEqual(self.dead, dict(key=KEY, window=WINDOWS["changes"], worker="cron", epoch=2, granted=T0,
                                         expires=EXPIRY))
        notices = self.state()["checkpoints"][f"{SOURCE}/notices"]
        self.assertEqual((notices["epoch"], notices["at"], notices["outcome"]), (1, FLUSHED, dict(found=3)))
        states = dict(notices="done", changes="leased", files="overdue", archives="overdue", awards="overdue")
        self.assertEqual([(r["key"], r["state"], r["window"]) for r in self.runner.status(T0)],
                         [(f"{SOURCE}/{route}", states[route], WINDOWS[route]) for route in states] +
                         [(f"gem/{route}", "off", s.wid("gem", route, *row)) for route, row in (
                             ("notices", (900, "IST", "2026-12-15T09:00:00Z")),
                             ("changes", (3600, "IST", "2026-12-15T08:30:00Z")),
                             ("files", (10800, "IST", "2026-12-15T06:30:00Z")),
                             ("archives", (86400, "IST", "2026-12-14T18:30:00Z")),
                             ("awards", (43200, "IST", "2026-12-15T06:30:00Z")))])
        early = self.assert_no_write(lambda: self.worker("w9").tick(EARLY, dict(changes=never)))
        self.assertEqual(early["ran"], [])
        results = self.race("changes", 3600, [(f"r{n}", EXPIRY) for n in range(4)])
        self.assertEqual({derived for derived, _ in results}, {WINDOWS["changes"]})
        winner, = (lease for _, lease in results if lease)
        self.assertEqual((winner["window"], winner["epoch"], winner["granted"]), (WINDOWS["changes"], 3, EXPIRY))
        with self.assertRaisesRegex(ValueError, "Fenced: the lease is not current"):
            self.worker("cron").commit(self.dead, dict(found=0), TAKEN)
        checkpoint = self.worker(winner["worker"]).commit(winner, dict(found=5), TAKEN)
        self.assertEqual((checkpoint["window"], checkpoint["epoch"], checkpoint["outcome"]),
                         (WINDOWS["changes"], 3, dict(found=5)))
        self.assertEqual([r["state"] for r in self.runner.status(TAKEN) if r["key"] == KEY], ["done"])

    def test_each_pocket_mutation_is_rejected_without_a_change(self):
        stranger = self.tmp / "stranger.token"
        make_token(stranger)
        before = (("B04.01", "Unauthorised: this token is not enrolled",
                   lambda: Runner(self.dir, stranger, worker="x").tick(T0, dict(files=never))),
                  ("B04.02", "An interval must tile the calendar day", lambda: self.runner.schedule("awards", 420)),
                  ("B04.05", "Fenced: the lease has expired", lambda: self.worker("cron").renew(self.dead, EXPIRY)))
        for pocket, pattern, call in before:
            with self.subTest(pocket=pocket):
                self.assert_rejected(pattern, call)
        lease = self.worker("r1").claim(SOURCE, "changes", EXPIRY)
        after = (("B04.03", "Window mismatch",
                  lambda: self.worker("r1").commit(dict(lease, window=WINDOWS["files"]), dict(found=5), TAKEN)),
                 ("B04.04", "Fenced: the lease is not current",
                  lambda: self.worker("cron").commit(self.dead, dict(found=0), TAKEN)))
        for pocket, pattern, call in after:
            with self.subTest(pocket=pocket):
                self.assert_rejected(pattern, call)
        self.assertEqual(self.state()["leases"][KEY]["epoch"], 3)

    def test_replay_writes_nothing(self):
        again = self.assert_no_write(lambda: self.child(CRON, self.dir, self.token, s.T0_SECONDS, detached=True))
        self.assertEqual((again.returncode, json.loads(again.stdout)), (0, dict(
            status="done", at=T0, ran=[], overdue=[f"{SOURCE}/{r}" for r in ("files", "archives", "awards")])))
        replacement = self.worker("r1")
        lease = replacement.claim(SOURCE, "changes", EXPIRY)
        checkpoint = replacement.commit(lease, dict(found=5), TAKEN)
        self.assertEqual(self.assert_no_write(lambda: replacement.commit(lease, dict(found=5), TAKEN)), checkpoint)
        self.assertIsNone(self.assert_no_write(lambda: replacement.claim(SOURCE, "changes", TAKEN)))
        self.assertEqual(self.state()["rev"], 7)


if __name__ == "__main__":
    unittest.main()
