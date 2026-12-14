"""B13 group 5 controls: empty index against homepage, ad geography, buyer aliases, sector coverage and unmatched rows."""
from v3.b13.common import Rejected, after_days, fold, ref

FOLLOW_UP_DAYS = 14


def reconcile_index(current, archive, homepage):
    """B13.21 Match homepage EOIs to the current and archive indexes; any unmatched visible EOI queues a portal check."""
    current_refs = {ref(r["ref"]) for r in current["rows"]}
    archive_refs = {ref(r["ref"]) for r in archive}
    matched, queue = {}, []
    for link in sorted(homepage, key=lambda r: r["id"]):
        if link["kind"] != "eoi":
            continue
        key = ref(link["ref"]) if link["ref"] else None
        where = "current" if key in current_refs else "archive" if key in archive_refs else None
        if where:
            matched[link["id"]] = where
        else:
            queue.append({"id": link["id"], "ref": key, "title": link["title"], "action": "portal-check",
                          "reason": "homepage-eoi-not-indexed" if key else "homepage-eoi-without-reference"})
    count = len(current["rows"])
    state = "reconcile" if queue else "empty-consistent" if count == 0 else "consistent"
    return {"current_count": count, "matched": matched, "queue": queue, "state": state}


def _district_index(districts):
    index = {}
    for row in districts["districts"]:
        for name in (row["en"], row["hi"]):
            index[fold(name)] = row["code"]
    return index


def district_id(label, districts):
    """B13.22 Return a dated UP district code or refuse the label as a district identifier."""
    code = _district_index(districts).get(fold(label))
    if code is None:
        raise Rejected("not-a-up-district", label=label, edition=districts["edition"])
    return code


def ad_geography(ads, districts):
    """B13.22 Keep matching territories as UP district codes and every other label as an advertising location only."""
    index = _district_index(districts)
    out = {}
    for ad in sorted(ads, key=lambda a: a["id"]):
        out[ad["id"]] = [{"label": label, "district": index.get(fold(label)),
                          "kind": "up-district" if fold(label) in index else "advertising-location"}
                         for label in ad["territories"]]
    return {"edition": districts["edition"], "date": districts["date"], "ads": out}


def link_aliases(variants, records):
    """B13.23 Link buyer label variants through their office and an official department record; raw labels are kept."""
    owners = {}
    for dept in records["departments"]:
        for office in dept["offices"]:
            owners.setdefault(office, []).append(dept["id"])
    rows, departments = {}, {}
    for variant in sorted(variants, key=lambda v: v["id"]):
        hits = owners.get(variant["office"], []) if variant["office"] else []
        reason = None if len(hits) == 1 else "no-office" if not variant["office"] else (
            "office-not-in-record" if not hits else "ambiguous-office")
        rows[variant["id"]] = {"source": variant["source"], "label_en": variant["label_en"],
                               "label_hi": variant["label_hi"], "office": variant["office"],
                               "dept": None if reason else hits[0], "state": reason or "linked",
                               "evidence": None if reason else {"office": variant["office"],
                                                                "record": records["edition"], "date": records["date"]}}
        if not reason:
            dept = departments.setdefault(hits[0], {"variants": [], "labels": [], "offices": []})
            dept["variants"].append(variant["id"])
            dept["labels"] += [x for x in (variant["label_en"], variant["label_hi"]) if x and x not in dept["labels"]]
            if variant["office"] not in dept["offices"]:
                dept["offices"].append(variant["office"])
    return {"variants": rows, "departments": departments}


SECTORS = ("energy", "irrigation", "health", "rural-development")


def sector_coverage(checklist, channels, exceptions):
    """B13.24 Each checklist office needs a verified buyer and tested route, or a dated unresolved exception."""
    dated = {e["office"]: e for e in exceptions if e.get("dated")}
    sectors = {s: {"covered": [], "exception": [], "violation": []} for s in SECTORS}
    violations = []
    for office in sorted(checklist["offices"], key=lambda o: o["id"]):
        if office["sector"] not in sectors:
            raise Rejected("unknown-sector", office=office["id"], sector=office["sector"])
        channel = channels.get(office["id"])
        if channel and channel["buyer"] == "verified" and channel["route"] and channel["tested_on"]:
            sectors[office["sector"]]["covered"].append(office["id"])
        elif office["id"] in dated:
            sectors[office["sector"]]["exception"].append(office["id"])
        else:
            sectors[office["sector"]]["violation"].append(office["id"])
            violations.append({"office": office["id"], "sector": office["sector"],
                               "reason": "no-tested-route-or-dated-exception"})
    for sector, cell in sectors.items():
        if not any(cell.values()):
            violations.append({"office": None, "sector": sector, "reason": "sector-missing"})
    return {"order": checklist["order"], "order_date": checklist["order_date"], "sectors": sectors,
            "violations": violations, "complete": not violations}


def unmatched_report(inventory, classes, crosswalk, portal_rows, as_of):
    """B13.25 List unmatched rows per source, count verified department IDs once and date every follow-up."""
    due = after_days(as_of, FOLLOW_UP_DAYS)
    unmatched = {
        "UP01": [{"row": g["portfolio"] or g["category"], "reason": g["reason"]} for g in inventory["gaps"]]
        + [{"row": d, "reason": "department-without-reconciled-portfolio"} for d in inventory["unassigned"]],
        "UP02": [{"row": k, "reason": r.get("reason", "unresolved")}
                 for k, r in sorted(classes["rows"].items(), key=lambda kv: int(kv[0])) if r["status"] == "unresolved"],
        "UP03": [{"row": c, "reason": "pending-documentary"} for c in crosswalk["pending"]],
        "portal": [{"row": p["org"], "reason": "no-department-record"} for p in portal_rows if not p["dept"]]}
    for rows in unmatched.values():
        for row in rows:
            row["follow_up"] = due
    verified = set(inventory["departments"])
    verified |= {r["parent"] for r in classes["rows"].values() if r["status"] == "verified"}
    verified |= {r["dept"] for r in crosswalk["grants"].values() if r["status"] == "verified"}
    verified |= {p["dept"] for p in portal_rows if p["dept"]}
    return {"unmatched": unmatched, "department_ids": sorted(verified), "department_count": len(verified),
            "source_rows": {"UP01": sum(len(c["portfolios"]) for c in inventory["categories"].values()),
                            "UP02": len(classes["rows"]), "UP03": len(crosswalk["grants"]), "portal": len(portal_rows)},
            "generic_labels": sorted((k for k, r in classes["rows"].items() if r["status"] == "generic"), key=int),
            "follow_ups": sum(len(v) for v in unmatched.values())}


def authority_index_check(channels, authority, index, as_of):
    """B13-5 Read an authority's homepage channel with its tender index; zero rows count as empty only when both agree."""
    row = channels["authorities"][authority]
    if row["homepage"] is None:
        state = "unverified-empty" if index["current_count"] == 0 else "index-only"
    else:
        state = index["state"]
    return {"authority": authority, "homepage": row["homepage"], "archive": row["archive"],
            "index_count": index["current_count"], "state": state,
            "follow_ups": [{"ref": q["ref"], "action": q["action"], "due": after_days(as_of, FOLLOW_UP_DAYS)}
                           for q in index["queue"]] if row["homepage"] else
            [{"ref": None, "action": "homepage-recheck", "due": after_days(as_of, FOLLOW_UP_DAYS)}]}
