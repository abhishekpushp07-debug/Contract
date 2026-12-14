"""Resolve local tender observations or check the synthetic identity examples."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

import safeio
from policy.model import require
from .ledger import resolve
from .model import MAX_INPUT


CASES = {
    "all": tuple(range(1, 27)),
    **{f"P031.{n:02}": (n,) for n in range(1, 27)},
    **{f"C031.{n:02}": (n,) for n in range(1, 5)},
    "C031.05": (5, 6),
    **{f"C031.{n:02}": (n + 1,) for n in range(6, 26)},
}
REPORT = "canonical-identity.json"


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Repeated member")
    return obj


def _read(path):
    return json.loads(safeio.read_input(path, MAX_INPUT).decode(), object_pairs_hook=_unique)


def _write(path, value):
    safeio.publish_json(path, value)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["identity"])
    parser.add_argument("command", choices=["resolve"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P031.01–26, C031.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON deliveries")
    parser.add_argument("--out", type=Path, default=Path("evidence/identity-resolve"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for proof in planned:
                path = args.out / proof["case"] / REPORT
                print(proof["pocket"], proof["case"], proof["result"], path)
        else:
            result = resolve(_read(args.input))
            _write(args.out / REPORT, result)
            print("Private identity report written.")
    except (ValueError, OSError, RecursionError, OverflowError, sqlite3.Error, AssertionError):
        print("Identity resolution failed. Check the evidence, bindings and output path.", file=sys.stderr)
        return 1
    return 0
