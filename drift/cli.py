"""Inspect saved listing comparisons or run the synthetic drift cases."""
import argparse
import json
import os
from pathlib import Path
import sys

from adapter.cli import _unique, _write_new
from policy.model import require
from .diagnosis import diagnose, MAX_INPUT

FILE = "parser-drift.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P030.{n:02}": (n,) for n in range(1, 27)},
    **{f"C030.{n:02}": (n,) for n in range(1, 22)},
    "C030.22": (22, 23),
    **{f"C030.{n:02}": (n + 1,) for n in range(23, 26)},
}


def _invalid_number(value):
    raise ValueError("Invalid number")


def main(argv=None):
    os.umask(0o077)
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["drift"])
    parser.add_argument("command", choices=["diagnose"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P030.01–26, C030.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/drift-diagnose"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            for number in CASES[args.case]:
                report = prove(number)
                path = args.out / report["case"] / FILE
                _write_new(path, report)
                print(report["pocket"], report["case"], report["result"], path)
        else:
            require(args.input.is_file() and not args.input.is_symlink(), "Expected regular file")
            with args.input.open("rb") as stream:
                raw = stream.read(MAX_INPUT + 1)
            require(len(raw) <= MAX_INPUT, "Input too large")
            panel = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_invalid_number)
            _write_new(args.out / FILE, diagnose(panel))
            print("Private drift report written.")
    except (ValueError, OSError, RecursionError, OverflowError, AssertionError):
        print("Drift check failed. Use a valid panel and a fresh destination.", file=sys.stderr)
        return 1
    return 0
