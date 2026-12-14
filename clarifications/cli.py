"""Check a private pre-bid packet or run synthetic examples."""
import argparse
import os
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .minutes import parse_minutes

REPORT = "clarifications-decision.json"
CASES = {"all": range(1, 27), **{f"P067.{i:02}": [i] for i in range(1, 27)}}
for i in range(1, 27):
    CASES.setdefault(f"C067.{i - int(i > 6):02}", []).append(i)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["clarifications"])
    parser.add_argument("operation", choices=["parse-minutes"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P067.01–26, C067.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/clarifications"))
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
            _write(args.out / REPORT, parse_minutes(_read(args.input)))
            print("Private clarification report written.")
    except (AssertionError, ValueError, OSError, RecursionError, OverflowError):
        print("Check the private minutes evidence and destination.", file=sys.stderr)
        return 1
    finally:
        os.umask(mask)
    return 0
