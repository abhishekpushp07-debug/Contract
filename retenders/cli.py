"""Trace a fresh invitation using cited, local issuer records."""
import argparse
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .resolver import link_successor


REPORT = "retenders-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P066.{n:02}": (n,) for n in range(1, 27)},
    **{f"C066.{n:02}": (n,) for n in range(1, 21)},
    "C066.21": (21, 22),
    **{f"C066.{n:02}": (n + 1,) for n in range(22, 26)},
}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["retenders"])
    parser.add_argument("command", choices=["link-successor"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P066.01–26, C066.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/retenders-link-successor"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(number) for number in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
        else:
            _write(args.out / REPORT, link_successor(_read(args.input)))
            print("Private lineage decision written.")
    except (ValueError, OSError, AssertionError, RecursionError, OverflowError, sqlite3.Error):
        print("Lineage replay failed. Check evidence, scope and output paths.", file=sys.stderr)
        return 1
    return 0
