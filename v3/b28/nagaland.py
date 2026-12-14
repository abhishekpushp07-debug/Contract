"""B28 group 3 (Nagaland): board inventory, scan review queue, office hierarchy, signatory registers, corrections."""
import re

from v3.b28.common import Rejected, day, fold, ref_key

PRINTED_REF = re.compile(r"SYN-[A-Z]+/NL/[A-Z]+(?:-[A-Z]+)?/[A-Z]+-\d{2}/\d{4}-\d{2}")


# ---------------------------------------------------------------- B28.11
def inventory_boards(boards):
    """B28.11 Every board is inventoried with page, medium and search capability; scans never drop a board."""
    rows = []
    for b in sorted(boards, key=lambda b: b["id"]):
        kinds = {i["kind"] for i in b["items"]}
        if not kinds <= {"row", "scan"}:
            raise Rejected("item-kind-unknown", board=b["id"])
        for n, item in enumerate(b["items"], 1):
            if not item.get("dated"):
                raise Rejected("item-undated", board=b["id"], item=n)
            day(item["dated"])
        medium = ("text-rows" if kinds == {"row"} else "scanned" if kinds == {"scan"} else
                  "mixed" if kinds else "empty")
        searchable = bool(b["items"]) and all(i.get("tender_no") for i in b["items"])
        rows.append({"board": b["id"], "department": b["department"], "page": b["page"], "medium": medium,
                     "searchable": searchable, "items": len(b["items"]),
                     "tender_numbers": sorted(ref_key(i["tender_no"]) for i in b["items"] if i.get("tender_no"))})
    return {"boards": rows, "count": len(rows), "searchable": [r["board"] for r in rows if r["searchable"]],
            "scan_only": [r["board"] for r in rows if r["medium"] == "scanned"]}


# ---------------------------------------------------------------- B28.12
def read_scans(scans):
    """B28.12 A permitted scan whose printed reference cannot be read goes to review with its page and page number."""
    read, queue = [], []
    for s in sorted(scans, key=lambda s: s["id"]):
        if not s.get("permitted"):
            raise Rejected("scan-not-permitted", scan=s["id"])
        text = s["printed_ref"]
        where = {"scan": s["id"], "source_page": s["source_page"], "file": s["file"], "page_no": s["page_no"]}
        if PRINTED_REF.fullmatch(text):
            read.append(dict(where, ref=ref_key(text), status="read"))
        else:
            queue.append(dict(where, ref=None, transcribed=text, status="awaiting-manual-verification"))
    return {"read": read, "review_queue": queue}


# ---------------------------------------------------------------- B28.13
def resolve_divisions(notices, hierarchy):
    """B28.13 Resolve each division by office code to its parent agency first; equal names never move a division."""
    rows, names = [], {}
    for n in sorted(notices, key=lambda n: n["id"]):
        office = hierarchy["offices"].get(n.get("office_code"))
        if office is None:
            raise Rejected("office-code-unresolved", notice=n["id"])
        agency = office["parent"]
        rows.append({"notice": n["id"], "office_code": n["office_code"], "agency": agency, "name": office["name"],
                     "printed_matches": fold(n["printed_office"]) == fold(office["name"])})
        names.setdefault(fold(office["name"]), set()).add(agency)
    by_agency = {}
    for r in rows:
        by_agency.setdefault(r["agency"], []).append(r["notice"])
    shared = [{"name": k, "agencies": sorted(v)} for k, v in sorted(names.items()) if len(v) > 1]
    return {"divisions": rows, "by_agency": by_agency, "shared_names": shared}


# ---------------------------------------------------------------- B28.14
def count_signatories(invitations, district_register, urban_register):
    """B28.14 Match each signature to the district or urban register; equal job titles never merge buyers."""
    rows, counts, titles = [], {"district": 0, "urban": 0}, {}
    buyers = {"district": set(), "urban": set()}
    for inv in sorted(invitations, key=lambda i: i["id"]):
        code = inv["signature"]["register_code"]
        tiers = [t for t, reg in (("district", district_register), ("urban", urban_register)) if code in reg]
        if len(tiers) != 1:
            raise Rejected("signature-register-ambiguous" if tiers else "signature-unregistered", invitation=inv["id"])
        tier = tiers[0]
        reg = district_register if tier == "district" else urban_register
        rows.append({"invitation": inv["id"], "tier": tier, "buyer_code": code, "buyer": reg[code]["buyer"],
                     "signed_as": inv["signature"]["designation"]})
        buyers[tier].add(code)
        titles.setdefault(fold(inv["title"]), []).append(inv["id"])
    for tier in buyers:
        counts[tier] = len(buyers[tier])
    return {"signatories": rows, "buyer_counts": counts,
            "same_title": [ids for _, ids in sorted(titles.items()) if len(ids) > 1]}


# ---------------------------------------------------------------- B28.15
def correction_history(bid, corrections):
    """B28.15 Append every permitted correction file with its link and date; a replacement never erases the earlier one."""
    current = dict(bid["clauses"])
    entries, links, skipped = [], {}, []
    for c in sorted(corrections, key=lambda c: (c["issued_on"], c["link"])):
        if not c.get("permitted"):
            skipped.append({"link": c["link"], "reason": "not-permitted"})
            continue
        if c["link"] in links:
            continue
        if day(c["issued_on"]) < day(bid["issued_on"]):
            raise Rejected("correction-predates-bid", link=c["link"])
        changed = {k: {"before": current.get(k), "after": v} for k, v in sorted(c["clauses"].items())
                   if current.get(k) != v}
        earlier = [e["link"] for e in entries if e["correction"] == c["id"]]
        entries.append({"correction": c["id"], "link": c["link"], "issued_on": c["issued_on"], "changed": changed,
                        "replaces": earlier[-1] if earlier else None})
        links[c["link"]] = c["id"]
        current.update(c["clauses"])
    return {"bid": ref_key(bid["ref"]), "entries": entries, "terms": current, "skipped": skipped}


# ---------------------------------------------------------------- B28-3
def group_check(fx):
    """B28-3 A scanned invitation without a readable reference stays inventoried, counted and attributed by office code."""
    boards = inventory_boards(fx["boards"])
    scans = read_scans(fx["scans"])
    offices = fx["hierarchy"]["offices"]
    by_id = {s["id"]: s for s in fx["scans"]}
    notices = []
    for row in sorted(scans["read"] + scans["review_queue"], key=lambda r: r["scan"]):
        office = offices.get(by_id[row["scan"]]["office_code"])
        notices.append({"scan": row["scan"], "ref": row["ref"], "status": row["status"],
                        "agency": office["parent"] if office else None, "source_page": row["source_page"]})
    return {"boards": [b["board"] for b in boards["boards"]], "scan_only": boards["scan_only"],
            "notices": notices, "notice_count": len(notices),
            "awaiting": [n["scan"] for n in notices if n["ref"] is None]}
