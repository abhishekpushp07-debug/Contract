"""Read reviewed workbook evidence or exercise the synthetic cases."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .reader import replay

REPORT = "workbook-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P055.{n:02}": (n,) for n in range(1, 27)}}
for n in range(1, 26):
    CASES[f"C055.{n:02}"] = (7, 8) if n == 7 else (n + int(n > 7),)


class _Arguments(ArgumentParser):
    def error(self, message):
        super().error("Check workbook command and arguments")


def main(argv=None):
    parser = _Arguments(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["workbook"])
    parser.add_argument("operation", choices=["inspect-sheets"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P055.01–26, C055.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Reviewed JSON workbook job or pair")
    parser.add_argument("--out", type=Path, default=Path("evidence/workbook-inspect"))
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
            print("Private workbook decision saved.")
    except (ValueError, TypeError, OSError, OverflowError, RecursionError, AssertionError):
        print("Workbook inspection failed. Check private evidence and output.", file=sys.stderr)
        return 1
    return 0
