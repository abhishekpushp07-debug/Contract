"""Write a new private decision from one offline recovery checkpoint."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from .model import replay

REPORT = "recovery-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P086.{n:02}": (n,) for n in range(1, 27)}}
for n in range(1, 27):
    alias = f"C086.{n - (n > 4):02}"
    CASES[alias] = CASES.get(alias, ()) + (n,)


def _write(folder, report):
    handle = _directory(folder, True)
    temp = ".recovery-" + secrets.token_hex(16)
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=handle)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as output:
                json.dump(report, output, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                output.write("\n")
                output.flush()
                os.fsync(fd)
            os.link(temp, REPORT, src_dir_fd=handle, dst_dir_fd=handle, follow_symlinks=False)
        finally:
            os.unlink(temp, dir_fd=handle)
    finally:
        os.close(handle)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["recovery"])
    parser.add_argument("operation", choices=["restore"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, help="A private rehearsal checkpoint")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P086.01–26, C086.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/recovery"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for report in planned:
                print(report["case"], report["pocket"], report["result"])
        else:
            result = replay(_read(args.input))
            _write(args.out, result)
            print("Private rehearsal recorded.", "Verified." if result["drill_signed_off"] else "Held.")
    except (OSError, ValueError, AssertionError, OverflowError, RecursionError):
        print("Check the offline evidence and choose a new private destination.", file=sys.stderr)
        return 1
    return 0
