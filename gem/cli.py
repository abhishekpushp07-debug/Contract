"""Inspect a saved GeM register or replay synthetic evidence."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import safeio
from adapter.cli import _write_new
from .inspect import inspect
from .reader import PANEL_LIMIT, decode


REPORT = "gem-bid-record.json"
CASES = {"all": tuple(range(1, 27)),
         **{f"P023.{i:02}": (i,) for i in range(1, 27)},
         **{f"C023.{i:02}": (i,) for i in range(1, 4)},
         "C023.04": (4, 5),
         **{f"C023.{i:02}": (i + 1,) for i in range(5, 26)}}


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["gem"])
    parser.add_argument("command", choices=["inspect"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P023.01–26, C023.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="One offline JSON panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/gem-inspect"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(index) for index in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                print(report["pocket"], report["case"], report["result"])
        else:
            data = safeio.read_input(args.input, PANEL_LIMIT)
            report = inspect(decode(data))
            _write_new(args.out / REPORT, report)
            print("Private GeM report written.")
    except (AssertionError, ValueError, OSError, RecursionError, OverflowError, TypeError):
        print("GeM inspection failed. Check the input and output paths.", file=sys.stderr)
        return 1
    return 0
