"""Build a private contractor index and verify the proposed bundle."""
import argparse
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .report import build

REPORT = "tender-pack-index.json"
CASES = {"all": tuple(range(1, 27))}
for _n in CASES["all"]:
    CASES[f"P049.{_n:02}"] = (_n,)
    _alias = f"C049.{_n - int(_n > 14):02}"
    CASES[_alias] = CASES.get(_alias, ()) + (_n,)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        super().error("Check the command, selection and file arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["packs"])
    parser.add_argument("operation", choices=["build"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P049.01–26, C049.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/packs-build"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for record in planned:
                print(record["pocket"], record["case"], record["result"])
        else:
            _write(args.out / REPORT, build(_read(args.input)))
            print("Private contractor index written.")
    except (ValueError, AssertionError, OSError, TypeError, OverflowError, RecursionError):
        print("Pack build failed. Check evidence, request and destination.", file=sys.stderr)
        return 1
    return 0
