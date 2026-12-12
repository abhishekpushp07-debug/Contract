"""Resolve local tender observations or check the synthetic identity examples."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
from tempfile import NamedTemporaryFile

from policy.model import require
from .ledger import resolve
from .model import MAX_INPUT


CASES = {
    "all": tuple(range(1, 27)),
    **{f"P031.{n:02}": (n,) for n in range(1, 27)},
    **{f"C031.{n:02}": (n,) for n in range(1, 5)},
    "C031.05": (5, 6),
    **{f"C031.{n:02}": (n + 1,) for n in range(6, 26)},
}
REPORT = "canonical-identity.json"


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Repeated member")
    return obj


def _read(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "Expected a regular file")
        data = stream.read(MAX_INPUT + 1)
    require(len(data) <= MAX_INPUT, "Input too large")
    return json.loads(data.decode(), object_pairs_hook=_unique)


def _write(path, value):
    for directory in reversed(path.absolute().parents):
        require(not directory.is_symlink(), "Unsafe output directory")
        directory.mkdir(mode=0o700, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent) as file:
        json.dump(value, file, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())
        os.link(file.name, path)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["identity"])
    parser.add_argument("command", choices=["resolve"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P031.01–26, C031.01–25 or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON deliveries")
    parser.add_argument("--out", type=Path, default=Path("evidence/identity-resolve"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            for n in CASES[args.case]:
                proof = prove(n)
                path = args.out / proof["case"] / REPORT
                _write(path, proof)
                print(proof["pocket"], proof["case"], proof["result"], path)
        else:
            result = resolve(_read(args.input))
            _write(args.out / REPORT, result)
            print("Private identity report written.")
    except (ValueError, OSError, RecursionError, OverflowError, sqlite3.Error, AssertionError):
        print("Identity resolution failed. Check the evidence, bindings and output path.", file=sys.stderr)
        return 1
    return 0
