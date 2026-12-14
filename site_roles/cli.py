"""Resolve private lot locations or check synthetic worksite examples."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .resolver import resolve

CASES = {
    "all": tuple(range(1, 27)),
    **{f"P039.{n:02}": (n,) for n in range(1, 27)},
    **{f"C039.{n:02}": (n,) for n in range(1, 13)},
    "C039.13": (13, 14),
    **{f"C039.{n:02}": (n + 1,) for n in range(14, 26)},
}
REPORT = "location-assertions.json"


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["worksites"])
    parser.add_argument("command", choices=["resolve"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P039.01–26, C039.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="One private location panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/worksites-resolve"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for proof in planned:
                path = args.out / proof["case"] / REPORT
                print(proof["pocket"], proof["case"], proof["result"], path)
        else:
            _write(args.out / REPORT, resolve(_read(args.input)))
            print("Private location report written.")
    except (AssertionError, OSError, ValueError, RecursionError, OverflowError, sqlite3.Error):
        print("Location resolution failed. Check scope, evidence and destination.", file=sys.stderr)
        return 1
    return 0
