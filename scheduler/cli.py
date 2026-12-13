"""Run an offline queue journal or replay synthetic controls."""
import argparse
import json
import sys
from pathlib import Path

from adapter.cli import _unique, _write_new
from budget.model import digest
from policy.model import require

from .engine import claim_next
from .model import MAX_BYTES


REPORT = "scheduler-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P081.{n:02}": (n,) for n in range(1, 27)},
         **{f"C081.{n:02}": (n,) for n in range(1, 9)}, "C081.09": (9, 10),
         **{f"C081.{n:02}": (n + 1,) for n in range(10, 26)}}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["scheduler"])
    parser.add_argument("operation", choices=["claim-next"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID")
    mode.add_argument("--input", type=Path)
    parser.add_argument("--out", type=Path, default=Path("evidence/scheduler-claim-next"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            for n in CASES[args.case]:
                report = prove(n)
                _write_new(args.out / report["case"] / REPORT, report)
                print(report["pocket"], report["case"], report["result"])
        else:
            require(args.input.is_file() and not args.input.is_symlink(), "Expected regular input")
            with args.input.open("rb") as handle:
                payload = handle.read(MAX_BYTES + 1)
            require(len(payload) <= MAX_BYTES, "Input too large")
            panel = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique)
            result = claim_next(panel)
            _write_new(args.out / REPORT, dict(input_sha256=digest(panel), decision=result))
            print("Private scheduler decision written.")
    except (AssertionError, ValueError, OSError, TypeError, RecursionError, OverflowError):
        print("Scheduler failed. Check the input and use a fresh destination.", file=sys.stderr)
        return 1
    return 0
