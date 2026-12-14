"""R33 Group 4 (spreadsheet reading): used ranges, hidden rows, cached formula results, scale and cell locators."""
from decimal import Decimal
import re

from values import normalize  # reuse the existing amount grammar (lakh and crore included)
from workbook import inspect_sheets  # reuse the inert OOXML reader; it never evaluates formulas
from workbook.cells import address
from v3.r33.core import Rejected, digest, fold

SCALES = {"lakh": Decimal(100000), "crore": Decimal(10000000)}
SUBTOTAL = {"subtotal", "sub-total", "sub total", "total", "grand total"}


def read(blob):
    book = inspect_sheets(blob)
    if book["formulas_executed"] or book["macros_executed"] or book["network_started"]:
        raise Rejected("reader_not_inert")
    return book


def populated(sheet):
    return {ref: c for ref, c in sheet["cells"].items() if not c["blank"] and (c["value"] is not None or c["formula"])}


def _name(column):
    out = ""
    while column:
        column, rest = divmod(column-1, 26)
        out = chr(65+rest) + out
    return out


def used_ranges(book):
    """R33.16 Every sheet record with its own used rectangle computed from populated addresses."""
    out = []
    for sheet in book["sheets"]:
        cells = [address(ref) for ref in populated(sheet)]
        used = None
        if cells:
            cols, rows = zip(*cells)
            used = f"{_name(min(cols))}{min(rows)}:{_name(max(cols))}{max(rows)}"
        out.append({"name": sheet["name"], "sheet_id": sheet["sheet_id"], "state": sheet["state"],
                    "used": used, "cells": len(cells), "declared": sheet["dimension"],
                    "declared_matches": sheet["dimension"] in (None, used)})
    return out


def _sheet(book, name):
    found = [s for s in book["sheets"] if s["name"] == name]
    if len(found) != 1:
        raise Rejected("sheet_not_found", sheet=name)
    return found[0]


def row_kinds(book, name, item="A", label="B", amount="E"):
    """R33.17 Keep each row's visibility; classify subtotals before summing priced items."""
    sheet = _sheet(book, name)
    hidden = {r["row"]: r["hidden"] for r in sheet["rows"]}
    cells = populated(sheet)
    items, subtotals = [], []
    for n in sorted(hidden):
        text = cells.get(f"{label}{n}", {}).get("value")
        value = cells.get(f"{amount}{n}", {}).get("value")
        if value is None or isinstance(value, str) and not re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", value):
            continue
        entry = {"row": n, "hidden": hidden[n], "label": text, "amount": format(Decimal(str(value)), "f"),
                 "cell": f"{amount}{n}"}
        if fold(text or "") in SUBTOTAL:
            subtotals.append(entry)
        elif cells.get(f"{item}{n}", {}).get("value") is not None:
            items.append(entry)
    total = sum((Decimal(i["amount"]) for i in items), Decimal(0))
    return {"items": items, "subtotals": subtotals, "items_total": format(total, "f"),
            "hidden_items": [i["row"] for i in items if i["hidden"]]}


def formula_results(book, verified, ledger=None):
    """R33.18 Accept a cached result only with a matching verification record; never compute a formula."""
    checks = {(v["sha256"], v["sheet"], v["cell"], v["formula"], v["cached"]) for v in verified}
    out = []
    for sheet in book["sheets"]:
        for ref, cell in sorted(sheet["cells"].items()):
            if not cell["formula"]:
                continue
            if cell["cache"] != "supplied":
                state, value, reason = "unresolved", None, "cache_absent"
            elif (book["sha256"], sheet["name"], ref, cell["formula"], cell["raw"]) in checks:
                state, value, reason = "resolved", cell["raw"], None
            else:
                state, value, reason = "unresolved", None, "cache_unverified"
            entry = {"sheet": sheet["name"], "cell": ref, "formula": cell["formula"], "state": state,
                     "value": value, "reason": reason}
            out.append(entry)
            if ledger is not None and state == "unresolved":
                ledger.record("formula_unresolved", f"{book['sha256']}:{sheet['name']}!{ref}", entry)
    return {"cells": out, "executed": book["formulas_executed"], "digest": digest(out)}


def scaled_amounts(book, name, column="B"):
    """R33.19 Keep coefficient, decimal places, currency and scale label before converting to rupees."""
    sheet = _sheet(book, name)
    out = []
    for ref, cell in sorted(populated(sheet).items(), key=lambda kv: address(kv[0])[::-1]):
        if not ref.startswith(column) or not isinstance(cell["value"], str) or "₹" not in cell["value"]:
            continue
        parsed = normalize(cell["value"], "amount", "en-IN")
        if parsed["state"] != "number":
            out.append({"cell": ref, "raw": cell["value"], "status": "review", "reason": "unreadable_amount"})
            continue
        coefficient = Decimal(parsed["original_decimal"])
        label = None if parsed["unit"] == "base" else parsed["unit"]
        rupees = coefficient * SCALES.get(label, Decimal(1))
        out.append({"cell": ref, "raw": cell["value"], "coefficient": parsed["original_decimal"],
                    "places": parsed["scale"], "currency": parsed["currency"], "scale": label,
                    "rupees": format(rupees, "f"), "agrees_with_values": Decimal(parsed["amount"]) == rupees,
                    "status": "read", "reason": None})
    labels = {o.get("scale") for o in out if o["status"] == "read"}
    if len(labels) > 1:   # some cells state a scale and others do not: never guess the missing one
        for o in out:
            if o["status"] == "read" and o["scale"] is None:
                o.update(status="review", reason="scale_absent_in_scaled_column")
    return out


def cell_locators(book):
    """R33.20 Workbook digest, sheet identity and cell address locate every extracted field."""
    out = []
    for sheet in book["sheets"]:
        for ref, cell in sorted(populated(sheet).items()):
            out.append({"workbook": book["sha256"], "sheet": sheet["name"], "sheet_id": sheet["sheet_id"],
                        "part": sheet["part"], "part_sha256": sheet["part_sha256"], "cell": ref,
                        "value": cell["value"]})
    keys = [(o["workbook"], o["sheet_id"], o["cell"]) for o in out]
    if len(set(keys)) != len(keys):
        raise Rejected("locator_collision")
    return out


def reopen(blob, locator):
    """R33.20 Re-read one cell through its locator; changed bytes or a missing sheet are refused."""
    book = read(blob)
    if book["sha256"] != locator["workbook"]:
        raise Rejected("workbook_changed")
    sheet = [s for s in book["sheets"] if (s["sheet_id"], s["name"]) == (locator["sheet_id"], locator["sheet"])]
    if len(sheet) != 1 or locator["cell"] not in sheet[0]["cells"]:
        raise Rejected("cell_not_found")
    return sheet[0]["cells"][locator["cell"]]["value"]
