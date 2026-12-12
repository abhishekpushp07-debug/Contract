"""Run local legal buyer and issuing office lookups."""

import argparse
import json
from pathlib import Path
import sys

from policy.cli import write_report
from .registry import evaluate


REPORT = "buyer-hierarchy.json"


def case_numbers(case):
    if case == "all":
        return (1, 2)
    if case in ("P003.01", "C003.01", "P003.02", "C003.02"):
        return (int(case[-2:]),)
    raise ValueError("Use P003.01, P003.02, C003.01, C003.02 or all")


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate property in JSON input")
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl")
    parser.add_argument("domain", choices=["buyers"])
    parser.add_argument("operation", choices=["lookup"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", metavar="ID", help="C003.01, C003.02, their P IDs or all (partial)")
    mode.add_argument("--input", metavar="FILE", type=Path, help="Local JSON registry and observations")
    parser.add_argument("--out", type=Path, default=Path("evidence/buyers-lookup"),
                        help="Root directory for local evidence")
    args = parser.parse_args(argv)
    try:
        if args.input:
            path = args.out / REPORT
            if path.resolve() == args.input.resolve():
                raise ValueError("Use separate input and output paths")
            panel = json.loads(args.input.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
            write_report(path, evaluate(panel))
            print(path)
        else:
            from .proofs import prove

            if args.case == "all":
                print("Partial Phase 3 run (C003.01 and C003.02 only)")
            for number in case_numbers(args.case):
                report = prove(number)
                path = args.out / report["case"] / REPORT
                write_report(path, report)
                print(report["pocket"], report["case"], report["result"], path)
    except (ValueError, OSError, AssertionError) as exc:
        print(f"Buyer lookup failed · {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
