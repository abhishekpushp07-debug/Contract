"""B07 group 5 controls: portal bulletins as dated rules, the 2 December window, item withdrawals, meetings, zone gaps."""
from datetime import datetime, time, timedelta

from v3.b07.common import IST, Rejected, comparison, digest

CATEGORIES = ("works", "services", "stores")


def _at(text):
    return datetime.fromisoformat(text).astimezone(IST)


def eligibility(bulletin, tender):
    """B07.22 Return why one tender does or does not meet a bulletin's date, window and unopened conditions."""
    window = bulletin.get("window")
    if not window or not window.get("from") or not window.get("to"):
        raise Rejected("bulletin-without-window", bulletin=bulletin["id"])
    closing = _at(tender["closing"])
    if closing.date().isoformat() != window["date"]:
        return "not-on-date"
    if not time.fromisoformat(window["from"]) <= closing.time() <= time.fromisoformat(window["to"]):
        return "outside-window"
    if tender["status"] != bulletin["conditions"]["status"]:
        return tender["status"]
    return "eligible"


def bulletin_rules(bulletins, corrections, tenders):
    """B07.21 Portal bulletins are stored as dated rules with their own match log; unit corrections are notice events."""
    rules, log, events = {}, [], {}
    for b in bulletins:
        if b["scope"] != "portal":
            raise Rejected("unit-scoped-bulletin", bulletin=b["id"])
        rule = {"issued": b["issued"], "window": b["window"], "conditions": b["conditions"], "shift_days": b["shift_days"]}
        rules[b["id"]] = dict(rule, digest=digest(rule))
        for t in tenders:
            log.append({"rule": b["id"], "tender": t["tender"], "result": eligibility(b, t)})
    for c in corrections:
        if not c.get("unit"):
            raise Rejected("unscoped-correction", correction=c["id"])
        events.setdefault(c["tender"], []).append({"id": c["id"], "unit": c["unit"], "field": c["field"],
                                                   "value": c["value"], "issued": c["issued"]})
    return {"rules": rules, "rule_log": log, "events": dict(sorted(events.items()))}


def apply_outage_extension(bulletin, tenders):
    """B07.22 Only unopened bids due inside the stated window on its date move, by the date shift alone."""
    moved, kept = {}, {}
    for t in tenders:
        result = eligibility(bulletin, t)
        if result == "eligible":
            closing = _at(t["closing"])
            moved[t["tender"]] = {"from": closing.isoformat(),
                                  "to": (closing + timedelta(days=bulletin["shift_days"])).isoformat(),
                                  "bulletin": bulletin["id"]}
        else:
            kept[t["tender"]] = {"closing": _at(t["closing"]).isoformat(), "reason": result}
    return {"moved": moved, "kept": kept}


def withdraw_items(tender, orders):
    """B07.23 Withdrawals touch only the schedule/item pairs an order lists; status follows the remaining items."""
    items = {"%s/%s" % (s, i): "active" for s, numbers in sorted(tender["schedules"].items()) for i in numbers}
    cancelled_by = None
    for o in orders:
        if o.get("cancel_entire"):
            cancelled_by = o["order"]
            continue
        for pair in o["withdraw"]:
            if len(pair) != 2 or not pair[0]:
                raise Rejected("unscoped-withdrawal", order=o["order"], entry=list(pair))
            key = "%s/%s" % tuple(pair)
            if key not in items:
                raise Rejected("unknown-item", order=o["order"], item=key)
            items[key] = "withdrawn:" + o["order"]
    if cancelled_by:
        items = {k: "cancelled:" + cancelled_by for k in items}
        status = "cancelled"
    else:
        status = "active" if any(v == "active" for v in items.values()) else "all-items-withdrawn"
    return {"ref": comparison(tender["ref"]), "items": items, "status": status}


def reconcile_meeting(copies):
    """B07.24 Copies group into one meeting by unit, reference and date; minutes count only with recorded proceedings."""
    events = {}
    for c in copies:
        if not c.get("meeting_date"):
            raise Rejected("undated-meeting-copy", copy=c["copy"])
        key = "%s|%s|%s" % (c["unit"], comparison(c["ref"]), c["meeting_date"])
        ev = events.setdefault(key, {"documents": [], "sources": [], "minutes": {"status": "awaited", "copies": []}})
        if c.get("proceedings"):
            ev["minutes"]["copies"].append(c["copy"])
            ev["minutes"]["status"] = "received"
        else:
            ev["documents"].append({"copy": c["copy"], "source": c["source"], "digest": c["digest"]})
        if c["source"] not in ev["sources"]:
            ev["sources"].append(c["source"])
    return {"events": dict(sorted(events.items())), "count": len(events)}


def zone_audit(roster, offices, cells):
    """B07.25 Every dated division is crossed with works, services and stores; verified works never hide named gaps."""
    known = {code: zone for zone, z in roster["zones"].items() for code in z["divisions"]}
    verified = set()
    for c in cells:
        if c["division"] not in known:
            raise Rejected("division-not-on-roster", division=c["division"])
        if c["category"] not in CATEGORIES:
            raise Rejected("unknown-category", category=c["category"])
        if c["verified"]:
            verified.add((c["division"], c["category"]))
    out = {}
    for zone, z in sorted(roster["zones"].items()):
        gaps, uncovered = [], []
        for code in z["divisions"]:
            missing = [cat for cat in CATEGORIES if (code, cat) not in verified]
            gaps += [{"division": code, "office": offices.get(code), "category": cat} for cat in missing]
            if len(missing) == len(CATEGORIES):
                uncovered.append(code)
        out[zone] = {"chart": z["chart"], "verified_works": any((d, "works") in verified for d in z["divisions"]),
                     "gaps": gaps, "uncovered_divisions": uncovered}
    return out


def rail_amendments(bulletin, corrections, tenders, item_tender, orders, copies, roster, offices, cells):
    """B07-5 The unopened-only bulletin moves eligible bids alone; opened, out-of-window and zone peers stay put."""
    rules = bulletin_rules([bulletin], corrections, tenders)
    applied = apply_outage_extension(bulletin, tenders)
    zones = {t["tender"]: t["zone"] for t in tenders}
    moved_zones = sorted({zones[t] for t in applied["moved"]})
    return {"moved": applied["moved"], "kept": applied["kept"], "events": rules["events"],
            "rule": rules["rules"][bulletin["id"]]["digest"], "moved_zones": moved_zones,
            "zone_peers_kept": sorted(t for t in applied["kept"] if zones[t] in moved_zones),
            "items": withdraw_items(item_tender, orders)["status"], "meetings": reconcile_meeting(copies)["count"],
            "zone_gaps": {z: len(v["gaps"]) for z, v in zone_audit(roster, offices, cells).items()}}
