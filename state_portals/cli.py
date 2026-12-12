"""Inspect approved offline state portal samples or replay synthetic cases."""

import argparse
import json
import os
from pathlib import Path
import stat
import sys

from adapter.cli import _unique, _write_new, PANEL_LIMIT
from policy.model import require
from . import inspect


CASES = {
    "all": tuple(range(1, 27)),
    **{f"P024.{n:02}": (n,) for n in range(1, 27)},
    "C024.01": (1, 2),
    **{f"C024.{n:02}": (n + 1,) for n in range(2, 26)},
}
REPORT = "state-tenant-observation.json"


def _read(path):
    require(path.is_file() and not path.is_symlink(), "Expected a regular file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        require(stat.S_ISREG(os.fstat(handle.fileno()).st_mode), "Expected a regular file")
        data = handle.read(PANEL_LIMIT + 1)
    require(len(data) <= PANEL_LIMIT, "Input too large")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                      parse_constant=lambda _: require(False, "Nonfinite number"))


def _publish(path, data):
    require(not any(p.is_symlink() for p in path.parents), "Symlinked output directory")
    _write_new(path, data)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["state"])
    parser.add_argument("operation", choices=["inspect"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P024.01–26, C024.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="UTF-8 JSON capture panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/state-inspect"))
    args = parser.parse_args(argv)
    previous = os.umask(0o077)
    try:
        if args.input is not None:
            decision = inspect(_read(args.input))
            _publish(args.out / REPORT, decision)
            print("Private state report written.", decision["status"])
        else:
            from .proofs import prove
            for n in CASES[args.case]:
                report = prove(n)
                _publish(args.out / report["case"] / REPORT, report)
                print(report["pocket"], report["case"], report["result"])
    except (ValueError, AssertionError, OSError, OverflowError, RecursionError, TypeError):
        print("State inspection failed. Check the sample and use a fresh destination.", file=sys.stderr)
        return 1
    finally:
        os.umask(previous)
    return 0
