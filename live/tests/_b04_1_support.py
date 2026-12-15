"""Offline tripwire, a private store and child processes for the B04-1 runner tests.

Arm the tripwire before importing live code; every child process arms it too. Sources, workers, tokens and
outcomes are invented. Instants are UTC; IST is UTC+05:30 with no daylight saving. No test sleeps: clocks are
injected, threads wait on events and child processes wait on a byte from the parent.
"""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from _b03_2_support import arm, prove_tripwire  # noqa: F401  (the same socket tripwire)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SOURCE = "cppp"
ROUTES = ("notices", "changes", "files", "archives", "awards")
T0 = "2026-12-15T09:07:00Z"  # 14:37 IST
T0_SECONDS = 1797325620
# argv[1] and argv[2] are this folder and the repository root; a body's own arguments follow from argv[3].
PRELUDE = ("import sys; sys.path[:0] = [sys.argv[1], sys.argv[2]]\n"
           "import _b04_1_support as s\ns.arm()\n"
           "import json, os, signal\nfrom live.runner import Runner, main, window\n")
# A worker process that waits for the parent's byte, then claims one route at one instant.
RACE = ("runner = Runner(sys.argv[3], sys.argv[4], worker=sys.argv[5])\nsys.stdin.read(1)\n"
        "print(json.dumps([window('cppp', sys.argv[6], int(sys.argv[7]), 'IST', sys.argv[8])['id'],\n"
        "                  runner.claim('cppp', sys.argv[6], sys.argv[8])]))\n")


def wid(source, route, interval, tz, start):
    """A run identity derived here, independently of the runner: SHA-256 of the canonical JSON list."""
    return sha256(json.dumps([source, route, interval, tz, start], sort_keys=True, ensure_ascii=False)
                  .encode()).hexdigest()


def ok(source, lease):
    """A check that succeeds and reports what it ran."""
    return dict(source=source, window=lease["window"])


def started(source, lease):
    """How the process running this check was started: cron's is a session leader with no terminal."""
    return dict(source=source, leader=os.getsid(0) == os.getpid(), tty=os.isatty(0))


CRON_CHECKS = dict(notices=started)  # what `tick --checks _b04_1_support:CRON_CHECKS` loads


class Store(unittest.TestCase):
    """A private state directory with an enrolled 0600 token and SOURCE switched on."""

    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dir, self.token, self.runner = self.fresh("state")

    def fresh(self, name):
        from live.runner import Runner, make_token
        folder, token = self.tmp / name, self.tmp / f"{name}.token"
        make_token(token)
        runner = Runner(folder, token, worker="w1")
        runner.enrol()
        runner.enable(SOURCE, True)
        return folder, token, runner

    def worker(self, name, folder=None):
        from live.runner import Runner
        return Runner(folder or self.dir, self.token if folder is None else Path(f"{folder}.token"), worker=name)

    def stored(self, folder=None):
        return ((folder or self.dir) / "runner.json").read_bytes()

    def state(self, folder=None):
        return json.loads(self.stored(folder))

    def assert_no_write(self, call):
        """call() leaves runner.json as it was: the same bytes and the same inode, so it was never replaced."""
        before, inode = self.stored(), (self.dir / "runner.json").stat().st_ino
        result = call()
        self.assertEqual(self.stored(), before)
        self.assertEqual((self.dir / "runner.json").stat().st_ino, inode)
        return result

    def edit(self, change):
        """Change runner.json in place, as a hand edit or a restored backup would; its mode stays 0600."""
        state = self.state()
        change(state)
        (self.dir / "runner.json").write_text(json.dumps(state))

    def cli(self, *argv, token=None):
        """main() on this store with the clock at T0: (exit code, the JSON line it printed)."""
        from live.runner import main
        out = io.StringIO()
        with redirect_stdout(out):
            code = main([*argv, "--state-dir", str(self.dir), "--token", str(token or self.token)],
                        clock=lambda: T0_SECONDS)
        return code, json.loads(out.getvalue())

    def assert_rejected(self, pattern, call):
        """call() raises ValueError matching pattern and writes nothing."""
        def refused():
            with self.assertRaisesRegex(ValueError, pattern):
                call()
        self.assert_no_write(refused)

    def command(self, body, *args):
        return [sys.executable, "-B", "-W", "error", "-c", PRELUDE + body, str(HERE), str(ROOT), *map(str, args)]

    def child(self, body, *args, detached=False):
        """Run body in a new Python process; detached means a new session with no terminal, as cron starts it."""
        return subprocess.run(self.command(body, *args), capture_output=True, text=True, timeout=120, check=False,
                              stdin=subprocess.DEVNULL, start_new_session=detached, cwd=ROOT)

    def race(self, route, interval, workers):
        """Start one RACE process per (worker, instant), release them together, return their [id, lease]."""
        procs = [subprocess.Popen(self.command(RACE, self.dir, self.token, name, route, interval, at), cwd=ROOT,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for name, at in workers]
        for proc in procs:
            proc.stdin.write("g")
            proc.stdin.close()
        outputs = [proc.communicate(timeout=120) for proc in procs]
        for proc, (_, err) in zip(procs, outputs):
            self.assertEqual((proc.returncode, err), (0, ""))
        return [json.loads(out) for out, _ in outputs]
