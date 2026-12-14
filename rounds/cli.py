"""Trace cancellation, withdrawal and replacement calls in a private register."""
import argparse
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .projection import trace


REPORT = "retender-lineage.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P036.{n:02}": (n,) for n in range(1, 27)},
    **{f"C036.{n:02}": (n,) for n in range(1, 9)},
    "C036.09": (9, 10),
    **{f"C036.{n:02}": (n + 1,) for n in range(10, 26)},
}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["rounds"])
    parser.add_argument("command", choices=["trace"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P036.01–26, C036.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private offline JSON register")
    parser.add_argument("--out", type=Path, default=Path("evidence/rounds-trace"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
        else:
            _write(args.out / REPORT, trace(_read(args.input)))
            print("Private round history written.")
    except (AssertionError, ValueError, OSError, RecursionError, OverflowError, sqlite3.Error):
        print("Round replay failed. Check registers, orders and paths.", file=sys.stderr)
        return 1
    return 0
