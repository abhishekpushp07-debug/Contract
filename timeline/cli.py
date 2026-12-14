"""Project a private issuer register or exercise synthetic histories."""
import argparse
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from policy.model import fields
from .projection import project

REPORT = "timeline-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P069.{n:02}": (n,) for n in range(1, 27)},
         **{f"C069.{n:02}": tuple(i for i in range(1, 27) if i - (i > 3) == n)
            for n in range(1, 26)}}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["timeline"])
    parser.add_argument("command", choices=["project"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON with events and as_of")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P069.01–26, C069.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/timeline-project"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(number) for number in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for proof in planned:
                path = args.out / proof["case"] / REPORT
                print(proof["pocket"], proof["case"], proof["result"], path)
        else:
            panel = _read(args.input)
            fields(panel, "events as_of")
            _write(args.out / REPORT, project(**panel))
            print("Private timeline written.")
    except (ValueError, OSError, RecursionError, OverflowError, sqlite3.Error, AssertionError):
        print("Timeline failed. Check clocks, issuer, evidence and output path.", file=sys.stderr)
        return 1
    return 0
