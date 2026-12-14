"""Audit an offline issuer list against saved file checks."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from .report import replay


REPORT = "completeness-decision.json"
CASES = {"all": tuple(range(1, 27)), "C094.01": (1, 2),
         **{f"P094.{n:02}": (n,) for n in range(1, 27)},
         **{f"C094.{n:02}": (n+1,) for n in range(2, 26)}}


def _write(folder, decision):
    directory = _directory(folder, True)
    temp = ".audit-" + secrets.token_hex(16)
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(decision, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(fd)
            os.link(temp, REPORT, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        finally:
            os.unlink(temp, dir_fd=directory)
    finally:
        os.close(directory)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["completeness"])
    parser.add_argument("command", choices=["compare-manifest"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P094.01–26, C094.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private UTF-8 JSON evidence")
    parser.add_argument("--out", type=Path, default=Path("evidence/completeness"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for record in planned:
                print(record["pocket"], record["case"], record["result"])
        else:
            _write(args.out, replay(_read(args.input)))
            print("Private document audit written.")
    except (AssertionError, OSError, ValueError, RecursionError, OverflowError):
        print("Check packet evidence and new output location.", file=sys.stderr)
        return 1
    return 0
