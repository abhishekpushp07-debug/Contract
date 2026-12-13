"""Interpret explicit schedule roles and reconcile package arithmetic in INR."""
from collections import defaultdict
from decimal import Decimal
import re

from identity.model import key
from lots.model import code
from policy.model import require

UNITS = {"cum": "m³", "cu.m": "m³", "m3": "m³", "m³": "m³", "sqm": "m²", "sq.m": "m²",
         "m2": "m²", "m²": "m²", "m": "m", "metre": "m", "tonnes": "t", "tonne": "t",
         "t": "t", "kg": "kg", "job": "Job", "nos": "each", "each": "each", "cartload": "cartload"}
SECTION = re.compile(r"Section ([A-Za-z0-9.]+)(?: .+)?", re.I)
NOTE = re.compile(r"Note ([0-9]+)\s*[:.-]?\s*GST (excluded|included)", re.I)
ITEM = re.compile(r"[A-Za-z0-9][A-Za-z0-9()./_-]{0,95}")
SOR = re.compile(r"SOR ([0-9]{4}) ([A-Za-z0-9./_-]+)", re.I)


def _value(text, money=False, signed=False):
    if not text:
        return None
    raw = text.strip()
    if money:
        raw = raw.removeprefix("₹").strip()
    if not re.fullmatch(r"[+-]?(?:[0-9]{1,18}|[0-9]{1,3}(?:,[0-9]{3}){1,5})(?:\.[0-9]{1,9})?", raw):
        return None
    number = Decimal(raw.replace(",", ""))
    if number < 0 and not signed:
        return None
    return format(number, "f")


def _classify(values, cover):
    desc, serial = values.get("description") or "", values.get("serial")
    if cover:
        return "package_cover"
    if desc.casefold() in ("subtotal", "sub-total", "total", "grand total"):
        return "subtotal"
    if desc.casefold() == "adjustment":
        return "adjustment"
    if desc.casefold().startswith("provisional sum"):
        return "provisional"
    if SECTION.fullmatch(desc):
        return "section"
    if NOTE.fullmatch(desc):
        return "note"
    return "item" if desc and serial and ITEM.fullmatch(serial) else "unresolved"


def _interpret(row, table, revision, cover=False):
    values, issues = row["values"], row["issues"]
    if "lot" in values:
        require(values["lot"] in (table["lot"], "Lot "+table["lot"]), "Conflicting lot label")
    package = code(values["package"]) if "package" in values else None
    kind = _classify(values, cover)
    desc = values.get("cover" if cover else "description")
    serial = values.get("serial")
    if kind == "unresolved" or not desc:
        issues.append("unknown_line")
    if kind in ("section", "note") and any(value for field, value in values.items()
                                          if field not in ("lot", "description", "package")):
        issues.append("unexpected_heading_value")
    if kind in ("adjustment", "subtotal") and any(values.get(k) for k in (
            "quantity", "rate", "alternate", "gst", "target")):
        issues.append("ambiguous_summary")
    if kind == "adjustment" and (serial or values.get("unit")):
        issues.append("ambiguous_adjustment")
    q, r = _value(values.get("quantity")), _value(values.get("rate"), True)
    amount = _value(values.get("amount"), True, kind == "adjustment")
    for field, parsed in (("quantity", q), ("rate", r), ("amount", amount)):
        if values.get(field) and parsed is None:
            issues.append("invalid_"+field)
    unit = values.get("unit")
    normalized = UNITS.get((unit or "").casefold())
    if kind in ("item", "package_cover") and normalized is None:
        issues.append("unresolved_unit")
    rate_cell = row["cells"].get("rate")
    blank = bool(rate_cell and rate_cell["blank"])
    quote = "quoted" if r is not None else "unquoted" if blank else "unknown"
    if kind != "item":
        quote = "allowance" if kind == "provisional" else "not_applicable"
    computed = None
    if kind == "item" and q is not None and r is not None and normalized:
        computed = format(Decimal(q)*Decimal(r), "f")
        if amount is not None and Decimal(computed) != Decimal(amount):
            issues.append("amount_mismatch")
    if kind == "item" and computed is None:
        issues.append("incomplete_pricing")
    target = values.get("target")
    conversion = None
    if target:
        alias = UNITS.get(target.casefold())
        same = normalized is not None and alias == normalized
        conversion = dict(target=target, status="alias" if same else "unresolved",
                          factor="1" if same else None)
        if not same:
            issues.append("conversion_required")
    raw_code = values.get("code")
    match = SOR.fullmatch(raw_code or "")
    if raw_code and not match and not ITEM.fullmatch(raw_code):
        issues.append("unqualified_code")
    ref = dict(raw=raw_code, edition=match[1] if match else None, code=match[2] if match else raw_code)
    preview = " | ".join(v for v in (serial, desc, " ".join(v for v in (
        values.get("quantity"), unit) if v), values.get("rate"), values.get("amount")) if v)
    ident = key("line", revision, table["lot_id"], table["sha256"], table.get("selection"),
                table["sheet"], package, cover, row.get("page"), row["line"])
    return dict(row, id=ident, revision=revision, lot=table["lot"], package=package, kind=kind,
                serial=serial, specification=desc, schedule_code=ref, raw_unit=unit, unit=normalized,
                conversion=conversion, quantity=q, scale=len(q.partition(".")[2]) if q else None,
                rate=r, quote=quote, amount=amount, computed=computed, preview=preview,
                parent=None, section=None, alternative_to=None, additive=kind == "item",
                derived=kind == "subtotal", gst=None)


