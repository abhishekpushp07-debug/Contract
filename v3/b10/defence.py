"""B10 group 1 controls: defence public procurement (permitted routes, MES works, cantonment services, restrictions)."""
import hashlib
import re

from rights import evaluate  # reuse the dated, per-action permission engine for route permission records

from v3.b10.common import Rejected, comparison


def sample_permitted(pages, terms, at):
    """B10.01 Only pages with an explicit current extract grant enter the defence civil sample, citing that grant."""
    resources = [{"id": p["id"], "url": p["url"], "owner": p["owner"], "class": "notice", "public": p["public"]}
                 for p in pages]
    asks = [{"id": p["id"], "resource": p["id"], "action": "extract", "at": at} for p in pages]
    decided = {d["id"]: d for d in evaluate(dict(terms, resources=resources, requests=asks))["decisions"]}
    evidence = {s["id"]: s["evidence"] for s in terms["snapshots"]}
    sample, excluded = [], {}
    for p in sorted(pages, key=lambda r: r["id"]):
        d = decided[p["id"]]
        if d["status"] == "allow":
            sample.append({"page": p["id"], "url": p["url"], "permission": {
                "snapshot": d["snapshot"], "rules": d["rules"], "evidence": evidence[d["snapshot"]], "at": at}})
        else:
            excluded[p["id"]] = d["reason"]
    return {"sample": sample, "excluded": excluded}


OFFICE = re.compile(r"^Issuing office:\s*(.+)$", re.M)
TENDER = re.compile(r"^Tender No:\s*(\S+)$", re.M)
SCOPE = re.compile(r"^(Clause \S+) Scope of work:\s*(.+)$", re.M)
BUILDING = re.compile(r"\b(repair|maintenance)\b.*\bbuildings?\b", re.I)
CIVIL = re.compile(r"\b(roads?|drains?|culverts?|boundary walls?)\b", re.I)


def read_mes_invitation(invitation, offices):
    """B10.02 The works office comes from the invitation's own header and the civil scope from its cited clause."""
    office = OFFICE.search(invitation["text"])
    if not office:
        raise Rejected("issuing-office-missing", invitation=invitation["id"])
    printed = office.group(1).strip()
    row = offices.get(comparison(printed))
    if row is None:
        raise Rejected("unregistered-works-office", invitation=invitation["id"], printed=printed)
    scope = SCOPE.search(invitation["text"])
    text = scope.group(2) if scope else ""
    scope_class = ("building-maintenance" if BUILDING.search(text) else "civil-works" if CIVIL.search(text)
                   else "undocumented")
    return {"invitation": invitation["id"], "tender_no": TENDER.search(invitation["text"]).group(1),
            "office_printed": printed, "office_id": row["id"], "parent": row["parent"],
            "scope_clause": scope.group(1) if scope else None, "scope_text": scope.group(2).strip() if scope else None,
            "scope_class": scope_class, "civil": scope_class != "undocumented"}


INVITER = re.compile(r"^Inviting authority:\s*(.+)$", re.M)
WARD = re.compile(r"^(Ward \d+):", re.M)
SCHEDULE = re.compile(r"^(Schedule \S+) - Sanitation service boundary$", re.M)


def cantonment_service(tender, boards):
    """B10.03 A sanitation tender names the inviting cantonment board, its local area and the scheduled wards."""
    inviter = INVITER.search(tender["text"])
    if not inviter:
        raise Rejected("inviting-authority-missing", tender=tender["id"])
    board = boards.get(comparison(inviter.group(1).strip()))
    if board is None:
        raise Rejected("unregistered-civic-authority", tender=tender["id"], printed=inviter.group(1).strip())
    schedule = SCHEDULE.search(tender["text"])
    wards = WARD.findall(tender["text"][schedule.end():]) if schedule else []
    if not wards:
        raise Rejected("service-boundary-missing", tender=tender["id"])
    outside = [w for w in wards if w not in board["wards"]]
    if outside:
        raise Rejected("ward-outside-local-area", tender=tender["id"], wards=outside, board=board["id"])
    return {"tender": tender["id"], "buyer": board["id"], "buyer_kind": "civic-authority",
            "local_area": board["local_area"], "service": "sanitation", "boundary": wards,
            "boundary_source": schedule.group(1)}


