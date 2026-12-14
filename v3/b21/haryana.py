"""B21 group 2 (Haryana): bounded searches, urban authorities, ward mandates, state joins and lot extensions."""
import re

from v3.b21.common import Rejected, named, ref_key, scoped_key


def register_search(log):
    """B21.06 Zero is empty only with a positive empty indicator; a missing page makes the search interrupted."""
    declared = -(-log["total"] // log["page_size"]) if log.get("total") is not None else None
    done = [p["page"] for p in log["pages"]]
    if done != list(range(1, len(done) + 1)):
        raise Rejected("pages-out-of-order", search=log["search_id"], pages=done)
    last = done[-1] if done else 0
    read = sum(p["rows"] for p in log["pages"])
    if declared is None or last < declared:
        outcome = "interrupted"
    elif log["total"] == 0:
        outcome = "verified-empty" if log.get("empty_indicator") else "unconfirmed-zero"
    elif read != log["total"]:
        raise Rejected("row-count-mismatch", search=log["search_id"], total=log["total"], read=read)
    else:
        outcome = "complete"
    return {"search": log["search_id"], "query": log["query"], "total": log.get("total"),
            "declared_pages": declared, "last_completed_page": last, "rows_read": read, "outcome": outcome,
            "is_empty": outcome == "verified-empty"}


def urban_notice(notice, registry, cities):
    """B21.07 Issuing authority from the inviting officer's title; the city in the title is a location field only."""
    found = named(notice["inviting_officer"], registry)
    if len(found) != 1:
        raise Rejected("officer-title-unresolved", notice=notice["id"], found=found)
    words = " %s " % " ".join(re.findall(r"\w+", notice["title"].casefold()))
    places = sorted({code for name, code in cities.items() if " %s " % name.casefold() in words})
    return {"notice": notice["id"], "authority": found[0], "authority_kind": registry[found[0]]["kind"],
            "location": {"city": places[0] if len(places) == 1 else None, "candidates": places}}


def purchasing_offices(mandates, area_links):
    """B21.08 One purchasing office per mandate record; wards relate offices but never merge them."""
    offices = {}
    for m in mandates:
        oid = scoped_key("b21-office", m["body"], m["office"])
        row = offices.setdefault(oid, {"office_id": oid, "body": m["body"], "office": m["office"],
                                       "mandate": m["mandate"], "mandate_ids": [], "wards": []})
        if row["mandate"] != m["mandate"]:
            raise Rejected("mandate-conflict", office=m["office"], mandate=m["mandate_id"])
        row["mandate_ids"].append(m["mandate_id"])
    by_mandate = {mid: oid for oid, row in offices.items() for mid in row["mandate_ids"]}
    wards = {}
    for link in area_links:
        oid = by_mandate.get(link["mandate_id"])
        if oid is None:
            raise Rejected("unknown-mandate", mandate=link["mandate_id"])
        offices[oid]["wards"] = sorted(set(offices[oid]["wards"]) | {link["ward"]})
        wards[link["ward"]] = sorted(set(wards.get(link["ward"], [])) | {oid})
    rows = sorted(offices.values(), key=lambda r: (r["body"], r["office"]))
    return {"offices": rows, "count": len(rows), "wards": wards,
            "mandates": {r["body"]: r["mandate"] for r in rows}}


def reconcile_posting(state_rows, municipal_rows):
    """B21.09 Join on buyer, invitation number and year; the matched bid keeps each dated publication record."""
    bids = {}
    for row in list(municipal_rows) + list(state_rows):
        if not row.get("year") or not row.get("posted_on"):
            raise Rejected("undated-row", url=row["url"])
        k = (row["buyer"], ref_key(row["invitation"]), int(row["year"]))
        pubs = bids.setdefault(k, [])
        pub = {"source": row["source"], "url": row["url"], "posted_on": row["posted_on"]}
        if pub not in pubs:
            pubs.append(pub)
    out = [{"buyer": k[0], "invitation": k[1], "year": k[2],
            "publications": sorted(v, key=lambda p: (p["source"], p["url"]))} for k, v in sorted(bids.items())]
    return {"bids": out, "count": len(out),
            "cross_listed": [b["invitation"] for b in out if len({p["source"] for p in b["publications"]}) > 1]}


LOTS = re.compile(r"^(?:all lots|lots? (?P<list>[\d ,\-]+))$", re.I)


def expand_lots(text, known):
    """B21 Expand a correction's lot text ('Lot 2', 'Lots 1, 3', 'Lots 1-3', 'All lots') to known lot keys."""
    m = LOTS.match(text.strip())
    if m is None:
        raise Rejected("unreadable-lot-list", text=text)
    if m["list"] is None:
        return sorted(known)
    out = set()
    for part in (p.strip() for p in m["list"].split(",") if p.strip()):
        lo, _, hi = part.partition("-")
        out.update(str(n) for n in range(int(lo), int(hi or lo) + 1))
    unknown = sorted(out - set(known))
    if unknown:
        raise Rejected("unknown-lot", lots=unknown)
    return sorted(out)


def lot_extension(invitation, corrections):
    """B21.10 Apply a closing change only to lots whose tender and lot keys match; other lots keep their times."""
    lots = {k: {"closing": v["closing"], "history": []} for k, v in invitation["lots"].items()}
    applied, ignored = [], []
    for c in corrections:
        if c["tender"] != invitation["tender"]:
            ignored.append(c["id"])
            continue
        for lot in expand_lots(c["lots"], lots):
            lots[lot]["history"].append({"correction": c["id"], "prior": lots[lot]["closing"], "new": c["new_closing"]})
            lots[lot]["closing"] = c["new_closing"]
        applied.append(c["id"])
    return {"tender": invitation["tender"], "lots": lots, "applied": applied, "ignored": ignored,
            "changed_lots": sorted(k for k, v in lots.items() if v["history"])}
