"""Read a reviewed BOQ schedule or replay synthetic examples."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .reader import read_items

REPORT = "boq-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P056.{n:02}": (n,) for n in range(1, 27)}}
for n in range(1, 26):
    CASES[f"C056.{n:02}"] = (6, 7) if n == 6 else (n + int(n > 6),)


class _Parser(ArgumentParser):
    def error(self, message):
        super().error("Check BOQ operation and arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["boq"])
    parser.add_argument("operation", choices=["read-items"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P056.01–26, C056.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Reviewed schedule in JSON")
    parser.add_argument("--out", type=Path, default=Path("evidence/boq-read-items"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for proof in planned:
                print(proof["case"], proof["pocket"], proof["result"])
        else:
            _write(args.out / REPORT, read_items(_read(args.input)))
            print("Private BOQ decision saved.")
    except (ValueError, TypeError, OSError, RecursionError, OverflowError, AssertionError):
        print("BOQ reading failed. Check evidence, scope and output path.", file=sys.stderr)
        return 1
    return 0
