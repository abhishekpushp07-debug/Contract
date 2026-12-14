"""R33 Group 5 (BOQ interpretation): lots and items, quantity binding, blank rates, subtotals and estimates."""
from decimal import ROUND_HALF_UP, Decimal
import re

from values import normalize
from v3.r33.core import Rejected, digest, fold
from v3.r33.sheets import SUBTOTAL, _sheet, populated

ROLES = {"item": "item", "sl no": "item", "s.no": "item", "description": "description", "qty": "quantity",
         "quantity": "quantity", "unit": "unit", "rate": "rate", "quoted rate": "rate", "bidder rate": "rate",
         "rate type": "rate_type", "amount": "amount", "estimated rate": "estimate_rate",
         "estimated amount": "estimate_amount", "lot": "lot", "tax basis": "tax_basis"}
LOT = re.compile(r"lot\s+([a-z0-9-]+)\b.*", re.I)


def _role(text):
    base = re.sub(r"\([^)]*\)", "", str(text)).strip()
    return ROLES.get(fold(base))


def _number(value):
    if value is None:
        return None
    text = str(value).strip()
    if not re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", text):
        raise Rejected("not_a_number", value=text)
    return format(Decimal(text), "f")


def read_boq(book, name):
    """R33.21-23 Walk a schedule: reset at lot headings, bind fields by heading, keep blanks as null."""
    sheet = _sheet(book, name)
    cells = populated(sheet)
    rows = {}
    for ref, cell in cells.items():
        col, n = re.fullmatch(r"([A-Z]+)([0-9]+)", ref).groups()
        rows.setdefault(int(n), {})[col] = cell["value"]
    lot, roles, items, subtotals, headings = None, None, [], [], 0
    for n in sorted(rows):
        values = rows[n]
        texts = [str(v) for v in values.values() if v is not None]
        if len(texts) == 1 and LOT.fullmatch(texts[0]):
            lot = LOT.fullmatch(texts[0]).group(1)   # a lot heading resets item parsing; headings carry on
            continue
        found = {col: _role(v) for col, v in values.items() if isinstance(v, str) and _role(v)}
        if len(found) >= 3:
            roles, headings = found, headings + 1
            continue
        if roles is None:
            continue
        by_role = {role: values.get(col) for col, role in roles.items()}
        where = {role: {"workbook": book["sha256"], "sheet": name, "cell": f"{col}{n}"} for col, role in roles.items()}
        entry = {"lot": lot, "schedule": name, "row": n, "cells": where}
        if fold(by_role.get("description") or "") in SUBTOTAL:
            subtotals.append(dict(entry, supplied=_number(by_role.get("amount"))))
            continue
        if by_role.get("item") is None:
            continue
        rate = _number(by_role.get("rate"))
        items.append(dict(entry, item=str(by_role["item"]), description=by_role.get("description"),
                          quantity=_number(by_role.get("quantity")), unit=by_role.get("unit"), rate=rate,
                          rate_state="blank" if rate is None else "stated",
                          fixed=fold(by_role.get("rate_type") or "") == "fixed",
                          supplied=_number(by_role.get("amount")),
                          estimate_rate=_number(by_role.get("estimate_rate")),
                          estimate_amount=_number(by_role.get("estimate_amount"))))
    return {"items": items, "subtotals": subtotals, "headings": headings, "roles": sorted(set((roles or {}).values()))}


def keyed_items(parsed):
    """R33.21 Key each work item by lot, schedule and printed item number; duplicates are refused."""
    keyed = {}
    for item in parsed["items"]:
        key = (item["lot"], item["schedule"], item["item"])
        if key in keyed:
            raise Rejected("duplicate_item", key=list(key))
        keyed[key] = {"description": item["description"], "quantity": item["quantity"], "rate": item["rate"]}
    return keyed


def quantities(parsed):
    """R33.22 Quantity and unit bound by heading; the adjacent rate stays its own decimal field."""
    return [{"item": i["item"], "quantity": i["quantity"], "unit": i["unit"], "rate": i["rate"],
             "quantity_cell": i["cells"]["quantity"]["cell"], "rate_cell": i["cells"]["rate"]["cell"]}
            for i in parsed["items"]]


def rate_states(parsed):
    """R33.23 Absent bidder input is null; a fixed rate keeps its flag even at zero."""
    return [{"item": i["item"], "rate": i["rate"], "state": i["rate_state"], "fixed": i["fixed"]}
            for i in parsed["items"]]


