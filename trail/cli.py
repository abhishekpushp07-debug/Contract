"""Reconstruct a reviewed historical view from one offline JSON request."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from .service import replay


REPORT = "trail-decision.json"
CASES = {"all": tuple(range(1, 27))}
for num in CASES["all"]:
    CASES[f"P089.{num:02}"] = (num,)
    pocket = f"C089.{num - (num > 5):02}"
    CASES[pocket] = CASES.get(pocket, ()) + (num,)


def _save(folder, result):
    fd = _directory(folder, True)
    temp = ".trail-" + secrets.token_hex(16)
    try:
        handle = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as output:
                json.dump(result, output, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False)
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
            os.link(temp, REPORT, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        finally:
            os.unlink(temp, dir_fd=fd)
    finally:
        os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["trail"])
    parser.add_argument("operation", choices=["reconstruct"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P089.01–26, C089.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/trail"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                print(report["case"], report["pocket"], report["result"])
        else:
            _save(args.out, replay(_read(args.input)))
            print("Private reconstruction report written.")
    except (AssertionError, OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError,
            IndexError, AttributeError):
        print("Check the offline records and select a fresh private destination.", file=sys.stderr)
        return 1
    return 0
