"""Audit private attachment evidence against a frozen issuer checklist."""
import argparse
from pathlib import Path
import sys

import safeio
from budget.model import digest
from identity.cli import _read
from .export import pair_files, write_pair
from .report import audit

CASES = {"all": tuple(range(1, 27))}
for _n in CASES["all"]:
    CASES[f"P050.{_n:02}"] = (_n,)
    _alias = f"C050.{_n - int(_n > 11):02}"
    CASES[_alias] = CASES.get(_alias, ()) + (_n,)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        super().error("Check the command, selection and file arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["attachments"])
    parser.add_argument("operation", choices=["audit"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P050.01–26, C050.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/attachments-audit"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            plan = safeio.Plan(args.out)
            for record in planned:
                for name, data in pair_files(record):
                    plan.add(Path(record["case"]) / name, data)
            plan.publish()
            for record in planned:
                print(record["pocket"], record["case"], record["result"])
        else:
            panel = _read(args.input)
            write_pair(args.out, dict(input_sha256=digest(panel), decision=audit(panel)))
            print("Private attachment audit written.")
    except (ValueError, AssertionError, OSError, TypeError, OverflowError, RecursionError):
        print("Audit failed. Check sample evidence and destination.", file=sys.stderr)
        return 1
    return 0
