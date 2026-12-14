"""Inspect a local verified document or run offline format checks."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .report import inspect_document

REPORT = "inspection-report.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P046.{n:02}": (n,) for n in range(1, 27)},
    **{f"C046.{n:02}": (n,) for n in range(1, 10)},
    "C046.10": (10, 11),
    **{f"C046.{n:02}": (n + 1,) for n in range(11, 26)},
}


class _Parser(ArgumentParser):
    def error(self, message):
        super().error("Check operation and file arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["inspect"])
    parser.add_argument("operation", choices=["document"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P046.01–26, C046.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/inspect-document"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for record in planned:
                print(record["case"], record["pocket"], record["result"])
        else:
            _write(args.out / REPORT, inspect_document(_read(args.input)))
            print("Private inspection report written.")
    except (ValueError, TypeError, OSError, AssertionError, OverflowError, RecursionError):
        print("Inspection failed. Check evidence and output directory.", file=sys.stderr)
        return 1
    return 0
