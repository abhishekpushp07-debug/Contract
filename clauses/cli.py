"""Index private, evidence-linked PDF clauses or replay local examples."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .index import extract_sections

REPORT = "clauses-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P057.{n:02}": (n,) for n in range(1, 27)}}
for n in range(1, 26):
    CASES[f"C057.{n:02}"] = (9, 10) if n == 9 else (n+int(n > 9),)


class _Parser(ArgumentParser):
    def error(self, message):
        super().error("Check clause command arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["clauses"])
    parser.add_argument("operation", choices=["extract-sections"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P057.01–26, C057.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Checked PDF request")
    parser.add_argument("--out", type=Path, default=Path("evidence/clauses-extract-sections"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for result in planned:
                print(result["case"], result["pocket"], result["result"])
        else:
            _write(args.out / REPORT, extract_sections(_read(args.input)))
            print("Private clause index saved.")
    except (ValueError, OSError, TypeError, RecursionError, OverflowError, sqlite3.Error, AssertionError):
        print("Clause indexing failed. Check the request and output directory.", file=sys.stderr)
        return 1
    return 0
