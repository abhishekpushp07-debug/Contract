"""Read a private local PDF evidence request or replay synthetic examples."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .report import replay

REPORT = "pdftext-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P052.{n:02}": (n,) for n in range(1, 27)}}
for n in range(1, 26):
    CASES[f"C052.{n:02}"] = (2, 3) if n == 2 else (n+int(n > 2),)


class _Arguments(ArgumentParser):
    def error(self, message):
        super().error("Check PDF evidence command and arguments")


def main(argv=None):
    parser = _Arguments(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["pdftext"])
    parser.add_argument("operation", choices=["extract-page"])
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--case", choices=CASES, metavar="ID", help="P052.01–26, C052.01–25 or all")
    choice.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/pdftext-extract-page"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for result in planned:
                print(result["case"], result["pocket"], result["result"])
        else:
            _write(args.out / REPORT, replay(_read(args.input)))
            print("Private PDF evidence saved.")
    except (ValueError, OSError, TypeError, OverflowError, RecursionError, AssertionError, sqlite3.Error):
        print("PDF evidence failed. Check private input and output path.", file=sys.stderr)
        return 1
    return 0
