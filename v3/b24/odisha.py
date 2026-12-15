"""B24 group 2 (Odisha): frozen department samples, water schedules, mining buyers, board copies and Odia annexures."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation

from v3.b24.common import Rejected, day, digest, digit_scripts, fold_digits, printed_date, ref_key, scoped_key


# ---------------------------------------------------------------- B24.06
def freeze_samples(samples):
    """B24.06 Freeze each department's reference set on its own; the pinned digest guards it before comparison."""
    out = {}
    for dept, refs in sorted(samples.items()):
        keys = sorted({ref_key(r) for r in refs})
        out[dept] = {"dept": dept, "refs": keys, "digest": digest([dept, keys])}
    return out


def compare_samples(frozen, records, window):
    """B24.06 Compare every frozen department set with portal records of the same window, department by department."""
    start, end = day(window["start"]), day(window["end"])
    in_window = [r for r in records if start <= day(r["published_on"]) <= end]
    departments, missing_total = {}, 0
    for dept, sample in sorted(frozen.items()):
        if digest([dept, sample["refs"]]) != sample["digest"]:
            raise Rejected("sample-changed-after-freeze", dept=dept)
        seen = {ref_key(r["ref"]) for r in in_window if r["dept"] == dept}
        elsewhere = {ref_key(r["ref"]): r["dept"] for r in in_window if r["dept"] != dept}
        found = sorted(set(sample["refs"]) & seen)
        missing = sorted(set(sample["refs"]) - seen)
        missing_total += len(missing)
        departments[dept] = {"sampled": len(sample["refs"]), "found": found, "missing": missing,
                             "filed_elsewhere": {ref: elsewhere[ref] for ref in missing if ref in elsewhere}}
    latest = max((r["published_on"] for r in in_window), default=None)
    return {"window": window["id"], "statewide": {"records": len(in_window), "latest": latest},
            "departments": departments, "missing_total": missing_total}


# ---------------------------------------------------------------- B24.07
def _quantity(raw, ref, row):
    try:
        return str(Decimal(fold_digits(raw).replace(",", "").strip()))
    except InvalidOperation:
        raise Rejected("row-quantity-unreadable", ref=ref, row=row) from None


def read_water_schedule(doc):
    """B24.07 Keep scheme locality, quantity and unit per schedule row; the engineer's office stays on the contact."""
    rows = []
    for number, row in enumerate(doc["schedule"], 1):
        if not (row.get("locality") or "").strip():
            raise Rejected("row-locality-missing", ref=doc["ref"], row=number)
        if not (row.get("unit") or "").strip():
            raise Rejected("row-unit-missing", ref=doc["ref"], row=number)
        rows.append({"row": number, "item": row["item"], "locality": row["locality"].strip(),
                     "quantity": _quantity(row["qty"], doc["ref"], number), "unit": row["unit"].strip()})
    return {"ref": ref_key(doc["ref"]), "scheme": doc["scheme"], "rows": rows, "rows_digest": digest(rows),
            "localities": sorted({r["locality"] for r in rows}),
            "contact": {"office": doc["contact"]["office"], "town": doc["contact"]["town"]}}


# ---------------------------------------------------------------- B24.08
def read_equipment_buyer(invitation, registry):
    """B24.08 The issuing corporation is the buyer; its supervising department is a parent link, never the buyer."""
    issuers = [s for s in invitation["signatures"] if s["role"] == "issuer"]
    if len(issuers) != 1:
        raise Rejected("issuer-signature-unresolved", ref=invitation["ref"], issuers=len(issuers))
    buyer_id = issuers[0]["org_id"]
    if buyer_id not in registry:
        raise Rejected("issuer-not-in-registry", ref=invitation["ref"], org=buyer_id)
    buyer = registry[buyer_id]
    return {"ref": ref_key(invitation["ref"]), "buyer": buyer_id, "buyer_kind": buyer["kind"],
            "parent_link": {"org": buyer["supervising"], "relation": "supervised-by"} if buyer.get("supervising")
            else None,
            "endorsements": sorted(s["org_id"] for s in invitation["signatures"] if s["role"] != "issuer"),
            "category": invitation["category"]}


