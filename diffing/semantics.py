"""Align checked clause and item readings. Retain both physical locations."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
import re

from boq import read_items
from clauses import extract_sections
from policy.model import require


_MONEY = re.compile(r"(?:(EMD|bid security|amount|deposit|tender fee|minimum turnover) *:? *)?"
                    r"(?:INR|₹) *([0-9]{1,15}(?:\.[0-9]{1,4})?) *(lakh|crore)?\.?", re.I)
_EXPERIENCE = re.compile(r"(?:([0-9]{1,3})[- ]years? experience|"
                         r"eligibility minimum ([0-9]{1,3}) years?)\.?", re.I)
_SUBMISSION = re.compile(r"(offline|portal|online|postal) submission\.?", re.I)
_DUE = re.compile(r"(due|deadline|submission date) (\d{4}-\d{2}-\d{2})\.?", re.I)


def _fold(text):
    return " ".join(text.split())


def _field(body):
    text = _fold(body)
    amount = _MONEY.fullmatch(text)
    if amount:
        label, value, unit = amount.groups()
        scale = {"": 1, "lakh": 100000, "crore": 10000000}[(unit or "").lower()]
        return ("amount_inr", (label or "").lower()), format((Decimal(value)*scale).normalize(), "f")
    years = _EXPERIENCE.fullmatch(text)
    if years:
        return ("eligibility_years", ""), int(years[1] or years[2])
    method = _SUBMISSION.fullmatch(text)
    if method:
        return ("submission_method", ""), method[1].lower()
    day = _DUE.fullmatch(text)
    if day:
        try:
            return ("operative_date", day[1].lower()), date.fromisoformat(day[2]).isoformat()
        except ValueError:
            pass
    return None, None


def _section_change(a, b, version):
    if a["excerpt"] == b["excerpt"]:
        if a["pages"] == b["pages"]:
            return None
        return "moved", "layout", {}
    if _fold(a["excerpt"]) == _fold(b["excerpt"]):
        return "whitespace", "cosmetic", {}
    if version == "v2":
        name, old = _field(a["body"])
        other, new = _field(b["body"])
        if name and name == other and old != new:
            facts = dict(before=old, after=new)
            name, label = name
            if name == "amount_inr":
                if label:
                    facts["field"] = label
                x, y = Decimal(old), Decimal(new)
                facts["multiple"] = format(y/x, "f") if x and y % x == 0 else None
                facts["direction"] = "increase" if y > x else "decrease"
            return name, "critical", facts
        if re.search(r"\b(?:and/or|eligibility|qualif\w*|experience)\b", a["body"]+" "+b["body"], re.I):
            return "possible_qualification", "critical", {}
    return "wording", "review", {}


def _sections(item, complete):
    report = extract_sections(dict(source=item["source"], hash=item["sha256"]))
    sections = report["sections"]
    containers = {s["id"]: s["number"] for s in sections}
    groups = defaultdict(list)
    margins = []
    pages = {p["page"]: [] for p in report["pages"]}
    for s in sections:
        if s["kind"] == "margin":
            margins.append(s["citations"][0]["margin"])
            continue
        raw = s["raw"]
        refs = []
        for c in s["citations"]:
            p = c["locator"]["page"]
            refs.append(p)
            pages[p].append(_fold(raw[slice(*c["range"])]))
        group = (s["kind"], containers.get(s["container_id"]), s["number"] or _fold(raw))
        groups[group].append(dict(section_id=s["id"], excerpt=raw, body=raw[s["body_start"]:],
                                  pages=list(dict.fromkeys(refs)), citations=s["citations"],
                                  warnings=s["warnings"], incomplete=s["incomplete"],
                                  context_ids=[c["section_id"] for c in s["context"]]))
    indexed = all(p["indexed"] for p in report["pages"]) and all(not s["incomplete"] for s in sections)
    return dict(groups=groups, pages=[tuple(lines) for lines in pages.values()], margins=margins,
                indexed=indexed, complete=complete and indexed, warnings=report["warnings"])


def _insertions(old, new):
    """A unique page subsequence proves insertions within this indexed text view."""
    a, b = old["pages"], new["pages"]
    if (not old["indexed"] or not new["indexed"] or len(b) <= len(a)
            or len(set(a)) != len(a) or len(set(b)) != len(b)):
        return []
    seen = set(a)
    if [page for page in b if page in seen] != a:
        return []
    return [i for i, page in enumerate(b, 1) if page not in seen]


def _items(item, packet, tag):
    file = dict(sha256=item["sha256"])
    if "regions" in item:
        file["pdf"] = dict(source=item["source"], hash=item["sha256"], regions=item["regions"])
    else:
        file["workbook"] = item["source"]
    edition = dict(revision=tag, complete=packet["complete"], files=[file], citation=packet["citation"])
    report = read_items(dict(editions=[edition], effective_revision=tag))
    reading, = report["editions"]
    table, = reading["files"]
    groups = defaultdict(list)
    warnings = list(table["warnings"])
    if table.get("other_sheets"):
        warnings.append("uncompared_sheets")
    for package in table["packages"]:
        if package["cover"] or any(r["kind"] != "item" for r in package["rows"]):
            warnings.append("non_item_rows_excluded")
        for row in package["rows"]:
            if row["kind"] != "item":
                continue
            code = row["schedule_code"]
            key = (("code", code["edition"], code["code"]) if code["code"]
                   else ("serial_specification", row["specification"], row["serial"]))
            quantity = row["cells"].get("quantity")
            groups[(package["package"], *key)].append(dict(
                row_id=row["id"], excerpt=row["preview"], values=row["values"], cells=row["cells"],
                quantity=row["quantity"], raw_unit=row["raw_unit"], unit=row["unit"],
                section=row["section"], locator=quantity["locator"] if quantity else None,
                warnings=row["issues"]))
    require(sum(map(len, groups.values())) <= 512, "Too many BOQ items")
    return dict(groups=groups, complete=reading["inventory_complete"], warnings=warnings)


def _item_change(a, b):
    changed = sorted(k for k in a["values"].keys() | b["values"].keys()
                     if a["values"].get(k) != b["values"].get(k))
    if a["section"] != b["section"]:
        changed.append("section")
    details = dict(fields=changed)
    if "quantity" in changed:
        delta = None
        # MT is compared literally, never converted to tonnes or any other spelling.
        same = ((a["unit"] and a["unit"] == b["unit"]) or a["raw_unit"] == b["raw_unit"] == "MT")
        if same and a["quantity"] is not None and b["quantity"] is not None:
            delta = format(Decimal(b["quantity"])-Decimal(a["quantity"]), "+f")
        if delta and Decimal(delta) == 0 and len(changed) == 1:
            return "number_format", "cosmetic", details
        details.update(delta=delta, comparable=delta is not None)
        return "quantity", "critical", details
    if changed:
        return "item_changed", "critical", details
    locations = [{k: record["locator"].get(k) for k in ("sheet", "cell", "page", "box")}
                 if record["locator"] else None for record in (a, b)]
    if locations[0] != locations[1]:
        return "moved", "layout", {}
    return None


def _ambiguous(row, bill):
    if bill:
        return bool(set(row["warnings"]) & {"unverified_code", "unverified_serial", "duplicate_item",
                                            "unqualified_code", "unverified_description"})
    return row["incomplete"] or "duplicate_heading" in row["warnings"]


def evaluate(a, b, role, packets, version):
    bill = role == "boq"
    if bill:
        old, new = _items(a, packets[0], "before"), _items(b, packets[1], "after")
    else:
        old, new = _sections(a, packets[0]["complete"]), _sections(b, packets[1]["complete"])
    events = []
    for key in dict.fromkeys([*old["groups"], *new["groups"]]):
        left, right = old["groups"][key], new["groups"][key]
        basis = key[1] if bill else key[0]
        info = dict(version=version, subject=key[-1], basis=basis,
                    context=list(key[:-1]), alignment="matched")
        if (len(left) > 1 or len(right) > 1 or any(_ambiguous(r, bill) for r in left+right)
                or (basis == "unlabelled" and not (left and right))):
            info.update(alignment="uncertain")
            events.append(dict(info, kind="ambiguous", severity="review", before=left, after=right))
            continue
        before = left[0] if left else None
        after = right[0] if right else None
        if not (left and right):
            known = (old if not left else new)["complete"]
            kind = ("added" if right else "removed") if known else "absence_unconfirmed"
            info.update(alignment="unpaired")
            result = kind, "review", {}
        else:
            result = _item_change(before, after) if bill else _section_change(before, after, version)
        if result:
            kind, severity, facts = result
            events.append(dict(info, kind=kind, severity=severity, before=before, after=after, details=facts))
    result = dict(changes=events, reader_warnings=dict(before=old["warnings"], after=new["warnings"]))
    if not bill:
        first, second = old["margins"], new["margins"]
        def signatures(rows):
            return Counter((r["role"], r["text"]) for r in rows)
        if signatures(first) != signatures(second):
            events.append(dict(version=version, kind="margin_wording", severity="review",
                               subject="margins", before=first, after=second, alignment="uncertain"))
        elif first:
            result["matched_margins"] = dict(before=first, after=second)
        result.update(inserted_pages=_insertions(old, new),
                      fully_indexed=old["indexed"] and new["indexed"])
    return result
