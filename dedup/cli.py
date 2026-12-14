"""Adjudicate private cross-posts or replay the synthetic examples."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .adjudicator import adjudicate

REPORT = "crosspost-decision.json"
CASES = {"all": tuple(range(1, 27))}
for i in CASES["all"]:
    CASES[f"P032.{i:02}"] = (i,)
    pocket = f"C032.{i - (i > 19):02}"
    CASES[pocket] = CASES.get(pocket, ()) + (i,)


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["dedup"])
    parser.add_argument("operation", choices=["adjudicate"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P032.01–26, C032.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/dedup-adjudicate"))
    args = parser.parse_args(argv)
    try:
        if args.input:
            _write(args.out / REPORT, adjudicate(_read(args.input)))
            print("Private cross-post decision written.")
        else:
            from .proofs import prove
            planned = [prove(number) for number in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
    except (AssertionError, OSError, ValueError, RecursionError, TypeError, OverflowError, sqlite3.Error):
        print("Check cross-post evidence, scope and destination.", file=sys.stderr)
        return 1
    return 0
