"""Write a private worksite decision or verify the synthetic examples."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys

import safeio
from gazetteer.cli import _directory, _read
from .assign import assign_locations

REPORT = "geocoder-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P072.{n:02}": (n,) for n in range(1, 27)},
    "C072.01": (1, 2),
    **{f"C072.{n:02}": (n + 1,) for n in range(2, 26)},
}


def _save(folder, data):
    directory = _directory(folder, True)
    try:
        name = ".worksites-" + secrets.token_hex(16)
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.link(name, REPORT, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        finally:
            os.unlink(name, dir_fd=directory)
    finally:
        os.close(directory)


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["geocoder"])
    parser.add_argument("operation", choices=["assign-locations"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P072.01–26, C072.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="One reviewed local invitation and atlas")
    parser.add_argument("--out", type=Path, default=Path("evidence/geocoder"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(number) for number in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for proof in planned:
                print(proof["pocket"], proof["case"], proof["result"])
        else:
            _save(args.out, assign_locations(_read(args.input)))
            print("Private worksite decision written.")
    except (ValueError, OSError, AssertionError, TypeError, RecursionError, OverflowError, sqlite3.Error):
        print("Check the invitation, reference edition and new output location.", file=sys.stderr)
        return 1
    return 0
