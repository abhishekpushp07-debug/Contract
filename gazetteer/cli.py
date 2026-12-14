"""Apply a local gazetteer snapshot or run dated demonstration cases."""

import argparse
import json
import os
from pathlib import Path
import secrets
import stat
import sys

import safeio
from .release import MAX_BYTES, apply_reference_release

REPORT = "gazetteer-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P071.{i:02}": (i,) for i in range(1, 27)},
    **{f"C071.{i:02}": (i,) for i in range(1, 8)},
    "C071.08": (8, 9),
    **{f"C071.{i:02}": (i + 1,) for i in range(9, 26)},
}


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate field")
    return result


def _directory(path, create):
    """Walk using directory descriptors so links cannot redirect file access."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor or ".", flags)
    try:
        for part in path.parts[bool(path.anchor):]:
            if create:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def _read(path):
    base = _directory(path.parent, False)
    try:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=base)
    finally:
        os.close(base)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
            raise ValueError("Invalid file")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = handle.read(MAX_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_BYTES:
        raise ValueError("Oversized file")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique)


def _publish(folder, decision):
    """Atomically install a closed 0600 file without replacing prior evidence."""
    base = _directory(folder, True)
    temp = ".gazetteer-" + secrets.token_hex(16)
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=base)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(decision, handle, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                handle.write("\n")
                handle.flush()
                os.fsync(fd)
            os.link(temp, REPORT, src_dir_fd=base, dst_dir_fd=base, follow_symlinks=False)
        finally:
            os.unlink(temp, dir_fd=base)
    finally:
        os.close(base)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["gazetteer"])
    parser.add_argument("operation", choices=["apply-reference-release"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE", help="UTF-8 JSON snapshot")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P071.01–26, C071.01–25 or all")
    parser.add_argument("--out", type=Path, default=Path("evidence/gazetteer"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(number) for number in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for receipt in planned:
                print(receipt["case"], receipt["pocket"], receipt["result"])
        else:
            _publish(args.out, apply_reference_release(_read(args.input)))
            print("Private geography report written.")
    except (OSError, ValueError, RecursionError, AssertionError, OverflowError):
        print("Unable to process the local snapshot or write a new report.", file=sys.stderr)
        return 1
    return 0
