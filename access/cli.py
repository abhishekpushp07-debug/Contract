"""Evaluate a bounded offline policy panel in a new private file."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from .routes import replay

REPORT = "access-decision.json"
CASES = {"all": tuple(range(1, 27)),
         **{f"P087.{i:02}": (i,) for i in range(1, 27)},
         **{f"C087.{i:02}": (i,) for i in range(1, 16)},
         "C087.16": (16, 17),
         **{f"C087.{i:02}": (i + 1,) for i in range(17, 26)}}


def _write(folder, report):
    base = _directory(folder, True)
    temp = ".access-" + secrets.token_hex(16)
    try:
        fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=base)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(report, handle, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(fd)
            os.link(temp, REPORT, src_dir_fd=base, dst_dir_fd=base, follow_symlinks=False)
        finally:
            os.unlink(temp, dir_fd=base)
    finally:
        os.close(base)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["access"])
    parser.add_argument("operation", choices=["authorize"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, help="One private JSON request panel")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P087.01–26, C087.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/access"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for receipt in planned:
                print(receipt["case"], receipt["pocket"], receipt["result"])
        else:
            _write(args.out, replay(_read(args.input)))
            print("Private access decisions written.")
    except (ValueError, OSError, AssertionError, RecursionError, OverflowError, TypeError, KeyError):
        print("Check the offline panel and choose a new private destination.", file=sys.stderr)
        return 1
    return 0
