"""Diagnose unavailable documents in a private, offline register."""

import argparse
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .report import diagnose

REPORT = "unavailable-documents.json"
CASES = {"all": tuple(range(1, 27))}
for _n in CASES["all"]:
    CASES[f"P048.{_n:02}"] = (_n,)
    _alias = f"C048.{_n - int(_n > 16):02}"
    CASES[_alias] = CASES.get(_alias, ()) + (_n,)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        super().error("Check the operation, selection and file arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["availability"])
    parser.add_argument("operation", choices=["diagnose"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P048.01–26, C048.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/availability-diagnose"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for record in planned:
                print(record["pocket"], record["case"], record["result"])
        else:
            _write(args.out / REPORT, diagnose(_read(args.input)))
            print("Private availability report written.")
    except (ValueError, AssertionError, OSError, TypeError, OverflowError, RecursionError):
        print("Availability diagnosis failed. Check input and destination.", file=sys.stderr)
        return 1
    return 0