def check_subtotals(parsed, policy, ledger=None):
    """R33.24 Recompute each subtotal in decimals at the stated rounding stage; beyond tolerance needs review."""
    places = Decimal(1).scaleb(-policy["places"])
    tolerance = Decimal(policy["tolerance"])
    out = []
    for sub in parsed["subtotals"]:
        lines = [i for i in parsed["items"] if i["lot"] == sub["lot"] and i["row"] < sub["row"]
                 and not any(s["lot"] == sub["lot"] and i["row"] < s["row"] < sub["row"] for s in parsed["subtotals"])]
        entry = {"lot": sub["lot"], "row": sub["row"], "supplied": sub["supplied"], "citation": policy["citation"]}
        if any(i["rate"] is None or i["quantity"] is None for i in lines):
            out.append(dict(entry, computed=None, residual=None, status="not_computable", reason="blank_bidder_rate"))
            continue
        products = [Decimal(i["quantity"]) * Decimal(i["rate"]) for i in lines]
        if policy["stage"] == "line":
            computed = sum((p.quantize(places, ROUND_HALF_UP) for p in products), Decimal(0))
        else:
            computed = sum(products, Decimal(0)).quantize(places, ROUND_HALF_UP)
        if sub["supplied"] is None:
            out.append(dict(entry, computed=format(computed, "f"), residual=None, status="not_supplied", reason=None))
            continue
        residual = Decimal(sub["supplied"]) - computed
        ok = abs(residual) <= tolerance
        item = dict(entry, computed=format(computed, "f"), residual=format(residual, "f"),
                    status="within_tolerance" if ok else "review",
                    reason=None if ok else "subtotal_residual_exceeds_tolerance", cell=sub["cells"]["amount"])
        out.append(item)
        if ledger is not None and not ok:
            ledger.record("subtotal_review", f"{sub['cells']['amount']['workbook']}:{sub['cells']['amount']['cell']}", item)
    return out


def notice_estimates(page, sha):
    """R33.25 Estimates printed in a notice page, each with its page and line box."""
    lines = {}
    for s in page["spans"]:
        lines.setdefault(s["box"][1], []).append(s)
    out = []
    for _, spans in sorted(lines.items(), reverse=True):
        spans.sort(key=lambda s: s["box"][0])
        text = "".join(s["text"] for s in spans)
        m = re.fullmatch(r"Lot (\S+) estimated cost (.+)", text)
        if not m:
            continue
        parsed = normalize(m.group(2), "estimate", "en-IN")
        box = [spans[0]["box"][0], spans[0]["box"][1], spans[-1]["box"][2], spans[-1]["box"][3]]
        out.append({"lot": m.group(1), "amount": parsed["amount"], "currency": parsed["currency"],
                    "tax_basis": parsed["tax_basis"], "citation": {"hash": sha, "page": page["page"], "box": box}})
    return out


def boq_estimates(book, name):
    """R33.25 Estimates from a BOQ summary sheet's estimate column only, cited by cell."""
    cells = populated(_sheet(book, name))
    rows = {}
    for ref, cell in cells.items():
        col, n = re.fullmatch(r"([A-Z]+)([0-9]+)", ref).groups()
        rows.setdefault(int(n), {})[col] = cell["value"]
    roles, out = None, []
    for n in sorted(rows):
        heads = {col: _role(v) for col, v in rows[n].items() if isinstance(v, str) and _role(v)}
        if len(heads) >= 3:
            roles = {role: col for col, role in heads.items()}
            continue
        if not roles or "estimate_amount" not in roles or rows[n].get(roles.get("lot")) is None:
            continue
        tax = fold(rows[n].get(roles.get("tax_basis")) or "")
        col = roles["estimate_amount"]
        out.append({"lot": str(rows[n][roles["lot"]]), "amount": _number(rows[n].get(col)), "currency": "INR",
                    "tax_basis": "net" if "excl" in tax else "gross" if "incl" in tax else None,
                    "citation": {"workbook": book["sha256"], "sheet": name, "cell": f"{col}{n}"}})
    return out


def schedule_estimate(parsed):
    """R33-5 A government estimate comes only from estimate columns, never from the bidder's rate column."""
    if "estimate_rate" not in parsed["roles"] and "estimate_amount" not in parsed["roles"]:
        return {"estimate": None, "reason": "no_estimate_column"}
    total = Decimal(0)
    for i in parsed["items"]:
        if i["estimate_amount"] is not None:
            total += Decimal(i["estimate_amount"])
        elif i["estimate_rate"] is not None and i["quantity"] is not None:
            total += Decimal(i["estimate_rate"]) * Decimal(i["quantity"])
        else:
            return {"estimate": None, "reason": "estimate_incomplete"}
    return {"estimate": format(total, "f"), "reason": None}


def join_estimates(notice, boq, ledger=None):
    """R33.25 Join by lot, currency and tax basis; keep both citations and queue any unresolved difference."""
    lots = sorted({e["lot"] for e in notice} | {e["lot"] for e in boq})
    out = []
    for lot in lots:
        n = next((e for e in notice if e["lot"] == lot), None)
        b = next((e for e in boq if e["lot"] == lot), None)
        entry = {"lot": lot, "notice": n, "boq": b}
        if n is None or b is None or b["amount"] is None:
            status = "notice_only" if b is None or b["amount"] is None else "boq_only"
        elif (n["currency"], n["tax_basis"]) != (b["currency"], b["tax_basis"]):
            status = "not_comparable"
        elif Decimal(n["amount"]) == Decimal(b["amount"]):
            status = "consistent"
        else:
            status = "conflict"
        item = dict(entry, status=status, queued=status in ("conflict", "not_comparable"))
        out.append(item)
        if ledger is not None and item["queued"]:
            ledger.record("estimate_reconcile", f"{lot}:{digest([n, b])}", item)
    return out
