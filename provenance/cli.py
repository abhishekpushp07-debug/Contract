"""Explain an offline field history or replay synthetic evidence."""
import argparse
import json
from pathlib import Path
import sys

from policy.cli import write_report
from policy.model import require
from . import explain


REPORT = "field-provenance.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P019.{n:02}": (n,) for n in range(1, 27)},
    **{f"C019.{n:02}": (n,) for n in range(1, 17)},
    "C019.17": (17, 18),
    **{f"C019.{n:02}": (n+1,) for n in range(18, 26)},
}


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate field")
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["evidence"])
    parser.add_argument("operation", choices=["explain"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P019.01–26, C019.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Offline field observations as JSON")
    parser.add_argument("--out", type=Path, default=Path("evidence/evidence-explain"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            for number in CASES[args.case]:
                report = prove(number)
                path = args.out / report["case"] / REPORT
                write_report(path, report)
                print(report["pocket"], report["case"], report["result"], path)
        else:
            path = args.out / REPORT
            require(not path.exists() and not path.is_symlink(), "Use a new output")
            require(args.input.is_file() and args.input.stat().st_size <= 48*1024*1024,
                    "Oversized input or invalid path")
            panel = json.loads(args.input.read_text("utf-8"), object_pairs_hook=_unique)
            write_report(path, explain(panel))
            print("Private field history written.")
    except (ValueError, OSError, RecursionError, OverflowError, AssertionError):
        print("Field history failed. Check input and output paths.", file=sys.stderr)
        return 1
    return 0
