"""Evaluate a private extraction candidate or reproduce the offline examples."""
import argparse
import json
from pathlib import Path
import sys

import safeio
from identity.cli import _unique, _write
from .report import evaluate, MAX_INPUT


CASES = {"all": tuple(range(1, 27)),
         **{f"P060.{i:02}": (i,) for i in range(1, 27)},
         **{f"C060.{i:02}": (i,) for i in range(1, 24)},
         "C060.24": (24, 25), "C060.25": (26,)}
REPORT = "extraction-decision.json"


def _read(path):
    raw = safeio.read_input(path, MAX_INPUT)
    return json.loads(raw.decode(), object_pairs_hook=_unique)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["extraction"])
    parser.add_argument("operation", choices=["evaluate"])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path, metavar="FILE")
    source.add_argument("--case", choices=CASES, metavar="ID", help="P060.01–26, C060.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/extraction-evaluate"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(i) for i in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                print(report["pocket"], report["case"], report["result"])
        else:
            decision = evaluate(_read(args.input))
            _write(args.out / REPORT, decision)
            print("Private extraction decision written.", decision["status"])
    except (ValueError, OSError, ArithmeticError, AssertionError, RecursionError):
        print("Extraction evaluation failed. Check batch and output.", file=sys.stderr)
        return 1
    return 0
