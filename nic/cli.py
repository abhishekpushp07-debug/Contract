"""Inspect saved NIC tables or replay original synthetic listing examples."""
import argparse
import json
import os
from pathlib import Path
import stat
import sys

from adapter.cli import PANEL_LIMIT, _unique, _write_new
from policy.model import require
from .inspection import inspect


CASES = {
    "all": tuple(range(1, 27)),
    **{f"P022.{n:02}": (n,) for n in range(1, 27)},
    **{f"C022.{n:02}": (n,) for n in range(1, 9)},
    "C022.09": (9, 10),
    **{f"C022.{n:02}": (n + 1,) for n in range(10, 26)},
}
REPORT = "nic-tenant-observation.json"


def _invalid(value):
    raise ValueError("Non-finite JSON value")


def _read(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as handle:
        require(stat.S_ISREG(os.fstat(handle.fileno()).st_mode), "Expected regular file")
        data = handle.read(PANEL_LIMIT + 1)
    require(len(data) <= PANEL_LIMIT, "Input too large")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_invalid)


def _publish(path, decision):
    require(not any(parent.is_symlink() for parent in path.parents), "Use a private directory")
    _write_new(path, decision)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["nic"])
    parser.add_argument("command", choices=["inspect"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P022.01–26, C022.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private UTF-8 JSON listing panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/nic-inspect"))
    args = parser.parse_args(argv)
    try:
        if args.input:
            result = inspect(_read(args.input))
            _publish(args.out / REPORT, result)
            print("Private NIC inspection written.")
        else:
            from .proofs import prove
            for n in CASES[args.case]:
                result = prove(n)
                path = args.out / result["case"] / REPORT
                _publish(path, result)
                print(result["pocket"], result["case"], result["result"], path)
    except (AssertionError, ValueError, OSError, RecursionError, OverflowError):
        print("NIC inspection failed. Check the panel and choose a fresh output.", file=sys.stderr)
        return 1
    return 0
