"""Publish an offline revision with pending watch intents or check synthetic histories."""
import argparse
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from policy.model import require
from .ledger import publish


REPORT = "revision-outbox.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P040.{n:02}": (n,) for n in range(1, 27)},
    **{f"C040.{n:02}": tuple(i for i in range(1, 27) if i - int(i > 5) == n)
       for n in range(1, 26)},
}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["revisions"])
    parser.add_argument("command", choices=["publish"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P040.01–26, C040.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON request")
    parser.add_argument("--database", type=Path, help="Retain a private SQLite ledger for --input")
    parser.add_argument("--out", type=Path, default=Path("evidence/revisions-publish"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            require(args.database is None, "Case databases are temporary")
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for result in planned:
                path = args.out / result["case"] / REPORT
                print(result["pocket"], result["case"], result["result"], path)
        else:
            path = args.out / REPORT
            require(not path.exists() and not path.is_symlink(), "Use a new output")
            require(args.database is None or path.resolve() != args.database.resolve(), "Path collision")
            _write(path, publish(_read(args.input), database=args.database))
            print("Private revision report written.")
    except (AssertionError, ValueError, TypeError, KeyError, IndexError, OSError, RecursionError,
            OverflowError, sqlite3.Error):
        print("Revision check failed. Verify input, ledger and output paths.", file=sys.stderr)
        return 1
    return 0
