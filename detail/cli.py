"""Read a saved detail panel or check the offline examples."""
import argparse
import json
import os
from pathlib import Path
import sys

from adapter.cli import PANEL_LIMIT, _unique, _write_new
from policy.model import require
from .report import inspect


_FILE = "tender-detail.json"
_CASES = {
    "all": tuple(range(1, 27)),
    **{f"P029.{n:02}": (n,) for n in range(1, 27)},
    **{f"C029.{n:02}": (n,) for n in range(1, 8)},
    "C029.08": (8, 9),
    **{f"C029.{n:02}": (n + 1,) for n in range(9, 26)},
}


def _nonfinite(value):
    raise ValueError("Nonfinite JSON number")


def main(argv=None):
    os.umask(0o077)
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["detail"])
    parser.add_argument("command", choices=["inspect"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=_CASES, metavar="ID", help="P029.01–26, C029.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE")
    parser.add_argument("--out", type=Path, default=Path("evidence/detail-inspect"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            for n in _CASES[args.case]:
                report = prove(n)
                path = args.out / report["case"] / _FILE
                _write_new(path, report)
                print(report["pocket"], report["case"], report["result"], path)
        else:
            require(args.input.is_file() and not args.input.is_symlink(), "Expected regular input")
            with args.input.open("rb") as stream:
                data = stream.read(PANEL_LIMIT + 1)
            require(len(data) <= PANEL_LIMIT, "Input too large")
            panel = json.loads(data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_nonfinite)
            report = inspect(panel)
            _write_new(args.out / _FILE, report)
            print("Private detail report written.", report["status"])
    except (ValueError, AssertionError, OSError, RecursionError, OverflowError):
        print("Detail inspection failed. Check the input and use a new destination.", file=sys.stderr)
        return 1
    return 0
