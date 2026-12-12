"""Replay local network decisions. This command cannot contact a server."""
import argparse
import json
from pathlib import Path
import sys

from policy.cli import write_report
from policy.model import require
from .simulation import decide


REPORT = "egress-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P014.{n:02}": (n,) for n in range(1, 27)},
    **{f"C014.{n:02}": (n,) for n in range(1, 24)},
    "C014.24": (24, 25),
    "C014.25": (26,),
}


def _unique(pairs):
    row = dict(pairs)
    require(len(row) == len(pairs), "Duplicate field")
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["network"])
    parser.add_argument("operation", choices=["decide"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P014.nn, C014.nn or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Synthetic exchange in JSON")
    parser.add_argument("--out", type=Path, default=Path("evidence/network-decide"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            for n in CASES[args.case]:
                report = prove(n)
                path = args.out / report["case"] / REPORT
                write_report(path, report)
                print(report["pocket"], report["case"], report["result"], path)
        else:
            path = args.out / REPORT
            require(args.input.stat().st_size <= 4*1024*1024, "Oversized simulation")
            require(not path.exists() and not path.is_symlink(), "Use a new output")
            trial = json.loads(args.input.read_text("utf-8"), object_pairs_hook=_unique)
            write_report(path, decide(trial))
            print("Private network simulation written.")
    except (ValueError, OSError, RecursionError, OverflowError, AssertionError):
        print("Network simulation failed. Check input and output paths.", file=sys.stderr)
        return 1
    return 0
