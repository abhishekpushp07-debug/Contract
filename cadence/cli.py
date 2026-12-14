"""Check a private, offline cadence scenario. Never issue a request."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

import safeio
from . import simulate
from .trace import TRACE, encode, outputs, publish


CASES = {
    "all": tuple(range(1, 27)),
    **{f"P012.{n:02}": (n,) for n in range(1, 27)},
    **{f"C012.{n:02}": (n,) for n in range(1, 15)},
    "C012.15": (15, 16),
    **{f"C012.{n:02}": (n + 1,) for n in range(16, 26)},
}


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate field")
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["schedule"])
    parser.add_argument("operation", choices=["simulate"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P012.nn, C012.nn or all")
    mode.add_argument("--input", type=Path, help="Private JSON scenario")
    parser.add_argument("--out", type=Path, default=Path("evidence/schedule-simulate"),
                        help="Use a separate output directory for each scenario")
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            plan = safeio.Plan(args.out, identical="accept", unit="directory")
            for report in planned:
                for name, data in outputs(report).items():
                    plan.add(Path(report["case"]) / name, data)
            plan.publish()
            for report in planned:
                target = args.out / report["case"]
                print(report["pocket"], report["case"], report["result"], target / TRACE)
        else:
            panel = json.loads(safeio.read_input(args.input).decode("utf-8"), object_pairs_hook=_unique)
            result = simulate(panel)
            publish(args.out, dict(kind="simulation", fixture=panel, decision=result,
                                   input_sha256=sha256(encode(panel)).hexdigest()))
            print("Private cadence simulation written.")
    except (ValueError, OSError, AssertionError, RecursionError, OverflowError):
        print("Cadence check failed. Check the scenario and output directory.", file=sys.stderr)
        return 1
    return 0
