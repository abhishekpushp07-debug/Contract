"""Rehearse a portal switch against two offline snapshots."""
import argparse
import json
from pathlib import Path
import sys

import safeio
from policy.model import require
from . import reconcile
from .report import CSV, digest, outputs, publish


CASES = {
    "all": tuple(range(1, 27)),
    **{f"P020.{n:02}": (n,) for n in range(1, 27)},
    **{f"C020.{n:02}": (n,) for n in range(1, 4)},
    "C020.04": (4, 5),
    **{f"C020.{n:02}": (n + 1,) for n in range(5, 26)},
}
LIMIT = 8 * 1024**2


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate field")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["migration"])
    parser.add_argument("operation", choices=["reconcile"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P020.01–26, C020.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON comparison")
    parser.add_argument("--out", type=Path, default=Path("evidence/migration-reconcile"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(number) for number in CASES[args.case]]
            plan = safeio.Plan(args.out, identical="accept", unit="directory")
            for report in planned:
                for name, data in outputs(report).items():
                    plan.add(Path(report["case"]) / name, data)
            plan.publish()
            for report in planned:
                directory = args.out / report["case"]
                print(report["pocket"], report["case"], report["result"], directory / CSV)
        else:
            path = args.input
            data = safeio.read_input(path, LIMIT)
            panel = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
            report = dict(kind="rehearsal", input_sha256=digest(panel), decision=reconcile(panel))
            publish(args.out, report)
            print("Private migration comparison written.")
    except (ValueError, OSError, AssertionError, RecursionError, OverflowError):
        print("Migration comparison failed. Check the input and output directory.", file=sys.stderr)
        return 1
    return 0
