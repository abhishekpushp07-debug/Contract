"""Classify the current reviewed copies in a private invitation."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .classify import classify

REPORT = "document-role.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P042.{n:02}": (n,) for n in range(1, 27)},
    **{f"C042.{n:02}": (n,) for n in range(1, 15)},
    "C042.15": (15, 16),
    **{f"C042.{n:02}": (n + 1,) for n in range(16, 26)},
}


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["documents"])
    parser.add_argument("operation", choices=["classify"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P042.01–26, C042.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/documents-classify"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(number) for number in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for result in planned:
                path = args.out / result["case"] / REPORT
                print(result["pocket"], result["case"], result["result"], path)
        else:
            _write(args.out / REPORT, classify(_read(args.input)))
            print("Private role report written.")
    except (ValueError, TypeError, AssertionError, OSError, RecursionError, OverflowError, sqlite3.Error):
        print("Classification failed. Check the source, receipt and destination.", file=sys.stderr)
        return 1
    return 0
