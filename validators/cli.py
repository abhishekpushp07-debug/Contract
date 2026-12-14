"""Inspect offline GET history without contacting any host."""
import argparse
import json
from pathlib import Path
import sys

import safeio
from policy.cli import write_report
from policy.model import require
from . import revalidate


REPORT = "representation-history.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P015.{n:02}": (n,) for n in range(1, 27)},
    "C015.01": (1, 2),
    **{f"C015.{n:02}": (n+1,) for n in range(2, 26)},
}


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate field")
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["http"])
    parser.add_argument("operation", choices=["revalidate"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P015.01–26, C015.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Offline exchanges as JSON")
    parser.add_argument("--out", type=Path, default=Path("evidence/http-revalidate"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned, identical="accept")
            for report in planned:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
        else:
            path = args.out / REPORT
            require(not path.exists() and not path.is_symlink(), "Use a new output")
            data = safeio.read_input(args.input, 48*1024*1024)
            trial = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
            write_report(path, revalidate(trial))
            print("Private representation history written.")
    except (ValueError, OSError, RecursionError, OverflowError, AssertionError):
        print("Revalidation failed. Check input and output paths.", file=sys.stderr)
        return 1
    return 0
