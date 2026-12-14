"""Prepare a private, offline backlog of candidate sources for operator review."""

import argparse
from fcntl import LOCK_EX, flock
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import safeio
from . import rank
from .report import CSV, JSON, render


CASES = {
    "all": tuple(range(1, 27)),
    **{f"P008.{n:02}": (n,) for n in range(1, 27)},
    "C008.01": (1, 2),
    **{f"C008.{n:02}": (n + 1,) for n in range(2, 26)},
}


def _unique(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Repeated input field")
    return value


def _write(path, content):
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def _publish(directory, source, report, csv_bytes, payload):
    table, receipt = directory / CSV, directory / JSON
    pending = directory / ".source-priority.pending"
    for path in (table, receipt, pending):
        if path.is_symlink() or (path.exists() and (not path.is_file() or (source and path.samefile(source)))):
            raise ValueError("Invalid output location")

    # The pending receipt is a redo log. After interruption only the identical
    # pair may finish the update, even on the first publication.
    retry = pending.exists()
    if retry and pending.read_bytes() != payload:
        raise ValueError("Finish the interrupted update first")
    old = table.read_bytes() if table.exists() else None
    if receipt.exists():
        previous = json.loads(receipt.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        if not isinstance(previous, dict):
            raise ValueError("Invalid receipt")
        if source:
            history = previous.get("history")
            if not isinstance(history, list) or not history or history != report["history"][:len(history)]:
                raise ValueError("An update must retain the earlier history")
        elif previous.get("kind") != "synthetic" or previous.get("case") != report["case"]:
            raise ValueError("Reserved output location")
        if old is None or (sha256(old).hexdigest() != previous.get("csv_sha256")
                           and not (retry and old == csv_bytes)):
            raise ValueError("Unverified CSV")
    elif old is not None and not (retry and old == csv_bytes):
        raise ValueError("Missing receipt")
    if not retry:
        _write(pending, payload)
    try:
        _write(table, csv_bytes)
        if table.read_bytes() != csv_bytes:
            raise OSError("CSV write failed")
        pending.replace(receipt)
    except OSError:
        if not retry:
            if old is None:
                table.unlink(missing_ok=True)
            else:
                _write(table, old)
            pending.unlink()
        raise


def _case_files(report):
    """The CSV and receipt of one synthetic case, receipt last."""
    csv_bytes = render(report["decision"])
    if report["csv_sha256"] != sha256(csv_bytes).hexdigest():
        raise AssertionError("Changed CSV after replay")
    return ((CSV, csv_bytes), (JSON, safeio.json_bytes(report)))


def _export(directory, report, source=None):
    csv_bytes = render(report if source else report["decision"])
    checksum = sha256(csv_bytes).hexdigest()
    if source:
        report = dict(report, csv_sha256=checksum)
    elif report["csv_sha256"] != checksum:
        raise AssertionError("Changed CSV after replay")
    payload = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode()
    if any(part.is_symlink() for part in (directory, *directory.parents)):
        raise ValueError("Symlink in output")
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        flock(descriptor, LOCK_EX)
        _publish(directory, source, report, csv_bytes, payload + b"\n")
    finally:
        os.close(descriptor)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__)
    parser.add_argument("domain", choices=["rollout"])
    parser.add_argument("operation", choices=["rank"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P008.nn, C008.nn or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="JSON review history")
    parser.add_argument("--out", type=Path, default=Path("evidence/rollout-rank"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(number) for number in CASES[args.case]]
            plan = safeio.Plan(args.out, identical="accept", unit="directory")
            for report in planned:
                for name, data in _case_files(report):
                    plan.add(Path(report["case"]) / name, data)
            plan.publish()
            for report in planned:
                directory = args.out / report["case"]
                print(report["pocket"], report["case"], report["result"], directory / CSV)
        else:
            raw = safeio.read_input(args.input).decode("utf-8")
            panel = json.loads(raw, object_pairs_hook=_unique)
            _export(args.out, rank(panel), args.input)
            print("Wrote source-priority.csv and source-priority.json")
    except (ValueError, OSError, AssertionError, RecursionError, OverflowError) as exc:
        issue = safeio.describe(exc) if args.case else "Check the panel, history and output paths."
        print(f"Ranking failed. {issue}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
