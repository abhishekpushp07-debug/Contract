"""B21 group 4 (Uttarakhand): buyer roster, bridge sites, reservoir boards, district copies and amendment IDs."""
import re
from datetime import date

from v3.b21.common import Rejected, ref_key, scoped_key


def buyer_roster(roster, portal_directory):
    """B21.16 Left join the department roster to verified portal office IDs; unmatched buyers queue by department."""
    portal = {}
    for entry in portal_directory:
        if entry.get("verified") is True:
            portal[entry["office_id"]] = entry
    rows, queue = [], {}
    for dept in roster:
        for office in dept["offices"]:
            hit = portal.get(office)
            if hit and hit["dept"] != dept["dept"]:
                raise Rejected("department-conflict", office=office, roster=dept["dept"], portal=hit["dept"])
            status = "portal-verified" if hit else "unmatched-portal"
            rows.append({"dept": dept["dept"], "office": office, "status": status})
            if not hit:
                queue.setdefault(dept["dept"], []).append(office)
    departments = sorted({d["dept"] for d in roster})
    on_portal = sorted({r["dept"] for r in rows if r["status"] == "portal-verified"})
    return {"departments": departments, "rows": rows, "matched": sum(r["status"] == "portal-verified" for r in rows),
            "queue": queue, "absent_from_portal": [d for d in departments if d not in on_portal]}


SITE = re.compile(r"^Site:.*\bDistrict (?P<district>[A-Z][a-z]+)\b")


def bridge_district(project, districts, named_bridges):
    """B21.17 A district needs a schedule line locating the bridge; the name only lists candidates for review."""
    sites = []
    for line in project["schedule"]:
        m = SITE.match(line["text"])
        if m:
            code = districts.get(m["district"])
            if code is None:
                raise Rejected("unknown-district", project=project["id"], name=m["district"])
            sites.append({"district": code, "page": line["page"], "text": line["text"]})
    if len({s["district"] for s in sites}) > 1:
        raise Rejected("conflicting-site-clauses", project=project["id"], districts=sorted({s["district"] for s in sites}))
    title_words = " %s " % " ".join(re.findall(r"\w+", project["name"].casefold()))
    candidates = set(named_bridges.get(project["bridge_name"], ()))
    candidates |= {code for name, code in districts.items() if " %s " % name.casefold() in title_words}
    site = sites[0] if sites else None
    return {"project": project["id"], "bridge_name": project["bridge_name"],
            "district": site["district"] if site else None,
            "status": "resolved-by-schedule" if site else "unresolved-no-site-evidence",
            "citation": {"page": site["page"], "text": site["text"]} if site else None,
            "name_candidates": sorted(candidates)}


def board_contracts(notices):
    """B21.18 Contract numbers are scoped to the issuing board; reservoir and service are separate attributes."""
    contracts = {}
    for n in notices:
        if not n.get("board"):
            raise Rejected("unscoped-number", notice=n["id"])
        k = scoped_key("b21-contract", n["board"], ref_key(n["number"]))
        row = {"key": k, "board": n["board"], "number": n["number"], "reservoir": n["reservoir"],
               "service": n["service"], "notices": [n["id"]]}
        if k in contracts:
            prior = contracts[k]
            if (prior["reservoir"], prior["service"]) != (row["reservoir"], row["service"]):
                raise Rejected("number-conflict-within-board", board=n["board"], number=n["number"])
            prior["notices"] = sorted(set(prior["notices"]) | {n["id"]})
            continue
        contracts[k] = row
    rows = sorted(contracts.values(), key=lambda r: (r["board"], r["number"]))
    by_reservoir, numbers = {}, {}
    for r in rows:
        by_reservoir.setdefault(r["reservoir"], []).append(r["board"])
        numbers.setdefault(ref_key(r["number"]), []).append(r["board"])
    return {"contracts": rows, "count": len(rows), "by_reservoir": by_reservoir,
            "shared_numbers": {k: v for k, v in sorted(numbers.items()) if len(v) > 1}}


def district_copies(uploads):
    """B21.19 Reference and issue date come from the municipal enclosure; each district upload is its own event."""
    invitations, events = {}, []
    for u in uploads:
        enc = u["enclosure"]
        if not enc.get("ref") or not enc.get("issued_on"):
            raise Rejected("enclosure-without-reference", upload=u["id"])
        if date.fromisoformat(u["uploaded_on"]) < date.fromisoformat(enc["issued_on"]):
            raise Rejected("upload-before-issue", upload=u["id"])
        k = (enc["issuer"], ref_key(enc["ref"]))
        inv = {"issuer": enc["issuer"], "ref": enc["ref"], "issued_on": enc["issued_on"]}
        if invitations.setdefault(k, inv) != inv:
            raise Rejected("enclosure-conflict", upload=u["id"], ref=enc["ref"])
        events.append({"upload": u["id"], "kind": "district-upload", "ref": enc["ref"], "host_owner": u["host_owner"],
                       "url": u["url"], "uploaded_on": u["uploaded_on"]})
    return {"invitations": [invitations[k] for k in sorted(invitations)], "events": events}


TENDER_ID = re.compile(r"\b(\d{4}_[A-Z]+_\d+_\d+)\b")


def amendment_match(amendment, candidates):
    """B21.20 Compare the full cited tender number before any title; a conflicting number stays unmatched."""
    cited = TENDER_ID.findall(amendment["body"])
    if len(set(cited)) != 1:
        raise Rejected("cited-tender-id-not-single", amendment=amendment["id"], found=sorted(set(cited)))
    exact = [c["tender_id"] for c in candidates if c["tender_id"] == cited[0]]
    same_title = sorted(c["tender_id"] for c in candidates
                        if " ".join(c["title"].casefold().split()) == " ".join(amendment["title"].casefold().split()))
    return {"amendment": amendment["id"], "cited": cited[0], "match": exact[0] if exact else None,
            "status": "matched-by-tender-id" if exact else "unmatched-tender-id-conflict",
            "title_only_candidates": [t for t in same_title if t not in exact]}