def _relations(rows):
    numbers, notes, sections = defaultdict(list), defaultdict(list), defaultdict(list)
    section = None
    for row in rows:
        if row["kind"] == "section":
            section = SECTION.fullmatch(row["specification"])[1]
            sections[section].append(row)
        elif row["kind"] == "note":
            notes[NOTE.fullmatch(row["specification"])[1]].append(row)
        elif row["kind"] in ("item", "provisional"):
            row["section"] = section
            if row["serial"]:
                numbers[row["serial"]].append(row)
    for group in (*numbers.values(), *notes.values(), *sections.values()):
        if len(group) > 1:
            for row in group:
                row["issues"].append("duplicate_"+row["kind"])
    for row in rows:
        if row["kind"] != "item":
            continue
        values, serial, section = row["values"], row["serial"], row["section"]
        parent = values.get("parent")
        if not parent and section and serial.startswith(section+"."):
            parent = section
        if parent:
            options = sections[parent]+numbers[parent]
            if (len(options) == 1 and options[0]["line"] < row["line"]
                    and options[0].get("page") == row.get("page")
                    and (options[0]["kind"] != "section" or parent == section)):
                row["parent"] = dict(serial=parent, row=options[0]["id"])
                if options[0]["kind"] == "item":
                    options[0]["issues"].append("parent_pricing_review")
            else:
                row["issues"].append("ambiguous_parent")
        other = values.get("alternate")
        if other:
            row["additive"] = False
            options = numbers[other]
            if (len(options) == 1 and options[0]["kind"] == "item"
                    and not options[0]["values"].get("alternate")):
                row["alternative_to"] = dict(serial=other, row=options[0]["id"])
            else:
                row["issues"].append("ambiguous_alternative")
        elif re.search(r"\balternat(?:e|ive)\b", row["specification"], re.I):
            row["additive"] = False
            row["issues"].append("missing_alternative")
        if values.get("gst"):
            match = re.fullmatch("Note ([0-9]+)", values["gst"], re.I)
            if match and len(notes[match[1]]) == 1:
                note = notes[match[1]][0]
                row["gst"] = dict(note=match[1], basis=NOTE.fullmatch(note["specification"])[2].lower(),
                                  row=note["id"])
            else:
                row["issues"].append("unresolved_tax_basis")


def _total(rows, cover, complete, warnings):
    items = [r for r in rows if r["kind"] == "item"]
    adjustments = [r for r in rows if r["kind"] == "adjustment"]
    bases = {r["gst"]["basis"] if r["gst"] else None for r in items}
    if not complete:
        warnings.append("partial_schedule")
    if not items or any(r["issues"] for r in rows):
        warnings.append("unresolved_rows")
    if any(r["kind"] == "provisional" or r["alternative_to"] for r in rows):
        warnings.append("pricing_choice_required")
    if len(bases) > 1:
        warnings.append("mixed_tax_basis")
    if any(r["amount"] is None for r in adjustments):
        warnings.append("missing_adjustment")
    if cover and (cover["issues"] or cover["amount"] is None or cover["quantity"] is None):
        warnings.append("invalid_cover")
    before = after = None
    if not warnings:
        total = sum(Decimal(r["computed"]) for r in items)
        result = total+sum(Decimal(r["amount"]) for r in adjustments)
        if any(r["amount"] is not None and Decimal(r["amount"]) != total
               for r in rows if r["kind"] == "subtotal"):
            warnings.append("subtotal_mismatch")
        if cover and Decimal(cover["amount"]) != result:
            warnings.append("cover_mismatch")
        if result < 0:
            warnings.append("negative_total")
        if not warnings:
            before, after = format(total, "f"), format(result, "f")
    return dict(currency="INR", item_count=len(items), before_adjustment=before,
                adjustments=[r["id"] for r in adjustments], after_adjustment=after, warnings=warnings)


def parse(table, revision, complete):
    summary = table.pop("cover_table")
    covers = {}
    if summary:
        for raw in summary["rows"]:
            row = _interpret(raw, table, revision, True)
            require(row["package"] not in covers, "Repeated package cover")
            covers[row["package"]] = row
    table["cover_header"] = dict(sheet=summary["sheet"], header=summary["header"]) if summary else None
    groups = defaultdict(list)
    for raw in table.pop("rows"):
        row = _interpret(raw, table, revision)
        groups[row["package"]].append(row)
    require(not covers or covers.keys() == groups.keys(), "Cover and detail packages differ")
    result = []
    for package, rows in groups.items():
        _relations(rows)
        cover = covers.get(package)
        warnings = ["source_warning"] if table["warnings"] else []
        if table.get("other_sheets"):
            warnings.append("additional_sheets")
        totals = _total(rows, cover, complete, warnings)
        result.append(dict(package=package, lot=table["lot"], cover=cover, rows=rows, totals=totals))
    table["packages"] = result
    return table
