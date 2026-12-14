"""Read private financial terms and milestones from saved evidence."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .report import replay

REPORT = "values-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P058.{n:02}": (n,) for n in range(1, 27)}}
for n in range(1, 26):
    CASES[f"C058.{n:02}"] = (19, 20) if n == 19 else (n + int(n > 19),)


class _Arguments(ArgumentParser):
    def error(self, message):
        super().error("Check command and arguments")


def main(argv=None):
    parser = _Arguments(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["values"])
    parser.add_argument("operation", choices=["normalize"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON evidence")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P058.01–26, C058.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/values-normalize"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for record in planned:
                print(record["case"], record["pocket"], record["result"])
        else:
            _write(args.out / REPORT, replay(_read(args.input)))
            print("Private value report saved.")
    except (OSError, ValueError, TypeError, AssertionError, OverflowError, RecursionError, sqlite3.Error):
        print("Value reading failed. Check the evidence and output location.", file=sys.stderr)
        return 1
    return 0
