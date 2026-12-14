"""B26 group 5 (regional): script aliases, consignment roles, Mahe worksite, local financial fields, route permissions."""
import re

from rights import evaluate  # reuse the dated, per-action permission engine
from values import normalize  # reuse the financial and milestone cell reader

from v3.b26.common import Rejected, fold, ref_key, scripts


# ---------------------------------------------------------------- B26.21
def alias_table(aliases, confirmations, office_scripts):
    """B26.21 Keep each Tamil or Malayalam spelling as printed; link it only on the issuing office's confirmation."""
    confirmed = {(c["alias"], c["office"]): c["evidence"] for c in confirmations}
    rows, linked = [], {}
    for a in sorted(aliases, key=lambda a: a["id"]):
        script = [s for s in scripts(a["source_text"]) if s != "LATIN"]
        if len(script) != 1:
            raise Rejected("alias-script-mixed", alias=a["id"], scripts=script)
        evidence = confirmed.get((a["id"], a["candidate"]))
        row = {"id": a["id"], "source_text": a["source_text"], "script": script[0], "candidate": a["candidate"],
               "cross_script": script[0] != office_scripts[a["candidate"]], "confirmation": evidence,
               "status": "confirmed" if evidence else "unconfirmed", "linked_to": a["candidate"] if evidence else None}
        rows.append(row)
        if evidence:
            linked.setdefault(a["candidate"], []).append(a["id"])
    return {"aliases": rows, "linked": linked, "pending": [r["id"] for r in rows if r["status"] == "unconfirmed"]}


# ---------------------------------------------------------------- B26.22
ROLES = ("buyer", "consignee", "dispatch")


def consignment_locations(consignment):
    """B26.22 One record per role under the consignment ID; a shared address text never merges roles."""
    by_role = {}
    for entry in consignment["addresses"]:
        role = entry.get("role")
        if role not in ROLES:
            raise Rejected("address-role-invalid", consignment=consignment["consignment"], role=role)
        if role in by_role:
            raise Rejected("role-repeated", consignment=consignment["consignment"], role=role)
        by_role[role] = entry
    missing = [r for r in ROLES if r not in by_role]
    if missing:
        raise Rejected("role-missing", consignment=consignment["consignment"], roles=missing)
    if not by_role["consignee"].get("island"):
        raise Rejected("consignee-island-missing", consignment=consignment["consignment"])
    texts = {}
    for role in ROLES:
        texts.setdefault(fold(by_role[role]["text"]), []).append(role)
    return {"consignment": consignment["consignment"], "ref": ref_key(consignment["ref"]),
            "locations": {role: {"text": by_role[role]["text"], "region": by_role[role]["region"]} for role in ROLES},
            "delivery_island": by_role["consignee"]["island"],
            "shared_text": sorted(roles for roles in texts.values() if len(roles) > 1)}


# ---------------------------------------------------------------- B26.23
def locate_worksite(site, ut_districts):
    """B26.23 Jurisdiction from the UT district list first; transit stops stay in travel order and never relocate the site."""
    ut = ut_districts.get(site.get("district"))
    stops = [{"seq": i, "stop": s} for i, s in enumerate(site["directions"], 1)]
    return {"ref": ref_key(site["ref"]), "site": site["site"], "district": site.get("district"),
            "jurisdiction": ut, "status": "mapped" if ut else "unresolved-site-district", "route": stops}


# ---------------------------------------------------------------- B26.24
WAIVER = re.compile(r"(?:emd|deposit|security)?\s*(?:waived|exempted|not required)\.?")


def financial_cell(raw, role):
    """B26.24 Amount and disclosure status kept apart; an explicit waiver is its own status, a blank stays unknown."""
    text = fold(raw)
    if role == "deposit" and text and WAIVER.fullmatch(text):
        return {"raw": raw, "disclosure": "waived", "amount": None}
    if not text:
        return {"raw": raw, "disclosure": "not-disclosed", "amount": None}
    reading = normalize(raw, "estimate" if role == "estimate" else "emd", "en-IN")
    if reading["state"] != "number":
        return {"raw": raw, "disclosure": "unreadable", "amount": None, "warnings": reading["warnings"]}
    return {"raw": raw, "disclosure": "stated", "amount": reading["amount"], "currency": reading["currency"]}


def financial_fields(rows):
    """B26.24 Read the estimate and deposit cells of each local notice."""
    return [{"ref": ref_key(r["ref"]), "estimate": financial_cell(r["estimate"], "estimate"),
             "deposit": financial_cell(r["deposit"], "deposit")} for r in sorted(rows, key=lambda r: r["ref"])]


# ---------------------------------------------------------------- B26.25
ACTIONS = {"listing": ("metadata", "link"), "attachment": ("retrieve", "derivative")}


def permission_table(resources, terms, at):
    """B26.25 Permissions keyed by route, resource type and action; attachment reuse is decided on its own."""
    asks = [{"id": "%s--%s" % (r["resource"]["id"], action), "resource": r["resource"]["id"], "action": action, "at": at}
            for r in resources for action in ACTIONS[r["type"]]]
    report = evaluate({"snapshots": terms, "resources": [r["resource"] for r in resources], "requests": asks})
    decided = {d["id"]: (d["status"], d["reason"]) for d in report["decisions"]}
    table, reasons = {}, {}
    for r in sorted(resources, key=lambda r: (r["route"], r["type"])):
        for action in ACTIONS[r["type"]]:
            key = "%s|%s|%s" % (r["route"], r["type"], action)
            table[key], reason = decided["%s--%s" % (r["resource"]["id"], action)]
            if table[key] != "allow":
                reasons[key] = reason
    gaps = sorted(reasons)
    return {"table": table, "gaps": gaps, "reasons": reasons,
            "listing_readable": sorted({k.split("|")[0] for k, v in table.items()
                                        if k.endswith("|listing|metadata") and v == "allow"})}


# ---------------------------------------------------------------- B26-5
def bid_closing(row):
    """B26-5 Closing comes only from the closing cell; a sailing or delivery date never fills it."""
    closing = normalize(row["closing"], "submission_end", "en-IN") if row["closing"].strip() else None
    sailing = normalize(row["sailing"], "delivery", "en-IN") if row["sailing"].strip() else None

    def when(reading):
        if reading is None or reading["state"] != "local":
            return None
        return reading["date"] + ("T" + reading["time"] if reading["time"] else "")
    return {"ref": ref_key(row["ref"]), "closing": when(closing),
            "closing_status": "stated" if when(closing) else "unknown", "sailing": when(sailing)}


def group_check(rows, timetable, changes, consignment):
    """B26-5 Shipping dates, sailing amendments and dispatch roles leave the bid closing date as published or unknown."""
    from v3.b26.lakshadweep import apply_date_changes  # sailing amendments are routed by clause in B26.20
    closings = [bid_closing(r) for r in sorted(rows, key=lambda r: r["ref"])]
    updated = apply_date_changes(timetable, changes)
    roles = consignment_locations(consignment)
    return {"closings": closings, "timetable": {"bid": updated["bid"], "sailing": updated["sailing"]["departs"]},
            "delivery_island": roles["delivery_island"], "unknown": [c["ref"] for c in closings
                                                                     if c["closing_status"] == "unknown"]}
