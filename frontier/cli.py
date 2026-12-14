"""Reserve local work or run a synthetic frontier check. No publisher requests."""
import argparse
import base64
import json
from pathlib import Path
import sqlite3
import sys

import safeio
from policy.model import require
from . import Frontier, LeaseLost
from .model import shape
from .store import MAX_MATERIAL_BYTES


REPORT = "frontier-receipt.json"
# A stage request carries up to the material limit as base64, plus a small JSON envelope.
REQUEST_LIMIT = (MAX_MATERIAL_BYTES + 2) // 3 * 4 + 64 * 1024
CASES = {
    **{f"P011.{n:02}": (n,) for n in range(1, 27)},
    **{f"C011.{n:02}": (n,) for n in range(1, 11)},
    "C011.11": (11, 12),
    **{f"C011.{n:02}": (n + 1,) for n in range(12, 26)},
    "all": tuple(range(1, 27)),
}
_OPERATIONS = {
    "enqueue": ("job", ""),
    "snapshot": ("", ""),
    "starvation_alerts": ("bound_seconds", ""),
    "claim": ("worker pool", "limit seconds"),
    "renew": ("key worker token", "seconds"),
    "finish": ("key worker token evidence", ""),
    "fail": ("key worker token reason", ""),
    "terminate": ("key worker token reason", ""),
    "history": ("key", ""),
    "replay": ("key attempt approval", ""),
    "replays": ("key", ""),
    "pause": ("source_key", ""),
    "pauses": ("", ""),
    "resume": ("source_key", ""),
    "depth": ("", "source_key"),
    "drain": ("", "source_key"),
    "stage": ("key worker token content_b64", ""),
    "staged": ("key", ""),
    "publish": ("key worker token digest", ""),
    "revisions": ("", ""),
}


def _unique(pairs):
    row = dict(pairs)
    require(len(row) == len(pairs), "Duplicate field")
    return row


def operate(request, database):
    require(isinstance(request, dict) and isinstance(request.get("op"), str)
            and request["op"] in _OPERATIONS, "Invalid operation")
    op = request["op"]
    required, optional = _OPERATIONS[op]
    shape(request, "op " + required, optional)
    args = {k: v for k, v in request.items() if k != "op"}
    if "source_key" in args:
        require(isinstance(args["source_key"], str), "Missing source key")
    if op == "stage":
        encoded = args.pop("content_b64")
        require(isinstance(encoded, str) and len(encoded) <= (MAX_MATERIAL_BYTES + 2) // 3 * 4,
                "Invalid material")
        args["content"] = base64.b64decode(encoded, validate=True)
    operation = getattr(Frontier(database), op)
    return dict(op=op, result=operation(**args))


def _local(source, database, path):
    request = json.loads(safeio.read_input(source, REQUEST_LIMIT).decode("utf-8"), object_pairs_hook=_unique)
    require(source.resolve() != database.resolve() and path.resolve() != database.resolve()
            and (not database.exists() or not source.samefile(database)), "Paths must be distinct")
    # Reserve a fresh destination *before* taking a lease. Never overwrite
    # a prior worker's private receipt or use the same path for two grants.
    reservation = safeio.Reservation(path)
    try:
        reservation.commit(safeio.json_bytes(operate(request, database)))
    except BaseException:
        reservation.release()
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["frontier"])
    parser.add_argument("operation", choices=["claim"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, help="Run one original example or work pocket")
    mode.add_argument("--input", type=Path, metavar="FILE", help="One local queue operation in JSON")
    parser.add_argument("--db", type=Path, help="Private SQLite path, required with --input")
    parser.add_argument("--out", type=Path, default=Path("evidence/frontier-claim"),
                        help="Output folder, use a new one for each local operation")
    args = parser.parse_args(argv)
    if bool(args.input) != bool(args.db):
        parser.error("Use --input and --db together, separately from --case")
    try:
        if args.case:
            from .proofs import prove
            reports = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, reports, identical="accept")
            for report in reports:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
        else:
            _local(args.input, args.db, args.out / REPORT)
            print("Private frontier receipt written.")
    except LeaseLost:
        print("Frontier operation rejected. No matching live reservation.", file=sys.stderr)
        return 1
    except (ValueError, OSError, sqlite3.Error, AssertionError, RecursionError, OverflowError):
        print("Frontier operation failed. Check the request, database and output paths.", file=sys.stderr)
        return 1
    return 0
