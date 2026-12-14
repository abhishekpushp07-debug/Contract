"""Verify an offline object ledger against the saved transfers and policies."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .report import reconcile

CASES = {
    "all": tuple(range(1, 27)),
    **{f"P045.{n:02}": (n,) for n in range(1, 27)},
    "C045.01": (1, 2),
    **{f"C045.{n:02}": (n + 1,) for n in range(2, 26)},
}
NAME = "object-references.json"


class _Parser(ArgumentParser):
    def error(self, message):
        super().error("Check the operation and file arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["objects"])
    parser.add_argument("operation", choices=["reconcile"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P045.01–26, C045.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/objects-reconcile"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, NAME, planned)
            for record in planned:
                print(record["case"], record["pocket"], record["result"])
        else:
            _write(args.out / NAME, reconcile(_read(args.input)))
            print("Private object receipt written.")
    except (ValueError, OSError, RecursionError, OverflowError, AssertionError):
        print("Object verification failed. Check evidence and destination.", file=sys.stderr)
        return 1
    return 0
