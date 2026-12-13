"""Read and compare caller-ordered editions. No publication or issuer authentication."""
from collections import defaultdict
from decimal import Context, Decimal, localcontext
from hashlib import sha256
import json

from budget.model import fields
from identity.model import MAX_INPUT, encode
from lots.model import bounded, code, plain
from policy.model import require
from .evidence import read_source
from .rows import parse


def _index(edition):
    groups = defaultdict(list)
    for file in edition["files"]:
        for package in file["packages"]:
            for row in package["rows"]:
                if row["kind"] != "item":
                    continue
                ref = row["schedule_code"]
                link = (("code", ref["edition"], ref["code"]) if ref["code"]
                        else ("serial_specification", row["serial"], row["specification"]))
                groups[file["lot_id"], package["package"], link].append(row)
    return groups


def _compare(before, after):
    old, new = _index(before), _index(after)
    changes = []
    for group in dict.fromkeys([*old, *new]):
        left, right = old[group], new[group]
        rows = left+right
        lot, package, link = group
        common = dict(lot_id=lot, package=package, basis=link[0], before=[r["id"] for r in left],
                      after=[r["id"] for r in right], old_serial=[r["serial"] for r in left],
                      new_serial=[r["serial"] for r in right])
        if len(left) > 1 or len(right) > 1 or any(
                set(row["issues"])-{"incomplete_pricing", "conversion_required"} for row in rows):
            changes.append(dict(common, kind="unresolved"))
        elif not left or not right:
            side = before if not left else after
            kind = "added" if not left else "removed"
            changes.append(dict(common, kind=kind if side["inventory_complete"] else "unresolved"))
        else:
            a, b = left[0], right[0]
            delta = None
            if a["unit"] and a["unit"] == b["unit"] and a["quantity"] and b["quantity"]:
                delta = format(Decimal(b["quantity"])-Decimal(a["quantity"]), "+f")
            different = [k for k in ("serial", "specification", "raw_unit", "quantity",
                                     "rate", "amount", "section", "kind")
                         if a[k] != b[k]]
            different.extend(k for k in ("alternate", "parent", "gst", "target")
                             if a["values"].get(k) != b["values"].get(k))
            if different:
                changes.append(dict(common, kind="changed", fields=different, quantity_delta=delta))
    return dict(before=before["revision"], after=after["revision"], changes=changes)


def _edition(data, limits):
    fields(data, "revision citation complete files")
    revision = code(data["revision"])
    plain(data["citation"], 256)
    require(type(data["complete"]) is bool, "Expected reviewed completeness")
    files = []
    for request in bounded(data["files"], "files", 8):
        table = parse(read_source(request), revision, data["complete"])
        size = len(encode(table).encode())
        require(size <= limits["remaining"], "BOQ expansion exceeds limit")
        limits["remaining"] -= size
        files.append(table)
    require(files and len({f["lot_id"] for f in files}) == len(files), "Require one file per lot")
    good = all(not f["warnings"] and not f.get("other_sheets")
               and not any(r["kind"] == "unresolved" or set(r["issues"]) & {
                   "unverified_serial", "unverified_code", "unqualified_code", "duplicate_item"}
                   for p in f["packages"] for r in p["rows"]) for f in files)
    return dict(data, files=files, inventory_complete=good and data["complete"])


def _read(panel):
    fields(panel, "editions effective_revision")
    limits = dict(remaining=8*MAX_INPUT)
    editions = [_edition(data, limits) for data in bounded(panel["editions"], "editions", 4)]
    require(editions and len({e["revision"] for e in editions}) == len(editions), "Invalid edition list")
    effective = code(panel["effective_revision"])
    require(any(e["revision"] == effective for e in editions), "Unknown edition")
    first = editions[0]["files"]
    scope = first[0]["scope"]
    documents = {f["lot_id"]: f["document_id"] for f in first}
    exports = []
    for edition in editions:
        require({f["lot_id"]: f["document_id"] for f in edition["files"]} == documents,
                "Different lot or document coverage")
        for f in edition["files"]:
            require(f["scope"] == scope, "Different source, invitation or tenant")
            exports.append(dict(revision=edition["revision"], effective=edition["revision"] == effective,
                                lot=f["lot"], lot_id=f["lot_id"], document_id=f["document_id"],
                                document_revision=f["document_revision"], sha256=f["sha256"],
                                selection=f.get("selection"), sheet=f["sheet"],
                                packages=[dict(package=p["package"], cover=p["cover"]["id"] if p["cover"]
                                               else None, rows=[r["id"] for r in p["rows"]])
                                          for p in f["packages"]]))
    chosen = [f["sha256"] for f in exports if f["effective"]]
    return dict(scope=scope, editions=editions, comparisons=[_compare(a, b) for a, b in
                zip(editions, editions[1:])], export=dict(effective_revision=effective,
                chosen_sha256=chosen, files=exports, precedence="caller_register"),
                access="private", publisher_authenticated=False, publication_allowed=False,
                download_allowed=False, network_started=False, input_sha256=sha256(encode(panel).encode()).hexdigest())


def read_items(schedule):
    """Parse reviewed schedules into a private, fully replayable BOQ candidate."""
    try:
        raw = encode(schedule).encode()
        require(len(raw) <= MAX_INPUT, "Oversized BOQ request")
        with localcontext(Context(prec=64)):
            return _read(json.loads(raw))
    except (TypeError, AttributeError, KeyError, IndexError, RecursionError, OverflowError, UnicodeError):
        raise ValueError("Invalid schedule evidence") from None


def validate(schedule, result):
    """Check exact types, values and locations against a new reading."""
    def compare(expected, actual, path):
        message = "BOQ mismatch at "+path
        require(type(expected) is type(actual), message)
        if isinstance(expected, dict):
            require(expected.keys() == actual.keys(), message)
            for name, child in expected.items():
                compare(child, actual[name], path+"."+name)
        elif isinstance(expected, list):
            require(len(expected) == len(actual), message)
            for i, item in enumerate(expected):
                compare(item, actual[i], f"{path}.{i}")
        else:
            require(expected == actual, message)
    compare(read_items(schedule), result, "decision")
    return True
