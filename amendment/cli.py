"""Replay one reviewed amendment register or run deterministic offline examples."""
import argparse
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .projection import apply


REPORT = "amendment-impact.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P035.{i:02}": (i,) for i in range(1, 27)},
    **{f"C035.{i:02}": (i,) for i in range(1, 16)},
    "C035.16": (16, 17),
    **{f"C035.{i:02}": (i + 1,) for i in range(17, 26)},
}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["amendment"])
    parser.add_argument("command", choices=["apply"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P035.01–26, C035.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private offline JSON register")
    parser.add_argument("--out", type=Path, default=Path("evidence/amendment-apply"))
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
            _write(args.out / REPORT, apply(_read(args.input)))
            print("Private amendment report written.")
    except (AssertionError, ValueError, OSError, RecursionError, OverflowError, sqlite3.Error):
        print("Amendment replay failed. Check sources, history and paths.", file=sys.stderr)
        return 1
    return 0
