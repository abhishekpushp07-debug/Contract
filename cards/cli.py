"""Render a local tender projection or check the archived card examples."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from .model import render_card


REPORT = "cards-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P076.{n:02}": (n,) for n in range(1, 27)},
    **{f"C076.{n:02}": (n,) for n in range(1, 7)},
    "C076.07": (7, 8),
    **{f"C076.{n:02}": (n + 1,) for n in range(8, 26)},
}


def _save(folder, result):
    parent = _directory(folder, True)
    name = ".cards-" + secrets.token_hex(16)
    try:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(result, out, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.link(name, REPORT, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
        finally:
            os.unlink(name, dir_fd=parent)
    finally:
        os.close(parent)


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["cards"])
    parser.add_argument("operation", choices=["render-card"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE", help="A private archived lot projection")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P076.01–26, C076.01–25, all")
    parser.add_argument("--out", type=Path, default=Path("evidence/cards"))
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
            _save(args.out, render_card(_read(args.input)))
            print("Wrote a private archived card.")
    except (ValueError, OSError, AssertionError, OverflowError, RecursionError):
        print("Check the card input and use a new private output folder.", file=sys.stderr)
        return 1
    finally:
        os.umask(mask)
    return 0
