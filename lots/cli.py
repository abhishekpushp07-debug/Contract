"""Inspect one offline invitation or replay synthetic lot examples."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys

# Use exactly the same bounded private JSON and exclusive publication as C031.
import safeio
from identity.cli import _read, _write
from .tree import inspect

CASES = {
    "all": tuple(range(1, 27)),
    **{f"P033.{n:02}": (n,) for n in range(1, 27)},
    **{f"C033.{n:02}": (n,) for n in range(1, 14)},
    "C033.14": (14, 15),
    **{f"C033.{n:02}": (n + 1,) for n in range(15, 26)},
}
REPORT = "lot-tree.json"


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["lots"])
    parser.add_argument("command", choices=["inspect"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P033.01–26, C033.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private invitation and extracts")
    parser.add_argument("--out", type=Path, default=Path("evidence/lots-inspect"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
        else:
            _write(args.out / REPORT, inspect(_read(args.input)))
            print("Private lot tree written.")
    except (AssertionError, OSError, ValueError, RecursionError, OverflowError, sqlite3.Error):
        print("Lot inspection failed. Check the input, references and destination.", file=sys.stderr)
        return 1
    return 0
