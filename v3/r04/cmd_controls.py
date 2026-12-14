"""R04.12/R04.13/R04.14/R04-2: small offline controls over the real tenderctl commands."""
import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import threading
import types
from unittest import mock

import safeio
from v3.r04 import cmd_probe

SYNTHETIC = True

# R04.12: the eight newest public routes stand in for the eight private tools (not in this repository).
EIGHT_STANDINS = (("trail reconstruct", "trail.cli"), ("recovery restore", "recovery.cli"),
                  ("freshness measure", "freshness.cli"), ("access authorize", "access.cli"),
                  ("dispatch deliver", "dispatch.cli"), ("completeness compare-manifest", "completeness.cli"),
                  ("recall score-matches", "recall.cli"), ("watches evaluate", "watches.cli"))
SHARED_PREFIX = (("amendment apply", "amendment.cli", "amendments.cli"),
                 ("schedule simulate", "cadence.cli", "scheduler.cli"),
                 ("coverage evaluate", "policy.cli", "register.cli"),
                 ("sources discover", "sources.cli", "sources.onboard_cli"))


def spy_dispatch(table, extra_modules=()):
    """Invoke tenderctl per selector with spy handlers; return {selector: [module names called]}."""
    dispatcher = cmd_probe.tenderctl()
    calls = []
    spies = {}
    for name in {module for _selector, module in table} | set(extra_modules):
        spy = types.ModuleType(name)
        spy.main = (lambda module: lambda argv=None: calls.append((module, tuple(argv or ()))) or 0)(name)
        spies[name] = spy
    result = {}
    with mock.patch.dict(sys.modules, spies):
        for selector, _module in table:
            start = len(calls)
            code = dispatcher.main([*selector.split(), "--case", "SYNTHETIC"])
            result[selector] = {"exit": code, "calls": [module for module, _argv in calls[start:]]}
    return result


# R04.13: one byte buffer, at and above the 4 MiB limit these six commands now share. Both sets are
# legacy commands (the eight additional routes are private); the limit is not yet owner-documented.
LIMIT = 4 * 1024 * 1024
EARLY_LEGACY = ("coverage evaluate", "network decide", "rights evaluate")
LATER_LEGACY_STANDINS = ("identity resolve", "lots inspect", "drift diagnose")


def buffer(size, last="a"):
    """A synthetic UTF-8 JSON panel of exactly size bytes whose final padding letter is last."""
    head, tail = b'{"synthetic": true, "pad": "', b'"}'
    body = size - len(head) - len(tail) - len(last.encode())
    return head + b"a" * body + last.encode() + tail


def limit_trial(command, path, out):
    """Run one command on a buffer; report the bounded reader's verdict, exit code and any write."""
    seen = []
    original = safeio.read_input

    def spy(target, limit=safeio.DEFAULT_LIMIT):
        try:
            data = original(target, limit)
        except safeio.SafeIOError as error:
            seen.append((limit, error.code))
            raise
        seen.append((limit, len(data)))
        return data

    with mock.patch.object(safeio, "read_input", spy):
        code, _out, err = cmd_probe.run(command, ["--input", str(path), "--out", str(out)])
    return {"exit": code, "reader": seen, "wrote": out.exists() and any(out.rglob("*")),
            "leaks": cmd_probe.leaks(err, path.parent)}


# R04.14: the C001.10 two-destination regression.
PAIR = ("C001", "coverage evaluate", 10)
PAIR_CASES = ("P001.10", "P001.11")
PAIR_REPORT = "coverage-decision.json"


def run_pair(out, selector="C001.10", command="coverage evaluate"):
    return cmd_probe.run(command, ["--case", selector, "--out", str(out)])


def state(root):
    """Every entry under root with its SHA-256, so a rejected run can be compared byte for byte."""
    return cmd_probe.tree(root) if Path(root).exists() else {}


def pair_digest(root):
    digest = sha256()
    for case in PAIR_CASES:
        payload = (Path(root) / case / PAIR_REPORT).read_bytes()
        digest.update(case.encode())
        digest.update(sha256(payload).digest())
    return digest.hexdigest()


def inodes(root):
    """Published files and their inode numbers (another writer's staged temporaries excluded)."""
    return {p.relative_to(root).as_posix(): p.stat().st_ino for p in sorted(Path(root).rglob("*"))
            if p.is_file() and not p.name.startswith(safeio.STAGE_PREFIX)}


def concurrent_pair(out, command="coverage evaluate", selector="C001.10"):
    """Two writers stage the same pair; the second publishes only after the first finished.

    Returns each writer's exit code, the file identities seen when the first writer finished, and leaks.
    """
    staged = threading.Barrier(2)
    order = threading.Lock()
    results, seen = {}, []

    def hook(plan):
        staged.wait(timeout=30)
        order.acquire()

    def writer(name):
        try:
            results[name] = run_pair(out, selector, command)[0]
            if not seen:
                seen.append(inodes(out))
        finally:
            if order.locked():
                order.release()

    with mock.patch.object(safeio, "BEFORE_PUBLISH", hook):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            threads = [threading.Thread(target=writer, args=(n,)) for n in ("first", "second")]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=60)
    return results, (seen[0] if seen else {}), cmd_probe.leaks(stderr.getvalue(), out)


# R04-2: one routed component missing from the checkout.
def missing_dependency(missing, *runs):
    """With one module unavailable, dispatch each (selector, args) through tenderctl in turn.

    Returns [(exit code, error text)] per run, all inside the same missing-module state.
    """
    dispatcher = cmd_probe.tenderctl()
    results = []
    with mock.patch.dict(sys.modules, {missing: None}):
        for selector, args in runs:
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                try:
                    code = dispatcher.main([*selector.split(), *args])
                except ImportError:
                    code = "uncaught-import-error"
                except SystemExit as stop:
                    code = stop.code
            results.append((code, stderr.getvalue()))
    return results


def json_digest(path):
    return sha256(json.dumps(json.loads(Path(path).read_bytes()), sort_keys=True).encode()).hexdigest()
