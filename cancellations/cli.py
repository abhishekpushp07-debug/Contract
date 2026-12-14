"""Apply local cancellation evidence or verify a saved example."""
import argparse
import os
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .reducer import apply_cancellation

REPORT = "cancellations-decision.json"
CASES = {"all": range(1, 27)}
for number in range(1, 27):
    CASES[f"P065.{number:02}"] = [number]
    CASES.setdefault(f"C065.{number - int(number > 7):02}", []).append(number)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["cancellations"])
    parser.add_argument("operation", choices=["apply-cancellation"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P065.01–26, C065.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Offline cancellation panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/cancellations"))
    args = parser.parse_args(argv)
    previous = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for result in planned:
                path = args.out / result["case"] / REPORT
                print(result["case"], result["pocket"], result["result"], path)
        else:
            decision = apply_cancellation(_read(args.input))
            _write(args.out / REPORT, decision)
            print("Private cancellation decision written.", decision["status"])
    except (ValueError, OSError, AssertionError, sqlite3.Error, RecursionError, OverflowError):
        print("Could not verify cancellation evidence or write output.", file=sys.stderr)
        return 1
    finally:
        os.umask(previous)
    return 0
