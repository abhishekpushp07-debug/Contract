"""Inspect approved saved sector registers or check the synthetic examples."""
import argparse
import json
import os
from pathlib import Path
from stat import S_ISREG
import sys
from tempfile import NamedTemporaryFile

from policy.model import require

from .inspection import inspect


CASES = {
    "all": tuple(range(1, 27)),
    **{f"P025.{n:02}": (n,) for n in range(1, 27)},
    "C025.01": (1,), "C025.02": (2, 3),
    **{f"C025.{n:02}": (n + 1,) for n in range(3, 26)},
}
REPORT = "sector-source-map.json"
LIMIT = 2 * 1024 * 1024


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON key")
    return obj


def _reject_constant(value):
    raise ValueError("Invalid JSON constant")


def _read(path):
    # Nonblocking open avoids waiting on a FIFO in place of an input file.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as handle:
        require(S_ISREG(os.fstat(handle.fileno()).st_mode), "Expected regular input")
        data = handle.read(LIMIT + 1)
    require(len(data) <= LIMIT, "Input exceeds 2 MiB")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject_constant)


def _store(path, report):
    parent = path.parent
    require(not any(p.is_symlink() for p in (parent, *parent.parents)), "Expected local directory")
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=parent) as output:
        json.dump(report, output, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
        os.link(output.name, path)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", allow_abbrev=False, description=__doc__)
    parser.add_argument("domain", choices=("sector",))
    parser.add_argument("command", choices=("inspect",))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private UTF-8 JSON panel")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P025.01–26, C025.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/sector-inspect"))
    args = parser.parse_args(argv)
    previous = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            for n in CASES[args.case]:
                proof = prove(n)
                _store(args.out / proof["case"] / REPORT, proof)
                print(proof["pocket"], proof["case"], proof["result"])
        else:
            result = inspect(_read(args.input))
            _store(args.out / REPORT, result)
            print("Private sector report written.", result["status"])
    except (ValueError, OSError, OverflowError, RecursionError, AssertionError):
        print("Sector inspection failed. Check the input and use a fresh output.", file=sys.stderr)
        return 1
    finally:
        os.umask(previous)
    return 0
