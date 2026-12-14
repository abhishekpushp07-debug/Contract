"""B13 group 1 controls: portfolio orders, advertising filters by ID, grant crosswalk, authority logos and office classes."""
import re

from v3.b13.common import Rejected, fold, host

CATEGORIES = ("cabinet", "independent-charge", "state")


def portfolio_inventory(portfolios, orders, departments, as_of):
    """B13.01 Map each portfolio to an effective order; any failed link or missing category leaves the inventory open."""
    summary = {c: {"portfolios": [], "reconciled": [], "gaps": []} for c in CATEGORIES}
    gaps, mapped = [], {}
    for row in sorted(portfolios, key=lambda r: r["id"]):
        if row["category"] not in summary:
            raise Rejected("unknown-category", portfolio=row["id"], category=row["category"])
        cell = summary[row["category"]]
        cell["portfolios"].append(row["id"])
        order = orders.get(row["order"])
        reason = None
        if row["link_status"] != 200:
            reason = "link-unavailable:%s" % row["link_status"]
        elif order is None:
            reason = "order-not-found"
        elif order["effective"] > as_of:
            reason = "order-not-yet-effective"
        elif not set(row["departments"]) <= set(order["departments"]):
            reason = "department-not-in-order"
        if reason:
            cell["gaps"].append(row["id"])
            gaps.append({"category": row["category"], "order_date": order["date"] if order else None,
                         "order": row["order"], "portfolio": row["id"], "reason": reason})
            continue
        cell["reconciled"].append(row["id"])
        for dept in row["departments"]:
            mapped.setdefault(dept, []).append(row["id"])
    for cat in CATEGORIES:
        if not summary[cat]["portfolios"]:
            gaps.append({"category": cat, "order_date": None, "order": None, "portfolio": None,
                         "reason": "category-missing"})
    gaps.sort(key=lambda g: (CATEGORIES.index(g["category"]), g["order_date"] or "", g["portfolio"] or ""))
    return {"categories": summary, "departments": {d: mapped[d] for d in sorted(mapped)},
            "unassigned": sorted(set(departments) - set(mapped)), "gaps": gaps,
            "open_categories": sorted({g["category"] for g in gaps}, key=CATEGORIES.index),
            "inventory": "open" if gaps else "closed"}


def capture_filters(options):
    """B13.02 Keep every nonblank option ID with its raw label; label grouping only feeds a separate duplicate report."""
    kept, blank = {}, 0
    for row in options:
        value = row["value"].strip()
        if not value:
            blank += 1
            continue
        if value in kept:
            raise Rejected("duplicate-option-id", value=value)
        kept[value] = row["label"]
    groups = {}
    for value, label in kept.items():
        groups.setdefault(fold(label), []).append(value)
    duplicates = [{"label": kept[ids[0]].strip(), "ids": sorted(ids, key=int)}
                  for _, ids in sorted(groups.items()) if len(ids) > 1]
    return {"options": kept, "count": len(kept), "labels": len(groups), "blank": blank, "duplicates": duplicates}


GRANT_CODE = re.compile(r"[0-9]{3}")


def grant_crosswalk(grants, mappings, orders, as_of):
    """B13.03 Keep three-character grant codes; a department mapping counts only with an effective allocation order."""
    rows, by_text = {}, {}
    for grant in grants:
        code = grant["code"]
        if not isinstance(code, str) or not GRANT_CODE.fullmatch(code):
            raise Rejected("grant-code-not-3-char", code=repr(code))
        if code in rows:
            raise Rejected("duplicate-grant-code", code=code)
        rows[code] = {"description": grant["description"], "dept": None, "order": None, "clause": None,
                      "claimed_dept": None, "status": "pending-documentary"}
        by_text.setdefault(fold(grant["description"]), []).append(code)
    for item in mappings:
        row = rows.get(item["grant"])
        if row is None:
            raise Rejected("unknown-grant", grant=item["grant"])
        row["claimed_dept"] = item["dept"]
        order = orders.get(item["order"]) if item["order"] else None
        if order and order["effective"] <= as_of and item["dept"] in order["departments"]:
            row.update(dept=item["dept"], order=item["order"], clause=item["clause"], status="verified")
    shared = [{"codes": sorted(codes), "description": rows[codes[0]]["description"], "resolution": "pending-documentary"}
              for _, codes in sorted(by_text.items()) if len(codes) > 1]
    return {"grants": rows, "shared_descriptions": shared,
            "verified": sorted(c for c, r in rows.items() if r["status"] == "verified"),
            "pending": sorted(c for c, r in rows.items() if r["status"] != "verified")}


