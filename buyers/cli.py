"""Run local legal buyer and issuing office lookups."""

import argparse
import json
from pathlib import Path
import re
import sys

import safeio
from policy.cli import write_report
from .registry import evaluate


REPORT = "buyer-hierarchy.json"


def case_numbers(case):
    if case == "all":
        return tuple(range(1, 27))
    if not re.fullmatch(r"[PC]003\.[0-9]{2}", case):
        raise ValueError("Use P003.01 to P003.26, C003.01 to C003.25 or all")
    n = int(case[-2:])
    canonical = case.startswith("C")
    if not 1 <= n <= (25 if canonical else 26):
        raise ValueError("Case number outside Phase 3")
    if canonical and n == 21:
        return (21, 22)
    return (n + int(canonical and n > 21),)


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
    mode.add_argument("--case", metavar="ID", help="P003.nn, C003.nn or all")
    mode.add_argument("--input", metavar="FILE", type=Path, help="Local JSON registry and observations")
    parser.add_argument("--out", type=Path, default=Path("evidence/buyers-lookup"),
                        help="Root directory for local evidence")
    args = parser.parse_args(argv)
    try:
        if args.input:
            path = args.out / REPORT
            if path.resolve() == args.input.resolve():
                raise ValueError("Use separate input and output paths")
            panel = json.loads(safeio.read_input(args.input).decode("utf-8"), object_pairs_hook=_unique_object)
            write_report(path, evaluate(panel))
            print(path)
        else:
            from .proofs import prove

            # A failing second check must not publish the first half of a paired pocket.
            reports = [prove(number) for number in case_numbers(args.case)]
            safeio.publish_reports(args.out, REPORT, reports, identical="accept")
            for report in reports:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
    except (ValueError, OSError, AssertionError) as exc:
        print(f"Buyer lookup failed · {safeio.describe(exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
