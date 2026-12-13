"""Check one saved amendment panel or replay synthetic discovery examples."""
import argparse
import json
import os
from pathlib import Path
import sys

from adapter.cli import _unique, _write_new
from identity.model import MAX_INPUT
from policy.model import require
from .discovery import discover_amendments

REPORT = "amendments-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P061.{n:02}": (n,) for n in range(1, 27)},
    **{f"C061.{n:02}": (n,) for n in range(1, 10)},
    "C061.10": (10, 11),
    **{f"C061.{n:02}": (n + 1,) for n in range(11, 26)},
}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["amendments"])
    parser.add_argument("command", choices=["discover-amendments"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P061.01–26, C061.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="One private offline JSON panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/amendments"))
    args = parser.parse_args(argv)
    mask = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            for n in CASES[args.case]:
                result = prove(n)
                path = args.out / result["case"] / REPORT
                _write_new(path, result)
                print(result["pocket"], result["case"], result["result"], path)
        else:
            require(args.input.is_file() and not args.input.is_symlink(), "Expected a regular input")
            with args.input.open("rb") as source:
                data = source.read(MAX_INPUT + 1)
            require(len(data) <= MAX_INPUT, "File exceeds limit")
            payload = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
            report = discover_amendments(payload)
            _write_new(args.out / REPORT, report)
            print("Private discovery report written.")
    except (ValueError, OSError, AssertionError, OverflowError, RecursionError):
        print("Amendment discovery failed. Check the panel and destination.", file=sys.stderr)
        return 1
    finally:
        os.umask(mask)
    return 0
