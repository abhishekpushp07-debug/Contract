"""Draw a private publisher-day sample from a frozen local directory."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys

import safeio
from gazetteer.cli import _directory, _read
from .review import replay

REPORT = "sampling-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P092.{i:02}": (i,) for i in range(1, 27)},
    **{f"C092.{i:02}": (i,) for i in range(1, 18)},
    "C092.18": (18, 19),
    **{f"C092.{i:02}": (i+1,) for i in range(19, 26)},
}


def _write(folder, manifest):
    directory = _directory(folder, True)
    temporary = ".sampling-" + secrets.token_hex(16)
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(manifest, out, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2)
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
    parser.add_argument("domain", choices=["sampling"])
    parser.add_argument("command", choices=["draw"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P092.01–26, C092.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON with frozen frame and seed")
    parser.add_argument("--out", type=Path, default=Path("evidence/sampling"))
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
            print("Private sampling manifest written.")
    except (ValueError, OSError, AssertionError, OverflowError, RecursionError):
        print("Check frozen inputs, evidence and new output location.", file=sys.stderr)
        return 1
    return 0
