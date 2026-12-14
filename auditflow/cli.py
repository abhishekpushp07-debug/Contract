"""Rebuild private, frozen lifecycle histories without dispatch."""
import argparse
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from policy.model import fields
from .engine import replay

REPORT = "auditflow-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P070.{i:02}": (i,) for i in range(1, 27)},
         **{f"C070.{p:02}": tuple(i for i in range(1, 27) if i - (i > 14) == p)
            for p in range(1, 26)}}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["auditflow"])
    parser.add_argument("operation", choices=["replay"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P070.01–26, C070.01–25 or all")
    mode.add_argument("--input", type=Path, help="Local JSON object with stream and optional checkpoint")
    parser.add_argument("--out", type=Path, default=Path("evidence/auditflow-replay"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(i) for i in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
        else:
            panel = _read(args.input)
            fields(panel, "stream", "checkpoint")
            _write(args.out / REPORT, replay(**panel))
            print("Private lifecycle replay written.")
    except (ValueError, OSError, RecursionError, OverflowError, sqlite3.Error, AssertionError):
        print("Replay failed. Check scope, evidence, checkpoint and output path.", file=sys.stderr)
        return 1
    return 0
