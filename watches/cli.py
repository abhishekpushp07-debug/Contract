"""Evaluate a bounded local watch panel or reproduce public examples."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from .model import replay

CASES = {
    "all": tuple(range(1, 27)),
    **{f"P078.{i:02}": (i,) for i in range(1, 27)},
    **{f"C078.{i:02}": (i,) for i in range(1, 6)},
    "C078.06": (6, 7),
    **{f"C078.{i:02}": (i + 1,) for i in range(7, 26)},
}
REPORT = "watches-decision.json"


def _write(folder, value):
    directory = _directory(folder, True)
    name = ".watches-" + secrets.token_hex(16)
    try:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(value, handle, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.link(name, REPORT, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        finally:
            os.unlink(name, dir_fd=directory)
    finally:
        os.close(directory)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["watches"])
    parser.add_argument("operation", choices=["evaluate"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P078.01–26, C078.01–25 or all")
    mode.add_argument("--input", type=Path, help="Local JSON panel of watches and public changes")
    parser.add_argument("--out", type=Path, default=Path("evidence/watches"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                print(report["case"], report["pocket"], report["result"])
        else:
            _write(args.out, replay(_read(args.input)))
            print("Wrote a private watch report.")
    except (ValueError, AssertionError, OSError, RecursionError, OverflowError):
        print("Check the watch input and choose a new private output.", file=sys.stderr)
        return 1
    return 0
