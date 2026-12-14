"""Check a private amendment association or replay offline examples."""
import argparse
import os
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .resolution import replay

REPORT = "linking-decision.json"
CASES = {"all": range(1, 27), **{f"P062.{i:02}": [i] for i in range(1, 27)}}
for i in range(1, 27):
    CASES.setdefault(f"C062.{i - int(i > 23):02}", []).append(i)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["linking"])
    parser.add_argument("operation", choices=["resolve-parent"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P062.01–26, C062.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="One private JSON panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/linking"))
    args = parser.parse_args(argv)
    mask = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for proof in planned:
                path = args.out / proof["case"] / REPORT
                print(proof["pocket"], proof["case"], proof["result"], path)
        else:
            result = replay(_read(args.input))
            _write(args.out / REPORT, result)
            print("Private linking decision written.", result["status"])
    except (AssertionError, ValueError, OSError, RecursionError, OverflowError, sqlite3.Error):
        print("Parent resolution failed. Check the evidence and destination.", file=sys.stderr)
        return 1
    finally:
        os.umask(mask)
    return 0
