"""Inspect an offline package or replay drawing inventory examples."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .reader import inspect_members

REPORT = "drawings-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P059.{i:02}": (i,) for i in range(1, 27)},
    "C059.01": (1,),
    "C059.02": (2, 3),
    **{f"C059.{i:02}": (i+1,) for i in range(3, 26)},
}


class _Parser(ArgumentParser):
    def error(self, message):
        super().error("Check operation and file arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["drawings"])
    parser.add_argument("operation", choices=["inspect-members"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P059.01–26, C059.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON archive evidence")
    parser.add_argument("--out", type=Path, default=Path("evidence/drawings-inspect-members"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for record in planned:
                print(record["case"], record["pocket"], record["result"])
        else:
            _write(args.out / REPORT, inspect_members(_read(args.input)))
            print("Private drawing inventory written.")
    except (ValueError, TypeError, OSError, AssertionError, RecursionError, OverflowError):
        print("Drawing inspection failed. Check evidence and output directory.", file=sys.stderr)
        return 1
    return 0
