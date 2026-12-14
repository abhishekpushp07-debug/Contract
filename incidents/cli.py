"""Write one private incident report or reproduce local synthetic examples."""
from argparse import ArgumentParser
import os
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .console import handle

CASES = {
    "all": tuple(range(1, 27)),
    **{f"P088.{n:02}": (n,) for n in range(1, 27)},
    **{f"C088.{n:02}": (n,) for n in range(1, 7)},
    "C088.07": (7, 8),
    **{f"C088.{n:02}": (n + 1,) for n in range(8, 26)},
}
REPORT = "incidents-decision.json"


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["incidents"])
    parser.add_argument("operation", choices=["handle"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE", help="One offline incident snapshot")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P088.01–26, C088.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/incidents"))
    args = parser.parse_args(argv)
    old = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                print(report["pocket"], report["case"], report["result"])
        else:
            _write(args.out / REPORT, handle(_read(args.input)))
            print("Private incident report written.")
    except (ValueError, OSError, RecursionError, OverflowError, AssertionError):
        print("Incident review failed. Check evidence and use a fresh output.", file=sys.stderr)
        return 1
    finally:
        os.umask(old)
    return 0
