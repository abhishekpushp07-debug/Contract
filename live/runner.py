"""B04-1 Runner: a persistent local worker that cron or a systemd timer starts with `tick`, so due checks run
after the interactive session that set them up has ended. Standard library and this repository only.

    python3 -m live.runner init    --state-dir DIR --token FILE             # make a 0600 token and enrol it
    python3 -m live.runner enable  --state-dir DIR --token FILE --source S  # every source starts off
    python3 -m live.runner tick    --state-dir DIR --token FILE --checks pkg.module:CHECKS  # cron or systemd

Authorisation is a local token file: regular, not a link, this user's, 0600, 32 to 4096 bytes. `init` creates one
and enrols its SHA-256 once; every transaction compares the presented token's digest with it inside the lock.

The job store is a private directory holding runner.json and runner.lock. A transaction takes an exclusive flock
on runner.lock, reads, and only if something changed encodes once, writes and fsyncs a temporary file, os.replace's
it over runner.json and fsyncs the directory. A crash leaves the old file or the new one, the kernel frees a dead
process's lock, and a store of another format or shape is refused, never started afresh. runner.lock is not
gepnic_run's `lock`; the crawl's STOP file here stops a tick before it reads the store or runs a check.

A source runs only once its switch is explicitly on. Each route (new notices, changes, files, archives, awards)
has its own interval and time zone; its windows tile that zone's calendar day (IST by default) and stored instants
are UTC. A window's id, the SHA-256 of [source, route, interval, tz, start], is its run identity.

A claim grants the next epoch of one monotonic counter. Commit, renew and release must present the epoch of the
current lease, not expired and not before its grant, for a source still on, and a checkpoint is replaced only by a
higher epoch for a window not earlier than its own: a worker back from an expired lease cannot overwrite its
successor, and an abandoned lease admits one replacement once it expires. A tick claims every due check in one
transaction, runs the checks outside the lock and commits their results, each fenced, in one transaction at least
every FLUSH seconds (renewing the leases still waiting) and one at the end, so its cost is linear in the number of
sources; a crash loses only the results since the last batch. Clocks are injected; workers share one host clock.
"""
import argparse
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
import fcntl
from functools import lru_cache, partial
from hashlib import sha256
import hmac
import importlib
import json
import os
from pathlib import Path
import secrets
import stat
import sys
import time

from budget.model import code, digest, encode
from live.fields import IST
from live.gepnic_run import KILL
from policy.model import require
from scheduler.model import age, plus
from validators.metadata import stamp, utc

ROUTES = dict(notices=900, changes=3600, files=10800, archives=86400, awards=43200)  # default seconds
ZONES = dict(IST=IST, UTC=UTC)
LEASE = 600  # seconds: longer than gepnic_run's default 300-second wall
FLUSH = 30  # seconds at most between a tick's commit batches (a quarter of a shorter lease)
MAX_OUTCOME = 4096
FORMAT = 1
JOB = ("source", "route", "interval", "tz", "start", "end", "day")
SHAPE = dict(rev=int, auth=(str, type(None)), epoch=int, sources=dict, jobs=dict, leases=dict, checkpoints=dict,
             schedules=dict)


class _State(dict):
    """The store inside one transaction; it is written back, whole and once, only if `changed` was set."""
    changed = False


def _private(info, what):
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1
            and not info.st_mode & 0o077, f"Unauthorised: {what} must be a 0600 file of this user")


def make_token(path):
    """Create a token file, 0600, holding 32 random bytes as hex. It never overwrites a file."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as out:
        out.write(secrets.token_hex(32) + "\n")


def read_token(path):
    """The SHA-256 of a private token file's content, or a refusal."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        raise ValueError("Unauthorised: no readable token file") from None
    with os.fdopen(fd, "rb") as file:
        _private(os.fstat(file.fileno()), "the token")
        secret = file.read(4097).strip()
    require(32 <= len(secret) <= 4096, "Unauthorised: the token must hold 32 to 4096 bytes")
    return sha256(secret).hexdigest()


