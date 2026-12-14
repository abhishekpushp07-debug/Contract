"""Compare supplied manual references with collector snapshots offline."""

import argparse
import json
from pathlib import Path
import sys

import safeio
from policy.cli import write_report
from . import baseline


REPORT = "independent-sample.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P007.{n:02}": (n,) for n in range(1, 27)},
    "C007.01": (1,), "C007.02": (2,), "C007.03": (3, 4),
    **{f"C007.{n:02}": (n + 1,) for n in range(4, 26)},
}


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate property in audit input")
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__)
    parser.add_argument("domain", choices=["audit"])
    parser.add_argument("operation", choices=["baseline"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P007.nn, C007.nn or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Local JSON panel of source windows")
    parser.add_argument("--out", type=Path, default=Path("evidence/audit-baseline"),
                        help="Directory for private reports")
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            reports = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, reports, identical="accept")
            for report in reports:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
        else:
            path = args.out / REPORT
            if path.resolve() == args.input.resolve() or (path.exists() and path.samefile(args.input)):
                raise ValueError("Use separate input and output paths")
            panel = json.loads(safeio.read_input(args.input).decode("utf-8"), object_pairs_hook=_unique)
            write_report(path, baseline(panel))
            print(path)
    except (ValueError, OSError, AssertionError, RecursionError, OverflowError) as exc:
        # Private identifiers can occur in both validation errors and local paths.
        why = safeio.describe(exc) if args.case else "Check the supplied panel and paths."
        print(f"Audit failed. {why}", file=sys.stderr)
        return 1
    return 0
