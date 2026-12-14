"""Build table candidates from one local request or check synthetic examples."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .decoder import build_table


REPORT = "tables-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P054.{i:02}": (i,) for i in range(1, 27)}}
for i in range(1, 26):
    CASES[f"C054.{i:02}"] = (5, 6) if i == 5 else (i + int(i > 5),)


class _Arguments(ArgumentParser):
    def error(self, message):
        super().error("Check table command and arguments")


def main(argv=None):
    parser = _Arguments(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["tables"])
    parser.add_argument("operation", choices=["build-table"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P054.01–26, C054.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/tables-build-table"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for record in planned:
                print(record["case"], record["pocket"], record["result"])
        else:
            _write(args.out / REPORT, build_table(_read(args.input)))
            print("Private table evidence saved.")
    except (ValueError, TypeError, OSError, OverflowError, RecursionError, AssertionError, sqlite3.Error):
        print("Table decoding failed. Check private evidence and output location.", file=sys.stderr)
        return 1
    return 0
