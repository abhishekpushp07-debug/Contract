"""Project a private local schedule or verify one of the examples."""
import argparse
import os
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .projector import apply_schedule_change

REPORT = "milestones-decision.json"
CASES = {"all": range(1, 27), **{f"P063.{i:02}": [i] for i in range(1, 27)}}
for i in range(1, 27):
    CASES.setdefault(f"C063.{i - int(i > 5):02}", []).append(i)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["milestones"])
    parser.add_argument("operation", choices=["apply-schedule-change"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", metavar="ID", choices=CASES, help="P063.01–26, C063.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="One local JSON schedule")
    parser.add_argument("--out", type=Path, default=Path("evidence/milestones"))
    options = parser.parse_args(argv)
    mask = os.umask(0o077)
    try:
        if options.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[options.case]]
            safeio.publish_reports(options.out, REPORT, planned)
            for record in planned:
                path = options.out / record["case"] / REPORT
                print(record["pocket"], record["case"], record["result"], path)
        else:
            result = apply_schedule_change(_read(options.input))
            _write(options.out / REPORT, result)
            print("Private schedule decision written.")
    except (ValueError, OSError, sqlite3.Error, RecursionError, OverflowError, AssertionError):
        print("Schedule projection failed. Check evidence and destination.", file=sys.stderr)
        return 1
    finally:
        os.umask(mask)
    return 0
