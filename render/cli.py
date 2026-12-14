"""Inspect synthetic public browser recordings offline."""
import argparse
import json
from pathlib import Path
import sys

import safeio
from policy.cli import write_report
from policy.model import require
from . import MAX_PANEL_BYTES, inspect


REPORT = "browser-observation.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P017.{n:02}": (n,) for n in range(1, 27)},
    **{f"C017.{n:02}": (n + int(n > 10),) for n in range(1, 26)},
    "C017.10": (10, 11),
}


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate field")
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["render"])
    parser.add_argument("operation", choices=["inspect"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P017.01–26, C017.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Offline public recordings as JSON")
    parser.add_argument("--browser", action="store_true", help="Use local Playwright and Chromium for --input")
    parser.add_argument("--out", type=Path, default=Path("evidence/render-inspect"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            require(not args.browser, "Use --browser with --input")
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned, identical="accept")
            for report in planned:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
        else:
            path = args.out / REPORT
            require(not path.exists() and not path.is_symlink(), "Use a new output")
            data = safeio.read_input(args.input, MAX_PANEL_BYTES)
            trial = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
            write_report(path, inspect(trial, browser=args.browser))
            print("Private browser observations written.")
    except (ValueError, TypeError, OSError, RecursionError, OverflowError, AssertionError):
        print("Render inspection failed. Check input, output and selected runtime.", file=sys.stderr)
        return 1
    return 0
