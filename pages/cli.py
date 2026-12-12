"""Reconcile saved listing transcripts or replay synthetic pagination cases."""
import argparse
import json
import os
from pathlib import Path
import stat
import sys

from adapter.cli import _unique, _write_new
from policy.model import require
from .evidence import MAX_INPUT
from .reconcile import reconcile


CASES = {
    "all": tuple(range(1, 27)),
    **{f"P028.{n:02}": (n,) for n in range(1, 27)},
    **{f"C028.{n:02}": (n,) for n in range(1, 5)},
    "C028.05": (5, 6),
    **{f"C028.{n:02}": (n + 1,) for n in range(6, 26)},
}
REPORT = "listing-partition.json"


def _load(path):
    require(path.is_file() and not path.is_symlink(), "Expected regular file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "Expected regular file")
        data = stream.read(MAX_INPUT + 1)
    require(len(data) <= MAX_INPUT, "Oversized input")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                      parse_constant=lambda _: require(False, "Invalid number"))


def _save(path, decision):
    require(not any(p.is_symlink() for p in path.parents), "Symlinked directory")
    _write_new(path, decision)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["pages"])
    parser.add_argument("operation", choices=["reconcile"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", metavar="ID", choices=CASES, help="P028.01–26, C028.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private UTF-8 JSON journal")
    parser.add_argument("--out", type=Path, default=Path("evidence/pages-reconcile"))
    opts = parser.parse_args(argv)
    previous = os.umask(0o077)
    try:
        if opts.case:
            from .proofs import prove
            for n in CASES[opts.case]:
                proof = prove(n)
                _save(opts.out / proof["case"] / REPORT, proof)
                print(proof["pocket"], proof["case"], proof["result"])
        else:
            decision = reconcile(_load(opts.input))
            _save(opts.out / REPORT, decision)
            print("Wrote private reconciliation.", "Complete." if decision["complete"] else "Gaps remain.")
    except (AssertionError, OSError, OverflowError, ValueError, RecursionError, TypeError):
        print("Reconciliation failed. Check input and use a fresh destination.", file=sys.stderr)
        return 1
    finally:
        os.umask(previous)
    return 0
