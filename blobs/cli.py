"""Check a private original stream or replay synthetic storage cases."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .replay import replay

CASES = {"all": tuple(range(1, 27)), **{f"P083.{n:02}": (n,) for n in range(1, 27)},
         **{f"C083.{n:02}": (n,) for n in range(1, 7)}, "C083.07": (7, 8),
         **{f"C083.{n:02}": (n + 1,) for n in range(8, 26)}}
NAME = "blobs-decision.json"


class _Parser(ArgumentParser):
    def error(self, message):
        super().error("Check the operation and file arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["blobs"])
    parser.add_argument("operation", choices=["commit-stream"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P083.01–26, C083.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/blobs"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, NAME, planned)
            for record in planned:
                print(record["case"], record["pocket"], record["result"])
        else:
            _write(args.out / NAME, replay(_read(args.input)))
            print("Private file integrity report written.")
    except (ValueError, OSError, RecursionError, AssertionError, OverflowError):
        print("Blob check failed. Check evidence and destination.", file=sys.stderr)
        return 1
    return 0
