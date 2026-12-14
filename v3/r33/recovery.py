"""R33 Group 3 (table recovery): columns, merged headings, page joins, units and row locators."""
import re

from boq.rows import UNITS  # reuse the existing unit spellings
from v3.r33.core import Rejected, digest, fold

GUTTER = 2.0      # narrowest whitespace (points) that separates two columns when every row agrees
ROW_TOL = 2.0     # baseline tolerance (points) for one physical row
ALIGN_TOL = 2.0   # column start tolerance between pages
ROLES = {"item": "item", "sr.no": "item", "description": "description", "qty": "quantity",
         "quantity": "quantity", "unit": "unit", "rate": "rate", "amount": "amount"}
HEADER_UNIT = re.compile(r"\(([^()]+)\)\s*$")


def visible(page, box):
    return [s for s in page["spans"] if s["render_mode"] != 3 and s["role"] != "invisible"
            and s["box"][0] >= box[0] and s["box"][2] <= box[2] and s["box"][1] >= box[1] and s["box"][3] <= box[3]]


def physical_rows(spans):
    rows = []
    for s in sorted(spans, key=lambda s: (-s["box"][1], s["box"][0])):
        if rows and abs(rows[-1][0] - s["box"][1]) <= ROW_TOL:
            rows[-1][1].append(s)
        else:
            rows.append((s["box"][1], [s]))
    return [members for _, members in rows]


def columns(page, box):
    """R33.11 Column bounds from whitespace shared by every row, split again at vertical rulings."""
    spans = visible(page, box)
    if not spans:
        raise Rejected("empty_table")
    step = 0.5
    xs = [box[0] + i*step for i in range(int((box[2]-box[0])/step))]
    runs = []
    for x in xs:
        if any(s["box"][0] <= x+step/2 < s["box"][2] for s in spans):
            if runs and runs[-1][1] == x:
                runs[-1][1] = x+step
            elif runs and x - runs[-1][1] < GUTTER:
                runs[-1][1] = x+step  # a gap narrower than the minimum gutter stays inside the column
            else:
                runs.append([x, x+step])
    rules = sorted({ln["box"][0] for ln in page["lines"] if ln["box"][0] == ln["box"][2]
                    and box[0] < ln["box"][0] < box[2]})
    bounds = []
    for left, right in runs:
        cuts = [left, *[x for x in rules if left < x < right], right]
        bounds.extend([a, b] for a, b in zip(cuts, cuts[1:]))
    rows, issues = [], []
    for ordinal, members in enumerate(physical_rows(spans), 1):
        cells = [None]*len(bounds)
        for s in members:
            shares = [max(0, min(s["box"][2], b[1]) - max(s["box"][0], b[0])) for b in bounds]
            j = max(range(len(bounds)), key=shares.__getitem__)
            if sum(v > 1 for v in shares) > 1 or cells[j] is not None:
                issues.append({"row": ordinal, "text": s["text"], "issue": "column_collision"})
            cells[j] = {"text": s["text"], "box": s["box"]}
        rows.append({"row": ordinal, "cells": cells})
    return {"page": page["page"], "table": list(box), "bounds": bounds, "rows": rows, "issues": issues}


def header_spans(page, box, header_rows=2):
    """R33.12 Treat each ruled top-row heading as a rectangle; give its label only to leaves inside it."""
    horizontals = sorted({ln["box"][1] for ln in page["lines"] if ln["box"][1] == ln["box"][3]}, reverse=True)
    if len(horizontals) < header_rows + 1:
        raise Rejected("header_not_ruled")
    bands = [(horizontals[i+1], horizontals[i]) for i in range(header_rows)]

    def cells(band):
        mid = (band[0] + band[1]) / 2
        xs = sorted({ln["box"][0] for ln in page["lines"] if ln["box"][0] == ln["box"][2]
                     and ln["box"][1] <= mid <= ln["box"][3]})
        found = []
        for left, right in zip(xs, xs[1:]):
            texts = [s["text"] for s in visible(page, [left, band[0], right, band[1]])]
            found.append({"rect": [left, band[0], right, band[1]], "label": " ".join(texts) or None})
        return found

    top, leaves = cells(bands[0]), cells(bands[-1])
    out = []
    for leaf in leaves:
        owner = next(t for t in top if t["rect"][0] <= leaf["rect"][0] and leaf["rect"][2] <= t["rect"][2])
        if leaf["label"] is None:   # a vertically merged heading: the top label is the leaf itself
            out.append({"label": owner["label"], "parent": None, "span": owner["rect"]})
        else:
            spanning = owner["label"] and (owner["rect"][0], owner["rect"][2]) != (leaf["rect"][0], leaf["rect"][2])
            out.append({"label": leaf["label"], "parent": owner["label"] if spanning else None,
                        "span": owner["rect"] if spanning else leaf["rect"]})
    return out


def _role(label):
    base = HEADER_UNIT.sub("", label or "").strip()
    return ROLES.get(fold(base))


