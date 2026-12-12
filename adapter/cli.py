"""Replay one local capture or verify synthetic adapter examples."""
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from policy.cli import write_report
from policy.model import require
from .contract import replay


CASES = {
    "all": tuple(range(1, 27)),
    **{f"P021.{n:02}": (n,) for n in range(1, 27)},
    **{f"C021.{n:02}": (n,) for n in range(1, 19)},
    "C021.19": (19, 20),
    **{f"C021.{n:02}": (n + 1,) for n in range(20, 26)},
}
REPORT = "adapter-contract.json"
PANEL_LIMIT = 2 * 1024 * 1024


def _unique(items):
    obj = dict(items)
    require(len(obj) == len(items), "Duplicate JSON field")
    return obj


def _write_new(path, result):
    """Publish one complete private decision only if its name is still free."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent) as temp:
        json.dump(result, temp, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        temp.write("\n")
        temp.flush()
        os.fsync(temp.fileno())
        os.link(temp.name, path)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["adapter"])
    parser.add_argument("command", choices=["replay"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P021.01–26, C021.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="One offline JSON capture panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/adapter-replay"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            for n in CASES[args.case]:
                report = prove(n)
                path = args.out / report["case"] / REPORT
                write_report(path, report)
                print(report["pocket"], report["case"], report["result"], path)
        else:
            path = args.out / REPORT
            require(not path.exists() and not path.is_symlink(), "Use a new output")
            require(args.input.is_file() and not args.input.is_symlink(), "Expected a regular file")
            with args.input.open("rb") as handle:
                data = handle.read(PANEL_LIMIT + 1)
            require(len(data) <= PANEL_LIMIT, "Input too large")
            panel = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
            result = replay(panel)
            _write_new(path, result)
            print("Private adapter report written.", result["status"])
    except (AssertionError, ValueError, OSError, RecursionError, OverflowError):
        print("Adapter replay failed. Check input and output paths.", file=sys.stderr)
        return 1
    return 0
