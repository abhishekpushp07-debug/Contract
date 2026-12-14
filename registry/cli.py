"""Create a private, offline coverage statement in a fresh location."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from .scope import publish_scope

REPORT = "registry-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P091.{i:02}": (i,) for i in range(1, 27)},
    **{f"C091.{i:02}": (i,) for i in range(1, 9)},
    "C091.09": (9, 10),
    **{f"C091.{i:02}": (i + 1,) for i in range(10, 26)},
}


def _write(folder, value):
    base = _directory(folder, True)
    temp = ".registry-" + secrets.token_hex(16)
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=base)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(value, out, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
                out.write("\n")
                out.flush()
                os.fsync(fd)
            os.link(temp, REPORT, src_dir_fd=base, dst_dir_fd=base, follow_symlinks=False)
        finally:
            os.unlink(temp, dir_fd=base)
    finally:
        os.close(base)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["registry"])
    parser.add_argument("operation", choices=["publish-scope"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P091.01–26, C091.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="One offline scope edition")
    parser.add_argument("--out", type=Path, default=Path("evidence/registry"))
    args = parser.parse_args(argv)
    mask = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                print(report["pocket"], report["case"], report["result"])
        else:
            _write(args.out, publish_scope(_read(args.input)))
            print("Private scope statement written.")
    except (ValueError, OSError, RecursionError, OverflowError, AssertionError):
        print("Check the edition, evidence and new output location.", file=sys.stderr)
        return 1
    finally:
        os.umask(mask)
    return 0
