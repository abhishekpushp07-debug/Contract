"""Evaluate a dated, supplied rights panel offline. No outside actions are performed."""

import argparse
import json
from pathlib import Path
import re
import sys

import safeio
from policy.cli import write_report
from . import evaluate


REPORT = "permission-decision.json"


def case_numbers(case):
    if case == "all":
        return tuple(range(1, 27))
    if not re.fullmatch(r"[PC]005\.[0-9]{2}", case):
        raise ValueError("Use P005.01 to P005.26, C005.01 to C005.25 or all")
    n = int(case[-2:])
    canonical = case.startswith("C")
    if not 1 <= n <= (25 if canonical else 26):
        raise ValueError("Case number outside Phase 5")
    if canonical and n == 19:
        return (19, 20)
    return (n + int(canonical and n > 19),)


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate property in rights input")
    return row


def _invalid_number(_):
    raise ValueError("Expected a finite JSON number")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__)
    parser.add_argument("domain", choices=["rights"])
    parser.add_argument("operation", choices=["evaluate"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", metavar="ID", help="P005.nn, C005.nn or all")
    mode.add_argument("--input", metavar="FILE", type=Path, help="Dated policy snapshots, resources and requests")
    parser.add_argument("--out", type=Path, default=Path("evidence/rights-evaluate"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            reports = [prove(n) for n in case_numbers(args.case)]
            safeio.publish_reports(args.out, REPORT, reports, identical="accept")
            for report in reports:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
        else:
            path = args.out / REPORT
            if path.resolve() == args.input.resolve() or (path.exists() and path.samefile(args.input)):
                raise ValueError("Use separate input and output paths")
            panel = json.loads(safeio.read_input(args.input).decode("utf-8"), object_pairs_hook=_unique,
                               parse_constant=_invalid_number)
            decision = evaluate(panel)
            write_report(path, decision)
            print(path)
    except (ValueError, OSError, OverflowError, AssertionError) as exc:
        print(f"Rights evaluation failed. No new approval. {safeio.describe(exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
