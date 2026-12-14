"""Replay reviewed lifecycle extracts or check synthetic offline examples."""
import argparse
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .projection import project


REPORT = "status-timeline.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P034.{i:02}": (i,) for i in range(1, 27)},
    **{f"C034.{i:02}": (i,) for i in range(1, 11)},
    "C034.11": (11, 12),
    **{f"C034.{i:02}": (i + 1,) for i in range(12, 26)},
}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["lifecycle"])
    parser.add_argument("command", choices=["replay"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P034.01–26, C034.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private offline JSON input")
    parser.add_argument("--out", type=Path, default=Path("evidence/lifecycle-replay"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for result in planned:
                path = args.out / result["case"] / REPORT
                print(result["pocket"], result["case"], result["result"], path)
        else:
            _write(args.out / REPORT, project(_read(args.input)))
            print("Private lifecycle report written.")
    except (AssertionError, ValueError, OSError, RecursionError, OverflowError, sqlite3.Error):
        print("Lifecycle replay failed. Check the evidence, dates, scopes and output path.", file=sys.stderr)
        return 1
    return 0
