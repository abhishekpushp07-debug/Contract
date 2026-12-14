"""Choose supported versions from a private offline timeline."""
import argparse
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .report import choose

CASES = {
    "all": tuple(range(1, 27)),
    **{f"P047.{n:02}": (n,) for n in range(1, 27)},
    "C047.01": (1,), "C047.02": (2,), "C047.03": (3, 4),
    **{f"C047.{n:02}": (n + 1,) for n in range(4, 26)},
}
NAME = "document-timeline.json"


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        super().error("Check the operation and file arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["versions"])
    parser.add_argument("operation", choices=["choose"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P047.01–26, C047.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/versions-choose"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, NAME, planned)
            for proof in planned:
                print(proof["case"], proof["pocket"], proof["result"])
        else:
            _write(args.out / NAME, choose(_read(args.input)))
            print("Private timeline written.")
    except (OSError, ValueError, OverflowError, RecursionError, AssertionError):
        print("Timeline failed. Check inputs and destination.", file=sys.stderr)
        return 1
    return 0
