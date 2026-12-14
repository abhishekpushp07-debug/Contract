"""Classify authorized offline files or exercise the synthetic routing cases."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .routing import replay

REPORT = "ingestion-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P051.{n:02}": (n,) for n in range(1, 27)}}
for n in range(1, 26):
    CASES[f"C051.{n:02}"] = (17, 18) if n == 17 else (n + int(n > 17),)


class _Arguments(ArgumentParser):
    def error(self, message):
        super().error("Check routing command and arguments")


def main(argv=None):
    parser = _Arguments(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["ingestion"])
    parser.add_argument("operation", choices=["classify"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P051.01–26, C051.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/ingestion-classify"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for proof in planned:
                print(proof["case"], proof["pocket"], proof["result"])
        else:
            _write(args.out / REPORT, replay(_read(args.input)))
            print("Private routing decision saved.")
    except (ValueError, TypeError, OSError, OverflowError, RecursionError, AssertionError):
        print("Routing failed. Check private input and output path.", file=sys.stderr)
        return 1
    return 0
