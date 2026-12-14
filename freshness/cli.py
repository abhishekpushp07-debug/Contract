"""Measure offline publication and receipt delays or replay synthetic examples."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from .model import replay

REPORT = "freshness-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P095.{n:02}": (n,) for n in range(1, 27)},
    **{f"C095.{n:02}": (n,) for n in range(1, 7)},
    "C095.07": (7, 8),
    **{f"C095.{n:02}": (n + 1,) for n in range(8, 26)},
}


def _write(folder, report):
    directory = _directory(folder, True)
    temporary = ".freshness-" + secrets.token_hex(16)
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(report, out, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.link(temporary, REPORT, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        finally:
            os.unlink(temporary, dir_fd=directory)
    finally:
        os.close(directory)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["freshness"])
    parser.add_argument("operation", choices=["measure"])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--input", type=Path, metavar="FILE", help="Offline JSON evidence")
    group.add_argument("--case", choices=CASES, metavar="ID", help="P095.01–26, C095.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/freshness"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for record in planned:
                print(record["case"], record["pocket"], record["result"])
        else:
            _write(args.out, replay(_read(args.input)))
            print("Private freshness report written.")
    except (ValueError, OSError, AssertionError, OverflowError, RecursionError):
        print("Check offline timing evidence and choose a new private output.", file=sys.stderr)
        return 1
    return 0
