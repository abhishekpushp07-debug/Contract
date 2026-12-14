"""Render a local invitation or check the archived tender detail examples."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from policy.model import fields
from .model import render_detail


REPORT = "notices-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P077.{n:02}": (n,) for n in range(1, 27)},
    **{f"C077.{n:02}": (n,) for n in range(1, 7)},
    "C077.07": (7, 8),
    **{f"C077.{n:02}": (n + 1,) for n in range(8, 26)},
}


def _write(folder, result):
    parent = _directory(folder, True)
    temporary = ".notices-" + secrets.token_hex(16)
    try:
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(result, out, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.link(temporary, REPORT, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
        finally:
            os.unlink(temporary, dir_fd=parent)
    finally:
        os.close(parent)


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["notices"])
    parser.add_argument("operation", choices=["render-detail"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON detail request")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P077.01–26, C077.01–25, all")
    parser.add_argument("--out", type=Path, default=Path("evidence/notices"))
    args = parser.parse_args(argv)
    mask = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for result in planned:
                print(result["pocket"], result["case"], result["result"])
        else:
            request = _read(args.input)
            fields(request, "canonical_id", "archive lot review")
            _write(args.out, render_detail(**request))
            print("Wrote a private tender detail.")
    except (OSError, ValueError, OverflowError, RecursionError, AssertionError, TypeError):
        print("Check the archived detail request and use a new private output folder.", file=sys.stderr)
        return 1
    finally:
        os.umask(mask)
    return 0
