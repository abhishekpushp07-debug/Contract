"""Search a private local archive or run deterministic search examples."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys

import safeio
from gazetteer.cli import _directory, _read
from policy.model import fields
from .query import query


REPORT = "search-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P075.{n:02}": (n,) for n in range(1, 27)},
    **{f"C075.{n:02}": (n,) for n in range(1, 18)},
    "C075.18": (18, 19),
    **{f"C075.{n:02}": (n + 1,) for n in range(19, 26)},
}


def _save(folder, result):
    """Publish a complete 0600 report exclusively inside the opened directory."""
    parent = _directory(folder, True)
    scratch = ".search-" + secrets.token_hex(16)
    try:
        fd = os.open(scratch, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(result, out, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.link(scratch, REPORT, src_dir_fd=parent, dst_dir_fd=parent)
        finally:
            os.unlink(scratch, dir_fd=parent)
    finally:
        os.close(parent)


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["search"])
    parser.add_argument("operation", choices=["query"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON with filters and optional cursor")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P075.01–26, C075.01–25, all")
    parser.add_argument("--out", type=Path, default=Path("evidence/search"))
    args = parser.parse_args(argv)
    mask = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(number) for number in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                print(report["pocket"], report["case"], report["result"])
        else:
            request = _read(args.input)
            fields(request, "filters", "cursor")
            _save(args.out, query(request["filters"], request.get("cursor")))
            print("Private archive results written.")
    except (OSError, ValueError, OverflowError, RecursionError, AssertionError, sqlite3.Error):
        print("Check the search input and use a new private output path.", file=sys.stderr)
        return 1
    finally:
        os.umask(mask)
    return 0
