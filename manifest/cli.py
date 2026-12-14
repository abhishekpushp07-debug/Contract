"""Inspect a private offline document panel or run synthetic checks."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .report import discover

REPORT = "expected-documents.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P041.{n:02}": (n,) for n in range(1, 27)},
    **{f"C041.{n:02}": (n,) for n in range(1, 24)},
    "C041.24": (24, 25),
    "C041.25": (26,),
}


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["manifest"])
    parser.add_argument("operation", choices=["discover"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P041.01–26, C041.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/manifest-discover"))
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
            _write(args.out / REPORT, discover(_read(args.input)))
            print("Private document checklist written.")
    except (ValueError, TypeError, AssertionError, OSError, RecursionError, OverflowError, sqlite3.Error):
        print("Manifest failed. Check the input, evidence and destination.", file=sys.stderr)
        return 1
    return 0