def trace_logos(logos, mastheads, directory):
    """B13.04 Trace each logo through its link to the legal masthead and dated directory parent; logo text never decides."""
    out, text_groups = {}, {}
    for logo in sorted(logos, key=lambda r: r["id"]):
        text_groups.setdefault(re.sub(r"[^\w]", "", fold(logo["text"])), []).append(logo["id"])
        masthead = mastheads.get(host(logo["href"]))
        if masthead is None:
            out[logo["id"]] = {"state": "untraced", "text": logo["text"], "authority": None, "reason": "no-masthead"}
            continue
        entry = directory["entries"].get(masthead["code"])
        out[logo["id"]] = {
            "state": "traced" if entry else "no-directory-entry", "text": logo["text"], "authority": masthead["code"],
            "legal_name": masthead["legal_name"], "parent": entry["parent"] if entry else None,
            "citation": {"edition": directory["edition"], "date": directory["date"]} if entry else None}
    codes = [r["authority"] for r in out.values() if r["authority"]]
    return {"logos": out, "traced": sum(r["state"] == "traced" for r in out.values()),
            "authorities": sorted(set(codes)), "collisions": sorted({c for c in codes if codes.count(c) > 1}),
            "similar_text": [ids for _, ids in sorted(text_groups.items()) if len(ids) > 1]}


def classify_filters(captured, roster, generic):
    """B13.05 Give every advertising filter a verified roster parent, a generic class or an unresolved status."""
    by_name = {}
    for entry in roster:
        if entry["verified"]:
            by_name.setdefault(fold(entry["name"]), []).append(entry)
    rows = {}
    for value, label in captured["options"].items():
        key = fold(label)
        matches = by_name.get(key, [])
        if len(matches) == 1:
            m = matches[0]
            rows[value] = {"label": label, "status": "verified", "parent": m["parent"], "tier": m["tier"],
                           "office_id": m["office_id"], "class": None}
        elif key in generic:
            rows[value] = {"label": label, "status": "generic", "parent": None, "tier": None, "office_id": None,
                           "class": generic[key]}
        else:
            rows[value] = {"label": label, "status": "unresolved", "parent": None, "tier": None, "office_id": None,
                           "class": None, "reason": "ambiguous-roster-name" if matches else "no-roster-match"}
    counts = {s: sum(r["status"] == s for r in rows.values()) for s in ("verified", "generic", "unresolved")}
    missing = sorted(set(captured["options"]) - set(rows))
    if missing or sum(counts.values()) != captured["count"]:
        raise Rejected("filter-without-status", ids=missing)
    return {"rows": rows, "counts": counts}


def allocation_links(inventory, captured, classes, crosswalk, logos):
    """B13-1 Link ad filter IDs, grants and authorities to departments without merging repeated labels or grants."""
    depts = {d: {"portfolios": p, "ad_filters": [], "grants": [], "authorities": []}
             for d, p in inventory["departments"].items()}
    unlinked = {"ad_filters": [], "grants": [], "authorities": []}
    for value in sorted(captured["options"], key=int):
        parent = classes["rows"][value]["parent"]
        (depts[parent]["ad_filters"] if parent in depts else unlinked["ad_filters"]).append(value)
    for code in sorted(crosswalk["grants"]):
        dept = crosswalk["grants"][code]["dept"]
        (depts[dept]["grants"] if dept in depts else unlinked["grants"]).append(code)
    for row in logos["logos"].values():
        if row["state"] == "traced" and row["parent"] in depts:
            depts[row["parent"]]["authorities"].append(row["authority"])
        else:
            unlinked["authorities"].append(row["authority"])
    repeated = [{"label": d["label"], "ids": d["ids"],
                 "parents": [classes["rows"][i]["parent"] or classes["rows"][i]["status"] for i in d["ids"]]}
                for d in captured["duplicates"]]
    return {"departments": depts, "unlinked": unlinked, "repeated_labels": repeated,
            "shared_grants": crosswalk["shared_descriptions"]}
