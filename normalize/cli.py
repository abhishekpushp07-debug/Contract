"""Normalize one saved tender table or verify the synthetic examples."""
import argparse
import json
import os
from pathlib import Path
import sys

from adapter.cli import PANEL_LIMIT, _unique, _write_new
from policy.model import require
from .report import normalize


_FILE = "normalized-field.json"
_CASES = {
    "all": tuple(range(1, 27)),
    **{f"P038.{n:02}": (n,) for n in range(1, 27)},
    "C038.01": (1,), "C038.02": (2, 3),
    **{f"C038.{n:02}": (n + 1,) for n in range(3, 26)},
}


def _reject(value):
    raise ValueError("Nonfinite number")


def main(argv=None):
    os.umask(0o077)
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["normalize"])
    parser.add_argument("command", choices=["field"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=_CASES, metavar="ID", help="P038.01–26, C038.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/normalize-field"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            for n in _CASES[args.case]:
                report = prove(n)
                path = args.out / report["case"] / _FILE
                _write_new(path, report)
                print(report["pocket"], report["case"], report["result"], path)
        else:
            require(args.input.is_file() and not args.input.is_symlink(), "Expected regular input")
            with args.input.open("rb") as handle:
                data = handle.read(PANEL_LIMIT + 1)
            require(len(data) <= PANEL_LIMIT, "Input too large")
            panel = json.loads(data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject)
            report = normalize(panel)
            _write_new(args.out / _FILE, report)
            print("Private normalization report written.", report["status"])
    except (ValueError, TypeError, RecursionError, OverflowError, OSError, AssertionError):
        print("Normalization failed. Check the input and use a new destination.", file=sys.stderr)
        return 1
    return 0