@lru_cache(maxsize=256)
def _frame(interval, tz, now):
    """(start, end, calendar day) of the window holding `now`: the same for every source on one schedule."""
    local = utc(now).astimezone(ZONES[tz])
    midnight = local.replace(hour=0, minute=0, second=0)
    start = midnight + timedelta(seconds=int((local - midnight).total_seconds()) // interval * interval)
    begin = stamp(start.astimezone(UTC))
    return begin, plus(begin, interval), start.date().isoformat()


def window(source, route, interval, tz, now):
    """The window of `interval` seconds holding UTC `now`, counted from midnight in `tz`, with its run id."""
    begin, end, day = _frame(interval, tz, now)
    return dict(id=digest([source, route, interval, tz, begin]), source=source, route=route, interval=interval,
                tz=tz, start=begin, end=end, day=day)


def _outcome(value):
    """A check's result as stored: a JSON object of at most MAX_OUTCOME bytes."""
    try:
        text = encode(value) if isinstance(value, dict) else ""
    except (TypeError, ValueError):
        text = ""
    require(0 < len(text.encode()) <= MAX_OUTCOME, "An outcome must be a JSON object of at most 4 KiB")
    return json.loads(text)


def _length(seconds):
    require(type(seconds) is int and 1 <= seconds <= 86400, "A lease lasts 1 to 86400 seconds")
    return seconds


class Runner:
    """One worker's handle on the store. Each public method is one transaction under the store lock."""

    def __init__(self, state_dir, token, *, worker="runner"):
        self.token, self.worker = read_token(token), code(worker)
        self.dir = Path(state_dir).absolute()
        self.dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = self.dir.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o022,
                "Unauthorised: the state directory must be this user's and not group or world writable")
        self.file = self.dir / "runner.json"

    @contextmanager
    def _txn(self, enrolling=False):
        fd = os.open(self.dir / "runner.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            _private(os.fstat(fd), "runner.lock")
            fcntl.flock(fd, fcntl.LOCK_EX)
            state = self._load()
            require(enrolling or (state["auth"] and hmac.compare_digest(state["auth"], self.token)),
                    "Unauthorised: this token is not enrolled")
            yield state
            if state.changed:
                done = state["checkpoints"]  # a job ends once a checkpoint reaches its window
                state["jobs"] = {i: j for i, j in state["jobs"].items()
                                 if done.get(f"{j['source']}/{j['route']}", {}).get("start", "") < j["start"]}
                state["rev"] += 1
                self._save(state)
        finally:
            os.close(fd)

    def _load(self):
        try:
            fd = os.open(self.file, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            return _State(format=FORMAT, rev=0, auth=None, epoch=0, sources={}, jobs={}, leases={}, checkpoints={},
                          schedules={route: dict(interval=seconds, tz="IST") for route, seconds in ROUTES.items()})
        with os.fdopen(fd, "rb") as file:
            _private(os.fstat(file.fileno()), "runner.json")
            try:
                state = json.loads(file.read())
            except ValueError:
                state = None
        require(isinstance(state, dict) and state.get("format") == FORMAT
                and all(isinstance(state.get(key), kind) for key, kind in SHAPE.items())
                and set(ROUTES) <= state["schedules"].keys(), "Corrupt store: refusing to start fresh")
        return _State(state)

    def _save(self, state):
        temp = self.dir / "runner.json.tmp"
        try:
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as out:
                out.write(encode(state).encode())
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp, self.file)
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
        fd = os.open(self.dir, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def enrol(self):
        """Register this token once. The same token again writes nothing; another one is refused."""
        with self._txn(enrolling=True) as state:
            require(state["auth"] is None or hmac.compare_digest(state["auth"], self.token),
                    "Unauthorised: the store is enrolled to another token")
            state.changed, state["auth"] = state["auth"] is None, self.token

    def enable(self, source, on):
        """The explicit per-source switch. Only True runs a source."""
        require(type(on) is bool, "The enable switch takes true or false only")
        with self._txn() as state:
            state.changed = state["sources"].get(code(source)) != dict(enabled=on)
            state["sources"][source] = dict(enabled=on)

    def schedule(self, route, interval, tz="IST"):
        """Set one route's own interval and time zone. Windows must tile the calendar day."""
        require(route in ROUTES, "Unknown route")
        require(type(interval) is int and 60 <= interval <= 86400 and 86400 % interval == 0,
                "An interval must tile the calendar day")
        require(tz in ZONES, "Unknown time zone")
        with self._txn() as state:
            state.changed = state["schedules"][route] != dict(interval=interval, tz=tz)
            state["schedules"][route] = dict(interval=interval, tz=tz)

    def _row(self, state, source, route, now):
        plan, key = state["schedules"][route], f"{source}/{route}"
        win = window(source, route, plan["interval"], plan["tz"], now)
        last, lease = state["checkpoints"].get(key), state["leases"].get(key)
        due = win["start"] if last is None else min(last["end"], win["start"])
        if state["sources"][source]["enabled"] is not True:
            status = "off"
        elif last and last["start"] >= win["start"]:
            status, due = "done", win["end"]
        elif lease and now < lease["expires"]:
            status = "leased"
        else:
            status = "overdue"
        job = state["jobs"].get(win["id"], {})
        row = dict(key=key, source=source, route=route, interval=win["interval"], tz=win["tz"], window=win["id"],
                   start=win["start"], day=win["day"], state=status, due_at=due, error=job.get("error"),
                   late_seconds=age(now, due) if status in ("overdue", "leased") else 0)
        return row, win

    def _rows(self, state, now):
        utc(now)
        return [self._row(state, source, route, now) for source in sorted(state["sources"]) for route in ROUTES]

    def status(self, now):
        """Every route of every named source at `now`: off, done, leased or overdue, each on its own schedule."""
        with self._txn() as state:
            return [row for row, _ in self._rows(state, now)]

    def claim(self, source, route, now, seconds=LEASE):
        """Lease the window holding `now` if it is overdue. None when off, done or leased to anyone."""
        require(route in ROUTES, "Unknown route")
        _length(seconds)
        utc(now)
        with self._txn() as state:
            if code(source) not in state["sources"]:
                return None
            row, win = self._row(state, source, route, now)
            if row["state"] != "overdue":
                return None
            return self._grant(state, row, win, now, seconds)

    def _grant(self, state, row, win, now, seconds):
        state["epoch"] += 1
        job = state["jobs"].setdefault(win["id"], {k: win[k] for k in JOB} | dict(attempts=0, error=None))
        job["attempts"] += 1
        lease = state["leases"][row["key"]] = dict(window=win["id"], worker=self.worker, epoch=state["epoch"],
                                                   granted=now, expires=plus(now, seconds))
        state.changed = True
        return dict(lease, key=row["key"])

    def _held(self, state, lease, now):
        """The stored lease this worker presents: same epoch and window, within its term, its source still on."""
        require(isinstance(lease, dict), "A lease is the object a claim returned")
        held = state["leases"].get(lease.get("key"))
        require(held is not None and held["epoch"] == lease.get("epoch") and held["worker"] == self.worker,
                "Fenced: the lease is not current")
        require(held["window"] == lease.get("window"), "Window mismatch: not this lease's run identity")
        require(utc(held["granted"]) <= utc(now), "Clock went back: this time is before the lease was granted")
        require(utc(now) < utc(held["expires"]), "Fenced: the lease has expired")
        source = state["jobs"][held["window"]]["source"]
        require(state["sources"][source]["enabled"] is True, "Switched off: the source is no longer enabled")
        return held

    def renew(self, lease, now, seconds=LEASE):
        """Extend a current, unexpired lease (a heartbeat). An expired lease cannot be revived or shortened."""
        _length(seconds)
        with self._txn() as state:
            return self._renew(state, lease, now, seconds)

    def _renew(self, state, lease, now, seconds):
        held = self._held(state, lease, now)
        before = held["expires"]
        held["expires"] = max(held["expires"], plus(now, seconds))
        state.changed |= held["expires"] != before
        return dict(held, key=lease["key"])

    def commit(self, lease, outcome, now):
        """Record the window's checkpoint and free its lease in one atomic write, if the lease is current."""
        outcome = _outcome(outcome)
        utc(now)
        with self._txn() as state:
            return self._commit(state, lease, outcome, now)

    def _commit(self, state, lease, outcome, now):
        last = state["checkpoints"].get(lease.get("key")) if isinstance(lease, dict) else None
        if last and (last["window"], last["epoch"], last["worker"]) == (
                lease.get("window"), lease.get("epoch"), self.worker):
            require(last["outcome"] == outcome, "Checkpoint already committed with another outcome")
            return dict(last)  # the same commit replayed: nothing is written
        held = self._held(state, lease, now)
        job = state["jobs"][held["window"]]
        require(last is None or (last["epoch"] < held["epoch"] and last["start"] <= job["start"]),
                "Fenced: a newer checkpoint exists")
        key = lease["key"]
        last = state["checkpoints"][key] = dict(window=held["window"], start=job["start"], end=job["end"],
                                                day=job["day"], epoch=held["epoch"], worker=self.worker, at=now,
                                                outcome=outcome)
        del state["leases"][key]
        state.changed = True
        return dict(last)

    def release(self, lease, error, now):
        """Free a current lease after a failed check. The window stays overdue and keeps the error."""
        with self._txn() as state:
            self._release(state, lease, error, now)

    def _release(self, state, lease, error, now):
        held = self._held(state, lease, now)
        state["jobs"][held["window"]]["error"] = dict(at=now, epoch=held["epoch"], error=str(error)[:200])
        del state["leases"][lease["key"]]
        state.changed = True

    def tick(self, now, checks, *, clock=None, seconds=LEASE):
        """What cron or systemd calls: run each overdue check of each enabled source that has a handler.
        `checks` maps a route to check(source, lease) -> a small JSON object. Results are fenced at clock()."""
        clock, stop, every = clock or (lambda: now), self.dir / KILL, min(FLUSH, _length(seconds) / 4)
        if stop.exists():
            return dict(status="stopped", stopped="kill-switch", at=now, ran=[])
        with self._txn() as state:  # one read-modify-write claims every due check
            leases = [self._grant(state, row, win, now, seconds) for row, win in self._rows(state, now)
                      if row["state"] == "overdue" and row["route"] in checks]
        ran, steps, lost, last, n = [], [], set(), utc(now), 0
        while n < len(leases) and not stop.exists():
            lease, n = leases[n], n + 1
            if lease["epoch"] in lost:
                continue
            source, route = lease["key"].split("/")
            try:
                outcome = _outcome(checks[route](source, dict(lease)))
            except Exception as error:  # the check failed: free the lease, keep the window overdue
                steps.append((lease, partial(self._release, lease=lease, error=type(error).__name__), "failed"))
            else:
                steps.append((lease, partial(self._commit, lease=lease, outcome=outcome), "committed"))
            if (utc(at := clock()) - last).total_seconds() >= every:  # commit this batch, renew the rest
                lost |= self._flush(steps + [(w, partial(self._renew, lease=w, seconds=seconds), None)
                                             for w in leases[n:] if w["epoch"] not in lost], at, ran)
                steps, last = [], utc(at)
        rest = [(w, partial(self._release, lease=w, error="kill-switch"), "released")
                for w in leases[n:] if w["epoch"] not in lost]  # what a stopped tick will not run
        overdue = []
        self._flush(steps + rest, clock(), ran, overdue)
        if stop.exists():
            return dict(status="stopped", stopped="kill-switch", at=now, ran=ran)
        return dict(status="done", at=now, ran=ran, overdue=overdue)

    def _flush(self, steps, at, ran, overdue=None):
        """One transaction for a batch of (lease, step, result); each step is fenced as a single call would be.
        Returns the epochs refused; fills `overdue`, if given, with the keys still overdue at `at`."""
        lost = set()
        with self._txn() as state:
            for lease, step, result in steps:
                try:
                    step(state, now=at)
                except ValueError as refusal:
                    lost.add(lease["epoch"])
                    result = f"refused: {refusal}"
                if result:
                    ran.append(dict(key=lease["key"], window=lease["window"], epoch=lease["epoch"], result=result))
            if overdue is not None:
                overdue += [row["key"] for row, _ in self._rows(state, at) if row["state"] == "overdue"]
        return lost


def _checks(spec):
    if spec is None:
        return {}
    module, _, name = spec.partition(":")
    try:
        checks = getattr(importlib.import_module(module), name)
    except (ImportError, AttributeError, ValueError):
        raise ValueError("Unknown checks: give module:NAME") from None
    require(isinstance(checks, dict) and all(map(callable, checks.values())), "Checks map a route to a function")
    return checks


def main(argv=None, *, clock=time.time, checks=None):
    """The command line for cron, systemd or an operator. Prints one JSON line; exit 3 on a refusal."""
    ap = argparse.ArgumentParser(prog="python3 -m live.runner", description="Run due checks without a session.")
    ap.add_argument("command", choices=("init", "enable", "disable", "status", "tick"))
    ap.add_argument("--state-dir", required=True)
    ap.add_argument("--token", required=True, help="a 0600 token file of this user; init creates it")
    ap.add_argument("--source", help="the source to switch on or off")
    ap.add_argument("--worker", default=f"runner-{os.getpid()}")
    ap.add_argument("--checks", help="module:NAME, a mapping of route to check function (tick)")
    args = ap.parse_args(argv)
    now = lambda: stamp(datetime.fromtimestamp(int(clock()), UTC))  # noqa: E731
    try:
        if args.command == "init" and not os.path.lexists(args.token):
            make_token(args.token)
        runner = Runner(args.state_dir, args.token, worker=args.worker)
        if args.command == "init":
            runner.enrol()
            doc = dict(status="enrolled")
        elif args.command in ("enable", "disable"):
            runner.enable(args.source, args.command == "enable")
            doc = dict(status=args.command + "d", source=args.source)
        elif args.command == "status":
            doc = dict(status="ok", checks=runner.status(now()))
        else:
            doc = runner.tick(now(), _checks(args.checks) if checks is None else checks, clock=now)
    except (OSError, ValueError) as error:
        doc = dict(status="refused", reason=str(error))
    print(json.dumps(doc, sort_keys=True, separators=(",", ":")))
    return 3 if doc["status"] == "refused" else 0


if __name__ == "__main__":
    sys.exit(main())
