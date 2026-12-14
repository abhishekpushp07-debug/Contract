"""Inspect saved attachment links without contacting the publisher."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .report import resolve

REPORT = "document-locators.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P043.{n:02}": (n,) for n in range(1, 27)},
    "C043.01": (1,),
    "C043.02": (2, 3),
    **{f"C043.{n:02}": (n + 1,) for n in range(3, 26)},
}


class _Parser(ArgumentParser):
    def error(self, message):
        super().error("Check the operation, selection and file arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["locators"])
    parser.add_argument("operation", choices=["resolve"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P043.01–26, C043.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/locators-resolve"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for proof in planned:
                print(proof["pocket"], proof["case"], proof["result"])
        else:
            _write(args.out / REPORT, resolve(_read(args.input)))
            print("Private locator history written.")
    except (ValueError, TypeError, AssertionError, OSError, RecursionError, OverflowError):
        print("Locator resolution failed. Check the input and destination.", file=sys.stderr)
        return 1
    return 0
