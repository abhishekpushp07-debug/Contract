"""Inspect saved public district navigation or inspect district and municipal tables."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
from secrets import token_hex
from stat import S_ISREG
import sys

import safeio
from policy.model import require
from .inspection import inspect


CASES = {"all": tuple(range(1, 27))}
for number in CASES["all"]:
    CASES[f"P026.{number:02}"] = (number,)
    pocket = f"C026.{number - int(number > 6):02}"
    CASES[pocket] = CASES.get(pocket, ()) + (number,)
REPORT = "district-notice.json"
LIMIT = 2 * 1024 * 1024


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON key")
    return result


def _reject(value):
    raise ValueError("Invalid JSON constant")


@contextmanager
def _directory(path, create=False):
    # Walk by directory descriptor, so a symlink cannot redirect a later open.
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    directory = os.open(path.anchor or ".", flags)
    try:
        for part in path.parts[bool(path.anchor):]:
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=directory)
                except FileExistsError:
                    pass
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
        yield directory
    finally:
        os.close(directory)


def _read(path):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with _directory(path.parent) as directory:
        with os.fdopen(os.open(path.name, flags, dir_fd=directory), "rb") as handle:
            require(S_ISREG(os.fstat(handle.fileno()).st_mode), "Expected regular file")
            data = handle.read(LIMIT + 1)
    require(len(data) <= LIMIT, "Oversized input")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject)


def _store(path, result):
    with _directory(path, create=True) as directory:
        name = ".district-" + token_hex(16)
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(result, handle, sort_keys=True, allow_nan=False, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.link(name, REPORT, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        finally:
            os.unlink(name, dir_fd=directory)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", allow_abbrev=False, description=__doc__)
    parser.add_argument("domain", choices=("district",))
    parser.add_argument("command", choices=("inspect",))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private UTF-8 JSON panel")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P026.01–26, C026.01–25 or all")
    parser.add_argument("--out", type=Path, metavar="DIR", help="Fresh private output directory")
    args = parser.parse_args(argv)
    if args.input and not args.out:
        parser.error("--input requires --out")
    try:
        if args.case:
            from .proofs import prove
            root = args.out or Path("evidence/district-inspect")
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(root, REPORT, planned)
            for proof in planned:
                print(proof["pocket"], proof["case"], proof["result"])
        else:
            result = inspect(_read(args.input))
            _store(args.out, result)
            print("Private district report written.", result["status"])
    except (ValueError, OSError, OverflowError, RecursionError, AssertionError):
        print("District inspection failed. Check the input and use a fresh output.", file=sys.stderr)
        return 1
    return 0
