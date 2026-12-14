"""Compare scoped field assertions from a private register or run synthetic checks."""
import argparse
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .resolution import resolve


REPORT = "fact-resolution.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P037.{n:02}": (n,) for n in range(1, 27)},
    **{f"C037.{n:02}": (n,) for n in range(1, 14)},
    "C037.14": (14, 15),
    **{f"C037.{n:02}": (n + 1,) for n in range(15, 26)},
}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["conflicts"])
    parser.add_argument("command", choices=["resolve"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P037.01–26, C037.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Approved local JSON evidence")
    parser.add_argument("--out", type=Path, default=Path("evidence/conflicts-resolve"))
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
            _write(args.out / REPORT, resolve(_read(args.input)))
            print("Private comparison written.")
    except (ValueError, OSError, RecursionError, OverflowError, sqlite3.Error, AssertionError,
            KeyError, TypeError):
        print("Comparison failed. Check evidence, clocks and output path.", file=sys.stderr)
        return 1
    return 0
