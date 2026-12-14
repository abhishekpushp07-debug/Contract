"""Apply a private C040 migration plan or run isolated SQLite rehearsals."""
import argparse
import os
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from policy.model import require
from .runner import apply_revision


REPORT = "schemas-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P082.{n:02}": (n,) for n in range(1, 27)},
    **{f"C082.{n:02}": (n,) for n in range(1, 16)},
    "C082.16": (16, 17),
    **{f"C082.{n:02}": (n+1,) for n in range(17, 26)},
}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["schemas"])
    parser.add_argument("command", choices=["apply-revision"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P082.01–26, C082.01–25 or all")
    parser.add_argument("--database", type=Path, help="Existing private C040 file, for --input only")
    parser.add_argument("--out", type=Path, default=Path("evidence/schemas"))
    args = parser.parse_args(argv)
    old_mask = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            require(args.database is None, "Cases use isolated databases")
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for result in planned:
                print(result["case"], result["pocket"], result["result"])
        else:
            path = args.out / REPORT
            require(not path.exists() and not path.is_symlink()
                    and all(not p.is_symlink() for p in path.absolute().parents), "Use a new output")
            require(all(not p.is_symlink() for p in args.input.absolute().parents), "Unsafe input")
            decision = apply_revision(_read(args.input), database=args.database)
            _write(path, decision)
            print("Private report written.", "Cutover held." if decision.get("blocked") else "")
    except (OSError, ValueError, OverflowError, RecursionError, AssertionError, sqlite3.Error):
        print("Migration check failed. Verify scope, storage and input.", file=sys.stderr)
        return 1
    finally:
        os.umask(old_mask)
    return 0
