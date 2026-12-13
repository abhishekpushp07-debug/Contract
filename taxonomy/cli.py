"""Classify local detail evidence or replay synthetic procurement cases."""
import argparse
import json
import os
from pathlib import Path
import sys

from adapter.cli import _unique, _write_new
from policy.model import require
from .classify import LIMIT, classify_work


REPORT = "taxonomy-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P073.{n:02}": (n,) for n in range(1, 27)},
    **{f"C073.{n:02}": (n,) for n in range(1, 12)},
    "C073.12": (12, 13),
    **{f"C073.{n:02}": (n + 1,) for n in range(13, 26)},
}


def _invalid(value):
    raise ValueError("Unsupported number")


def _write(folder, report):
    require(not any(part.is_symlink() for part in (folder, *folder.parents)), "Linked output")
    _write_new(folder / REPORT, report)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["taxonomy"])
    parser.add_argument("operation", choices=["classify-work"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private UTF-8 JSON, up to 1 MiB")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P073.01–26, C073.01–25, all")
    parser.add_argument("--out", type=Path, default=Path("evidence/taxonomy"))
    args = parser.parse_args(argv)
    mask = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            for n in CASES[args.case]:
                report = prove(n)
                _write(args.out / report["case"], report)
                print(report["pocket"], report["case"], report["result"])
        else:
            require(not args.input.is_symlink() and args.input.is_file(), "Expected regular input")
            with args.input.open("rb") as stream:
                data = stream.read(LIMIT + 1)
            require(len(data) <= LIMIT, "Oversize input")
            evidence = json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                                  parse_constant=_invalid, parse_float=_invalid)
            _write(args.out, classify_work(evidence))
            print("Private taxonomy decision written.")
    except (AssertionError, ValueError, OSError, OverflowError, RecursionError):
        print("Taxonomy check failed. Check local evidence and use a fresh destination.",
              file=sys.stderr)
        return 1
    finally:
        os.umask(mask)
    return 0
