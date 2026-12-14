"""Review local source health and incident assignments without sending alerts."""

import argparse
import json
from pathlib import Path
import sys

import safeio
from policy.cli import write_report
from . import triage


REPORT = "source-incident.json"
CASES = {
    "all": range(1, 27),
    **{f"P009.{n:02}": (n,) for n in range(1, 27)},
    **{f"C009.{n:02}": (n,) for n in range(1, 11)},
    "C009.11": (11, 12),
    **{f"C009.{n:02}": (n + 1,) for n in range(12, 26)},
}


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate incident property")
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__)
    parser.add_argument("domain", choices=["ops"])
    parser.add_argument("operation", choices=["triage"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P009.nn, C009.nn or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON snapshot of active sources")
    parser.add_argument("--out", type=Path, default=Path("evidence/ops-triage"),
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
            write_report(path, triage(panel))
            print(path)
    except (ValueError, OSError, AssertionError, RecursionError, OverflowError) as exc:
        why = safeio.describe(exc) if args.case else "Check the supplied snapshot and paths."
        print(f"Triage failed. {why}", file=sys.stderr)
        return 1
    return 0
