"""Compare two private evidence packets or run offline examples."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .compare import replay

REPORT = "diffing-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P064.{i:02}": (i,) for i in range(1, 27)}}
for i in range(1, 26):
    CASES[f"C064.{i:02}"] = (3, 4) if i == 3 else (i + int(i > 3),)


class _Parser(ArgumentParser):
    def error(self, message):
        super().error("Check comparison arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["diffing"])
    parser.add_argument("operation", choices=["compare"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, help="Private comparison request")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P064.01–26, C064.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/diffing-compare"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                print(report["case"], report["pocket"], report["result"])
        else:
            _write(args.out / REPORT, replay(_read(args.input)))
            print("Private comparison saved.")
    except (ValueError, TypeError, RecursionError, OverflowError, OSError, AssertionError, sqlite3.Error):
        print("Comparison failed. Check evidence and output directory.", file=sys.stderr)
        return 1
    return 0
