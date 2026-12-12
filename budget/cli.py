"""Coordinate a local dispatch allowance or replay offline examples."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import NamedTemporaryFile

from policy.cli import write_report
from policy.model import require
from .model import encode, fields
from .store import Budget

CASES = {
    "all": tuple(range(1, 27)),
    **{f"P013.{n:02}": (n,) for n in range(1, 27)},
    **{f"C013.{n:02}": (n,) for n in range(1, 10)},
    "C013.10": (10, 11),
    **{f"C013.{n:02}": (n + 1,) for n in range(11, 26)},
}
_OPERATIONS = {
    "init": ("plan", ""),
    "admit": ("worker job", ""),
    "reserve": ("worker job", "seconds"),
    "start": ("worker token", ""),
    "recover": ("worker token", ""),
    "finish": ("worker token actual_bytes", "outcome retry_after"),
    "override": ("host per_minute seconds actor reason", ""),
    "rollback": ("host version actor reason", ""),
    "history": ("host", "after"),
    "ledger": ("", "after"),
    "summary": ("", ""),
}


def _unique(pairs):
    row = dict(pairs)
    require(len(row) == len(pairs), "Duplicate field")
    return row


def operate(request, path, *, stage_grant=None):
    require(isinstance(request, dict) and isinstance(request.get("op"), str)
            and request["op"] in _OPERATIONS, "Unknown operation")
    op = request["op"]
    required, optional = _OPERATIONS[op]
    fields(request, "op " + required, optional)
    if op == "init":
        require(isinstance(request["plan"], dict), "Expected a plan")
        return Budget(path, plan=request["plan"]).ledger()[0]
    args = {k: v for k, v in request.items() if k != "op"}
    return getattr(Budget(path, stage_grant=stage_grant), op)(**args)


def _save(folder, decision, data):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not folder.is_symlink(), "Invalid output folder")
    with NamedTemporaryFile(dir=folder, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            temp.replace(folder / "dispatch-ledger.jsonl")
        finally:
            temp.unlink(missing_ok=True)
    write_report(folder / "budget-decision.json", decision)


def _local(args):
    require(args.input.is_file() and args.input.resolve() != args.db.resolve()
            and (not args.db.exists() or not args.input.samefile(args.db)), "Use distinct files")
    with args.input.open("rb") as handle:
        data = handle.read(524289)
    require(len(data) <= 524288, "Input too large")
    request = json.loads(data.decode(), object_pairs_hook=_unique)
    # Claim a new folder before committing any operation. Never overwrite a
    # previous grant. The persistent event stream omits bearer tokens.
    args.out.mkdir(mode=0o700, parents=True)
    require(args.out.resolve() not in args.db.resolve().parents, "Separate database and receipt")
    staging = args.out / ".pending"

    def stage(receipt):
        # Keep both files private until SQLite has committed. On a crash either
        # the final decision or this staged credential is available for recovery.
        _receipt(staging, request["op"], receipt)
        _sync(staging)
        _sync(args.out)
        _sync(args.out.parent)

    result = operate(request, args.db, stage_grant=stage)
    if isinstance(result, dict) and "token" in result:
        _publish(staging, args.out)
    else:
        _receipt(args.out, request["op"], result)


def _sync(folder):
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _publish(staging, folder):
    for name in ("dispatch-ledger.jsonl", "budget-decision.json"):
        (staging / name).replace(folder / name)
    _sync(folder)
    staging.rmdir()


def _receipt(folder, op, result):
    public = {k: v for k, v in result.items() if k != "token"} if isinstance(result, dict) else result
    if op == "ledger":
        trace = public
    elif isinstance(public, dict) and "sequence" in public:
        trace = [public]
    else:
        trace = [dict(op=op, result=public)]
    data = "".join(encode(row) + "\n" for row in trace).encode()
    _save(folder, dict(op=op, result=result, ledger_sha256=sha256(data).hexdigest()), data)


def main(argv):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["budget"])
    parser.add_argument("operation", choices=["admit"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P013.nn, C013.nn or all")
    mode.add_argument("--input", type=Path, help="One local operation in JSON")
    parser.add_argument("--db", type=Path, help="Shared private SQLite path for --input")
    parser.add_argument("--out", type=Path, help="Fresh receipt directory or replay root")
    args = parser.parse_args(argv)
    if bool(args.input) != bool(args.db) or (args.input and not args.out):
        parser.error("Use --input, --db and --out together, separately from --case")
    try:
        if args.input:
            _local(args)
            print("Private budget receipt written.")
        else:
            from .proofs import prove, verify_trace
            for n in CASES[args.case]:
                report, data = prove(n)
                folder = (args.out or Path("evidence/budget-admit")) / report["case"]
                _save(folder, report, data)
                verify_trace(folder, report)
                print(report["pocket"], report["case"], report["result"], folder / "dispatch-ledger.jsonl")
    except (ValueError, OSError, sqlite3.Error, AssertionError, RecursionError, OverflowError):
        print("Budget operation failed. Check input, ownership, database and output paths.", file=sys.stderr)
        return 1
    return 0