# ---------------------------------------------------------------- B24.09
def merge_board_copies(posts, signatories):
    """B24.09 Join board posts on signing office, reference and issue year; titles never join or split them."""
    merged = {}
    for post in posts:
        office = post["signatory_office"]
        if office not in signatories:
            raise Rejected("signatory-office-unknown", post=post["url"], office=office)
        key = scoped_key("B24-ODINV", office, ref_key(post["ref"]), post["issue_year"])
        item = merged.setdefault(key, {"key": key, "ref": ref_key(post["ref"]), "issue_year": post["issue_year"],
                                       "signatory_office": office, "buyer": signatories[office],
                                       "titles": [], "sources": []})
        item["titles"] = sorted(set(item["titles"]) | {post["title"]})
        item["sources"] = sorted(item["sources"] + [{"board": post["board"], "url": post["url"]}],
                                 key=lambda s: (s["board"], s["url"]))
    return sorted(merged.values(), key=lambda i: (i["ref"], i["issue_year"], i["signatory_office"]))


# ---------------------------------------------------------------- B24.10
def transcribe_annexure(annexure):
    """B24.10 Read the Odia annexure's dated clause; keep the source glyphs and require page evidence."""
    if not annexure.get("page"):
        raise Rejected("page-evidence-missing", annexure=annexure["id"])
    return {"annexure": annexure["id"], "field": annexure["field"], "value": printed_date(annexure["clause_date"]),
            "source_glyphs": annexure["clause_date"], "scripts": digit_scripts(annexure["clause_date"]),
            "takes_effect": printed_date(annexure["issued_on"]), "page": annexure["page"],
            "language": annexure["language"]}


def open_record(listing):
    """B24.10 Start a notice record from its first listing observation; the original values are frozen."""
    return {"ref": ref_key(listing["ref"]), "original": dict(listing["fields"]), "current": dict(listing["fields"]),
            "revisions": [], "observations": [listing["id"]], "stale_listings": []}


def apply_revision(record, clause):
    """B24.10 Append a dated revision linked to the earlier value; reapplying the same annexure adds nothing."""
    record = deepcopy(record)
    if any(r["source"] == clause["annexure"] for r in record["revisions"]):
        return record
    field = clause["field"]
    prior = [r for r in record["revisions"] if r["field"] == field]
    record["revisions"].append({"seq": len(record["revisions"]) + 1, "field": field,
                                "from": record["current"][field], "to": clause["value"],
                                "links_to": prior[-1]["seq"] if prior else "listing:" + record["observations"][0],
                                "source": clause["annexure"], "page": clause["page"],
                                "source_glyphs": clause["source_glyphs"], "takes_effect": clause["takes_effect"]})
    record["current"][field] = clause["value"]
    return record


def observe_listing(record, listing):
    """B24.10 A listing never rolls a revised field back, whenever it was seen; a differing value is logged stale."""
    record = deepcopy(record)
    if listing["id"] in record["observations"]:
        return record
    record["observations"].append(listing["id"])
    for field, value in sorted(listing["fields"].items()):
        revised = [r for r in record["revisions"] if r["field"] == field]
        if revised and value != record["current"][field]:
            latest = max(r["takes_effect"] for r in revised)
            record["stale_listings"].append({"listing": listing["id"], "field": field, "shows": value,
                                             "kept": record["current"][field], "revision": revised[-1]["seq"],
                                             "reason": "observed-before-revision" if listing["observed_on"] < latest
                                             else "observed-after-revision"})
        elif not revised and value != record["current"][field]:
            record["revisions"].append({"seq": len(record["revisions"]) + 1, "field": field,
                                        "from": record["current"][field], "to": value,
                                        "links_to": "listing:" + record["observations"][0],
                                        "source": "listing:" + listing["id"], "page": None, "source_glyphs": value,
                                        "takes_effect": listing["observed_on"]})
            record["current"][field] = value
    return record


# ---------------------------------------------------------------- B24-2
def group_check(listings, annexure, samples, portal, window):
    """B24-2 Carry an Odia annexure's effective date through the record and keep coverage judged per department."""
    record = open_record(listings[0])
    record = apply_revision(record, transcribe_annexure(annexure))
    for listing in listings[1:]:
        record = observe_listing(record, listing)
    coverage = compare_samples(freeze_samples(samples), portal, window)
    return {"ref": record["ref"], "effective_date": record["current"]["effective_date"],
            "original_effective_date": record["original"]["effective_date"],
            "revisions": [(r["seq"], r["from"], r["to"], r["source"]) for r in record["revisions"]],
            "stale_listings": [s["listing"] for s in record["stale_listings"]],
            "annexure_glyphs": record["revisions"][0]["source_glyphs"],
            "missing_total": coverage["missing_total"], "statewide_records": coverage["statewide"]["records"]}
