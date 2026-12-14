"""Score a private publisher sample against a saved product export."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from .score import replay

REPORT = "recall-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P093.{i:02}": (i,) for i in range(1, 27)},
    **{f"C093.{i:02}": (i,) for i in range(1, 8)},
    "C093.08": (8, 9),
    **{f"C093.{i:02}": (i+1,) for i in range(9, 26)},
}


def _write(folder, decision):
    directory = _directory(folder, True)
    name = ".recall-" + secrets.token_hex(16)
    try:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(decision, out, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.link(name, REPORT, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        finally:
            os.unlink(name, dir_fd=directory)
    finally:
        os.close(directory)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["recall"])
    parser.add_argument("command", choices=["score-matches"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P093.01–26, C093.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="UTF-8 JSON with truth and observed")
    parser.add_argument("--out", type=Path, default=Path("evidence/recall"))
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
            print("Private notice sample scored.")
    except (ValueError, OSError, AssertionError, OverflowError, RecursionError):
        print("Check the private sample, export and new output location.", file=sys.stderr)
        return 1
    return 0