ORDINARY = {"building-maintenance": "works", "civil-works": "works", "cleaning": "service", "sanitation": "service"}


def filter_register(entries, sampled):
    """B10.04 A register entry counts only on a permitted page with an explicit ordinary civil category."""
    permitted = {s["page"] for s in sampled["sample"]}
    included, excluded, counts = [], {}, {"works": 0, "service": 0}
    for e in sorted(entries, key=lambda r: r["id"]):
        if e["page"] not in permitted:
            excluded[e["id"]] = "not-permitted"
        elif not e.get("category"):
            excluded[e["id"]] = "uncategorised"
        elif e["category"] not in ORDINARY:
            excluded[e["id"]] = "ambiguous-category"
        else:
            included.append(e["id"])
            counts[ORDINARY[e["category"]]] += 1
    return {"included": included, "excluded": excluded, "counts": counts}


def collect_routes(routes, access_log, fetch, extract):
    """B10.05 A restricted route logs its access gap and is never fetched or extracted; open routes are."""
    restricted = {}
    for entry in access_log:
        missing = [f for f in ("route", "restriction", "review_date", "notice") if not entry.get(f)]
        if missing:
            raise Rejected("access-entry-incomplete", route=entry.get("route"), missing=missing)
        restricted[entry["route"]] = entry
    collected, extracted, gaps = {}, {}, []
    for r in sorted(routes, key=lambda x: x["route"]):
        if r["route"] in restricted:
            e = restricted[r["route"]]
            gaps.append({"route": r["route"], "restriction": e["restriction"], "review_date": e["review_date"],
                         "notice": e["notice"], "documents_listed": len(r["documents"]), "documents_collected": 0,
                         "status": "access-gap"})
            continue
        rows, texts = [], []
        for doc in r["documents"]:
            body = fetch(r["route"], doc)
            rows.append({"doc": doc, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)})
            texts.append({"doc": doc, "text": extract(body)})
        collected[r["route"]], extracted[r["route"]] = rows, texts
    return {"collected": collected, "extracted": extracted, "gaps": gaps}


def restricted_excluded(pages, terms, at, register, invitations, offices, cantonment, boards, routes, access_log,
                        fetch, extract):
    """B10-1 Run the five controls together; restricted pages and routes reach neither ingestion nor extraction."""
    sampled = sample_permitted(pages, terms, at)
    permitted = {s["page"] for s in sampled["sample"]}
    reg = filter_register(register, sampled)
    works = [read_mes_invitation(i, offices) for i in invitations if i["page"] in permitted]
    civic = [cantonment_service(t, boards) for t in cantonment if t["page"] in permitted]
    run = collect_routes([r for r in routes if r["page"] in permitted], access_log, fetch, extract)
    blocked_pages = sorted(set(sampled["excluded"]))
    blocked_routes = sorted({g["route"] for g in run["gaps"]} | {r["route"] for r in routes
                                                                 if r["page"] not in permitted})
    leaked = sorted(set(blocked_routes) & (set(run["collected"]) | set(run["extracted"])))
    return {"sample": [s["page"] for s in sampled["sample"]], "excluded_pages": sampled["excluded"],
            "register": reg, "works": [w["office_id"] for w in works], "civic": [c["buyer"] for c in civic],
            "ingested": sorted(run["collected"]), "extracted": sorted(run["extracted"]), "gaps": run["gaps"],
            "blocked_routes": blocked_routes, "blocked_pages": blocked_pages, "leaked": leaked}
