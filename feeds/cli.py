"""Import a local supplier panel or replay synthetic feed checks."""
import argparse
import json
import os
from pathlib import Path
import secrets
import stat
import sys

from policy.model import require

from .pipeline import PANEL_LIMIT, import_batches
from .reader import load_json

REPORT = "supplier-delivery.json"
CASES = {"all": tuple(range(1, 27))}
for index in CASES["all"]:
    CASES[f"P027.{index:02}"] = (index,)
    pocket = f"C027.{index - (index > 5):02}"
    CASES[pocket] = CASES.get(pocket, ()) + (index,)


def _load(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as src:
        require(stat.S_ISREG(os.fstat(fd).st_mode), "Expected regular input")
        data = src.read(PANEL_LIMIT + 1)
    require(len(data) <= PANEL_LIMIT, "Oversized panel")
    return load_json(data.decode("utf-8"))


def _directory(folder):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(folder.anchor or ".", flags)
    try:
        for name in folder.parts[bool(folder.anchor):]:
            try:
                os.mkdir(name, mode=0o700, dir_fd=fd)
            except FileExistsError:
                pass
            child = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except OSError:
        os.close(fd)
        raise


def _write(folder, result):
    directory = _directory(folder)
    name = ".delivery-" + secrets.token_hex(16)
    try:
        fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(result, out, sort_keys=True, allow_nan=False, ensure_ascii=False, indent=2)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.link(name, REPORT, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        finally:
            os.unlink(name, dir_fd=directory)
    finally:
        os.close(directory)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["feeds"])
    parser.add_argument("command", choices=["import"])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--case", choices=CASES, metavar="ID", help="P027.01–26, C027.01–25 or all")
    group.add_argument("--input", type=Path, metavar="FILE", help="One private JSON delivery panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/feeds-import"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            for number in CASES[args.case]:
                report = prove(number)
                _write(args.out / report["case"], report)
                print(report["pocket"], report["case"], report["result"])
        else:
            result = import_batches(_load(args.input))
            _write(args.out, result)
            print("Private delivery report written.", result["status"])
    except (AssertionError, ValueError, OSError, RecursionError, OverflowError):
        print("Feed import failed. Check the panel and private output location.", file=sys.stderr)
        return 1
    return 0
