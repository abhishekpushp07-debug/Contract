"""Check saved transfer evidence without making requests."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .report import verify

REPORT = "transfer-receipt.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P044.{n:02}": (n,) for n in range(1, 27)},
    **{f"C044.{n:02}": (n,) for n in range(1, 11)},
    "C044.11": (11, 12),
    **{f"C044.{n:02}": (n + 1,) for n in range(12, 26)},
}


class _Parser(ArgumentParser):
    def error(self, message):
        super().error("Check the operation and file arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["transfers"])
    parser.add_argument("operation", choices=["verify"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P044.01–26, C044.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/transfers-verify"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for record in planned:
                print(record["case"], record["pocket"], record["result"])
        else:
            _write(args.out / REPORT, verify(_read(args.input)))
            print("Private transfer receipt written.")
    except (ValueError, TypeError, OSError, AssertionError, OverflowError, RecursionError):
        print("Transfer verification failed. Check evidence and destination.", file=sys.stderr)
        return 1
    return 0
