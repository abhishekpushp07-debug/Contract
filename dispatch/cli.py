"""Record offline notification decisions in a private, new JSON file."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from .model import deliver

REPORT = "dispatch-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P079.{n:02}": (n,) for n in range(1, 27)},
    **{f"C079.{n:02}": (n,) for n in range(1, 11)},
    "C079.11": (11, 12),
    **{f"C079.{n:02}": (n + 1,) for n in range(12, 26)},
}


def _write(folder, receipt):
    directory = _directory(folder, True)
    temp = ".dispatch-" + secrets.token_hex(16)
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(receipt, out, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.link(temp, REPORT, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        finally:
            os.unlink(temp, dir_fd=directory)
    finally:
        os.close(directory)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["dispatch"])
    parser.add_argument("operation", choices=["deliver"])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--input", type=Path, help="One recorder intent in JSON")
    group.add_argument("--case", choices=CASES, metavar="ID", help="P079.01–26, C079.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/dispatch"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                print(report["case"], report["pocket"], report["result"])
        else:
            _write(args.out, deliver(_read(args.input)))
            print("Private recorder decision written.")
    except (ValueError, AssertionError, RecursionError, OverflowError, OSError):
        print("Check the offline intent and choose a new private destination.", file=sys.stderr)
        return 1
    return 0
