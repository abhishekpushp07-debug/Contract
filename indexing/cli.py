"""Run one offline index batch or exercise synthetic verification cases."""
from argparse import ArgumentParser
import os
from pathlib import Path
import sqlite3
import sys

import safeio
from gazetteer.cli import _read
from identity.cli import _write
from policy.model import require
from .projection import index_projection

REPORT = "indexing-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P074.{n:02}": (n,) for n in range(1, 27)},
    **{f"C074.{n:02}": (n,) for n in range(1, 15)},
    "C074.15": (15, 16),
    **{f"C074.{n:02}": (n+1,) for n in range(16, 26)},
}


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["indexing"])
    parser.add_argument("operation", choices=["index-projection"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P074.01–26, C074.01–25, all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private UTF-8 JSON")
    parser.add_argument("--database", type=Path, help="Private local SQLite store for --input")
    parser.add_argument("--out", type=Path, default=Path("evidence/indexing"))
    args = parser.parse_args(argv)
    mask = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            require(args.database is None, "Cases use isolated stores")
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                print(report["pocket"], report["case"], report["result"])
        else:
            path = args.out / REPORT
            require(not path.exists() and not path.is_symlink(), "New output required")
            result = index_projection(_read(args.input), database=args.database)
            _write(path, result)
            print("Private index decision written.")
    except (ValueError, AssertionError, OSError, OverflowError, RecursionError, sqlite3.Error):
        print("Indexing failed. Check the input, private store and new output.", file=sys.stderr)
        return 1
    finally:
        os.umask(mask)
    return 0