def records(table, labels=None):
    """R33.13 Rows with header roles and cell locators; a row equal to the heading is marked, never priced."""
    if labels is None:
        labels = [c["text"] if c else None for c in table["rows"][0]["cells"]]
    roles = [_role(label) for label in labels]
    out = []
    for row in table["rows"]:
        texts = [c["text"] if c else None for c in row["cells"]]
        values = {role: text for role, text in zip(roles, texts) if role}
        cells = {role: (None if c is None else {"page": table["page"], "table": table["table"], "row": row["row"],
                                                 "box": c["box"], "text": c["text"]})
                 for role, c in zip(roles, row["cells"]) if role}
        repeated = [fold(t) if t else None for t in texts] == [fold(t) if t else None for t in labels]
        out.append({"page": table["page"], "row": row["row"], "values": values, "cells": cells,
                    "header": repeated})
    starts = [b[0] for b in table["bounds"]]
    return {"labels": labels, "roles": roles, "starts": starts, "rows": out}


PRICED = ("quantity", "rate")


def join_pages(tables):
    """R33.13 Drop repeated headings; join a split row only if item, alignment and open fields agree."""
    items, review, repeated, first = [], [], 0, None
    for table in tables:
        page = records(table, first["labels"] if first else None)
        if first and (len(page["starts"]) != len(first["starts"]) or any(
                abs(a-b) > ALIGN_TOL for a, b in zip(page["starts"], first["starts"]))):
            raise Rejected("columns_misaligned", page=table["page"])
        heads = [r for r in page["rows"] if r["header"]]
        body = [r for r in page["rows"] if not r["header"]]
        repeated += len(heads) - (0 if first else 1)
        for k, row in enumerate(body):
            last = items[-1] if items else None
            if k == 0 and first and last and last["open"]:
                reason = None
                if row["values"].get("item") != last["item"]:
                    reason = "item_identity_mismatch"
                elif any(last["values"].get(f) for f in PRICED if row["values"].get(f)):
                    reason = "fields_not_open"
                if reason is None:
                    for f, v in row["values"].items():
                        if f == "description" and v:
                            last["values"][f] = (last["values"].get(f) or "") + " " + v
                        elif f != "item" and v:
                            last["values"][f] = v
                    last["fragments"].append(row["cells"])
                    last["open"] = not all(last["values"].get(f) for f in PRICED)
                    continue
                review.append({"reason": reason, "fragment": last["fragments"][0]["item"],
                               "next": row["cells"]["item"]})
            items.append({"item": row["values"].get("item"), "values": dict(row["values"]),
                          "fragments": [row["cells"]],
                          "open": not all(row["values"].get(f) for f in PRICED)})
        first = first or page
    priced = [i for i in items if not i["open"]]
    return {"items": items, "priced": [i["item"] for i in priced], "count": len(priced),
            "headers_dropped": repeated, "review": review}


def bind_units(table):
    """R33.14 Take each quantity's unit from its own row, else from the quantity heading; keep the source cell."""
    page = records(table)
    q = page["roles"].index("quantity")
    heading = HEADER_UNIT.search(page["labels"][q] or "")
    head_cell = table["rows"][0]["cells"][q]
    out = []
    for row in page["rows"]:
        if row["header"] or not row["values"].get("quantity"):
            continue
        own = row["values"].get("unit")
        if own:
            unit, source = UNITS.get(fold(own), own), row["cells"]["unit"]
        elif heading:
            unit = UNITS.get(fold(heading.group(1)), heading.group(1))
            source = {"page": table["page"], "table": table["table"], "row": 1, "box": head_cell["box"],
                      "text": head_cell["text"]}
        else:
            unit, source = None, None
        out.append({"item": row["values"].get("item"), "quantity": row["values"]["quantity"], "unit": unit,
                    "unit_source": source, "quantity_source": row["cells"]["quantity"],
                    "status": "bound" if unit else "review"})
    return out


def rates(tables):
    """R33.15 Every recovered rate with page, table bounds, row ordinal and value box, taken before any sort."""
    out = []
    labels = None
    for table in tables:
        page = records(table, labels)
        labels = page["labels"]
        for row in page["rows"]:
            cell = row["cells"].get("rate")
            if not row["header"] and cell:
                out.append(dict(cell, item=row["values"].get("item")))
    return out


def verify_rates(values, pages):
    """R33.15 Reopen each rate at its row; a value without a full locator is held, not published."""
    by_page = {p["page"]: p for p in pages}
    out = []
    for v in values:
        missing = [k for k in ("page", "table", "row", "box") if v.get(k) is None]
        if missing:
            out.append({"item": v.get("item"), "text": v.get("text"), "status": "held",
                        "reason": "missing_" + ("row_ordinal" if "row" in missing else missing[0])})
            continue
        table = columns(by_page[v["page"]], v["table"])
        row = next((r for r in table["rows"] if r["row"] == v["row"]), None)
        hit = row and any(c and c["box"] == v["box"] and c["text"] == v["text"] for c in row["cells"])
        out.append({"item": v["item"], "text": v["text"], "status": "verified" if hit else "held",
                    "reason": None if hit else "locator_mismatch", "page": v["page"], "row": v["row"]})
    return {"values": out, "held": [o for o in out if o["status"] == "held"], "digest": digest(out)}
