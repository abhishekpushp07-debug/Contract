"""Classify offline issuer result extracts or verify synthetic examples."""
import argparse
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .projection import classify_outcome


REPORT = "awards-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P068.{n:02}": (n,) for n in range(1, 27)},
    **{f"C068.{n:02}": tuple(i for i in range(1, 27) if i - (i > 3) == n)
       for n in range(1, 26)},
}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["awards"])
    parser.add_argument("command", choices=["classify-outcome"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P068.01–26, C068.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="One private issuer panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/awards-classify-outcome"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for result in planned:
                path = args.out / result["case"] / REPORT
                print(result["pocket"], result["case"], result["result"], path)
        else:
            _write(args.out / REPORT, classify_outcome(_read(args.input)))
            print("Private outcome report written.")
    except (ValueError, OSError, RecursionError, OverflowError, sqlite3.Error, AssertionError):
        print("Outcome read failed. Check scopes, evidence, chronology and output path.",
              file=sys.stderr)
        return 1
    return 0
