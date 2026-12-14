"""B22 group 3 (Jammu and Kashmir): current hosts, work districts, civic grouping, division histories and
schedule-scoped corrections."""
import re
from urllib.parse import urlsplit

from v3.b22.common import Rejected, comparison, find, fold, in_window


def current_host(notice, page, window):
    """B22.11 A dated current notice plus its linked, dated, matching detail page confirms the host; labels are not read."""
    reasons = []
    if not in_window(notice["dated"], window):
        reasons.append("notice-outside-window")
    if page["url"] != notice["link"]:
        reasons.append("not-the-linked-page")
    if comparison(page["reference"]) != comparison(notice["reference"]):
        reasons.append("reference-mismatch")
    if not page.get("page_date") or not in_window(page["page_date"], window):
        reasons.append("detail-not-dated-in-window")
    confirmed = not reasons
    return {"department": notice["department"], "confirmed": confirmed,
            "host": urlsplit(page["url"]).hostname if confirmed else None,
            "detail_url": page["url"] if confirmed else None, "reasons": reasons, "labels_recorded": page["labels"]}


def current_hosts(pairs, window):
    return {n["id"]: current_host(n, p, window) for n, p in sorted(pairs, key=lambda np: np[0]["id"])}


def _district_in(text, districts):
    hits = [d for d in districts if re.search(rf"\b{re.escape(d)}\b", text)]
    return hits[-1] if hits else None


def work_district(listing, districts):
    """B22.12 Work district from the site schedule only; the division address is kept as the buyer's contact."""
    work = set()
    for row in listing["schedule"]:
        if not row.get("district"):
            raise Rejected("no-site-district", listing=listing["id"], item=row["item"])
        if row["district"] not in districts:
            raise Rejected("unknown-district", listing=listing["id"], district=row["district"])
        work.add(row["district"])
    contact = {"office": listing["division"], "address": listing["division_address"],
               "district": _district_in(listing["division_address"], districts)}
    return {"work_districts": sorted(work), "buyer_contact": contact,
            "division_outside_work_district": contact["district"] not in work}


def work_districts(listings, districts):
    return {x["id"]: work_district(x, districts) for x in sorted(listings, key=lambda x: x["id"])}


def group_civic(notices, registry):
    """B22.13 Civic notices group only when the signing local body and the invitation number both match."""
    groups, records, conflicts = {}, {}, []
    for n in sorted(notices, key=lambda n: n["id"]):
        body = find(n["signature"], registry, kinds={"government"})
        if len(body) != 1 or registry[body[0]]["level"] != "local":
            raise Rejected("signing-local-body-not-resolved", notice=n["id"], found=body)
        groups.setdefault((body[0], comparison(n["invitation_no"])), []).append(n)
    for (body, number), rows in sorted(groups.items()):
        key = f"{body}|{number}"
        if len({r["signed_sha"] for r in rows}) > 1:
            conflicts.append({"key": key, "notices": [r["id"] for r in rows],
                              "reason": "same-number-different-signed-original"})
            continue
        records[key] = {"body": body, "signed_sha": rows[0]["signed_sha"], "postings": [r["id"] for r in rows],
                        "headings": [r["heading"] for r in rows]}
    return {"records": records, "count": len(records), "conflicts": conflicts}


def procurement_history(projects, registry):
    """B22.14 History keyed by department and division code; a shared site is a separate relation, never a merge."""
    history, sites = {}, {}
    for p in sorted(projects, key=lambda p: p["id"]):
        division = registry[p["division"]]
        key = f"{division['parent_id']}|{division['code']}"
        history.setdefault(key, []).append(p["ref"])
        sites.setdefault(f"{p['site']['lat']},{p['site']['lon']}", []).append((p["id"], key))
    shared = [{"site": site, "projects": [pid for pid, _ in rows], "divisions": sorted({k for _, k in rows})}
              for site, rows in sorted(sites.items()) if len({k for _, k in rows}) > 1]
    return {"history": history, "shared_sites": shared}


_CORRECTION = re.compile(r"Schedule\s+(?P<schedule>[A-Z])\s*,\s*item\s+(?P<item>\d+(?:\.\d+)*)\s*,\s*"
                         r"(?P<field>quantity|rate|description)\s+revised\s+to\s+(?P<value>.+?)\.?$", re.I)
_FIELDS = {"quantity": "qty", "rate": "rate", "description": "desc"}


def parse_correction(text):
    """B22.15 Split a correction into schedule ID, item number and revised field; no schedule means no change."""
    m = _CORRECTION.search(text)
    if not m:
        if re.search(r"\bitem\s+\d", text, re.I):
            raise Rejected("schedule-not-named", text=text)
        raise Rejected("correction-not-parsed", text=text)
    return {"schedule": m["schedule"].upper(), "item": m["item"], "field": _FIELDS[m["field"].lower()],
            "value": m["value"].strip()}


def apply_scope_correction(boq, text):
    """B22.15 Join schedule, item and field to the bill of quantities and change only that one row."""
    c = parse_correction(text)
    if c["schedule"] not in boq:
        raise Rejected("schedule-not-in-boq", schedule=c["schedule"])
    rows = [r for r in boq[c["schedule"]] if r["item"] == c["item"]]
    if len(rows) != 1:
        raise Rejected("item-not-unique-in-schedule", schedule=c["schedule"], item=c["item"], found=len(rows))
    value = c["value"]
    if c["field"] == "qty":
        qty, _, unit = value.partition(" ")
        if fold(unit) != fold(rows[0]["unit"]):
            raise Rejected("unit-mismatch", stated=unit, boq=rows[0]["unit"])
        value = qty
    out = {s: [dict(r) for r in items] for s, items in boq.items()}
    target = next(r for r in out[c["schedule"]] if r["item"] == c["item"])
    before = target[c["field"]]
    target[c["field"]] = value
    path = f"{c['schedule']}/{c['item']}/{c['field']}"
    return {"correction": c, "boq": out, "changed": {path: {"before": before, "after": value}}}


def group_check(parts, registry, districts):
    """B22-3 The site schedule alone gives the work district; a missing site district stays unresolved."""
    placed, unresolved = {}, []
    for listing in parts["listings"]:
        try:
            placed[listing["id"]] = work_district(listing, districts)
        except Rejected as exc:
            unresolved.append({"listing": listing["id"], "reason": exc.reason})
    history = procurement_history(parts["projects"], registry)
    return {"placed": placed, "unresolved": unresolved, "history": history,
            "division_never_assigns": all(p["buyer_contact"]["district"] not in p["work_districts"]
                                          for p in placed.values()) and bool(unresolved)}
