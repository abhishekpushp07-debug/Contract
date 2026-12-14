"""B08 group 4 controls: air and water transport (airport boards, airport notice, ports, waterways, shipping)."""
import re

from rights import evaluate  # reuse the dated, per-action permission engine

from v3.b08.common import Rejected, comparison, scoped_key


def _words(title):
    return set(re.findall(r"[a-z0-9/]+", title.lower())) - {"of", "at", "the", "and", "synthetic"}


def board_accountability(registry, boards):
    """B08.16 Each dated board record is accountable to its own board's legal issuer; similar titles never merge."""
    per, flat = {}, []
    for b in boards:
        if b["issuer"] not in registry:
            raise Rejected("unregistered-issuer", board=b["id"], issuer=b["issuer"])
        for r in b["records"]:
            if not r.get("date"):
                raise Rejected("undated-board-record", board=b["id"], ref=r["ref"])
            flat.append((b["issuer"], r))
        dates = sorted(r["date"] for r in b["records"])
        per[b["issuer"]] = {"board": b["id"], "host": b["host"], "records": sorted(r["ref"] for r in b["records"]),
                            "count": len(b["records"]), "last_dated": dates[-1] if dates else None}
    similar = []
    for i, (ia, ra) in enumerate(flat):
        for ib, rb in flat[i + 1:]:
            wa, wb = _words(ra["title"]), _words(rb["title"])
            if ia != ib and len(wa & wb) / len(wa | wb) >= 0.6:
                similar.append({"refs": sorted([ra["ref"], rb["ref"]]), "issuers": sorted([ia, ib]),
                                "decision": "separate-issuers"})
    return {"issuers": per, "similar_across_issuers": similar}


AIRPORT = re.compile(r"\bat ([A-Z][a-z]+) Airport\b")


def resolve_airport_notice(query, notices, terms, at):
    """B08.17 Resolve an airport name to its tender only through a permitted work description; district needs a citation."""
    resources = [{"id": n["tender_id"], "url": n["url"], "owner": n["owner"], "class": "notice"} for n in notices]
    asks = [{"id": n["tender_id"], "resource": n["tender_id"], "action": "extract", "at": at} for n in notices]
    allowed = {d["id"]: d for d in evaluate(dict(terms, resources=resources, requests=asks))["decisions"]}
    hits = []
    for n in notices:
        m = AIRPORT.search(n["work_description"])
        if m and m.group(1).lower() == query.lower():
            if allowed[n["tender_id"]]["status"] != "allow":
                raise Rejected("not-permitted", tender_id=n["tender_id"], rights=allowed[n["tender_id"]]["reason"])
            hits.append(n)
    if len(hits) != 1:
        raise Rejected("airport-not-resolved", query=query, matches=[n["tender_id"] for n in hits])
    n = hits[0]
    cited = [r for r in n["schedule"] if r.get("district") and r.get("citation")]
    return {"query": query, "tender_id": n["tender_id"], "airport": query, "permission": "allow",
            "district": cited[0]["district"] if cited else None,
            "district_basis": cited[0]["citation"] if cited else None,
            "district_status": "cited" if cited else "unattributed"}


def map_port_listings(directory, records):
    """B08.18 The authority comes from the dated directory by signatory and port code; the shared platform is the host."""
    rows = {(r["port_code"], comparison(r["signatory"])): r["authority"] for r in directory["rows"]}
    out, by = {}, {}
    for r in records:
        if r["date"] < directory["edition"]:
            authority, reason = None, "directory-after-record"
        else:
            authority = rows.get((r["port_code"], comparison(r["signatory"])))
            reason = None if authority else "signatory-code-mismatch"
        out[r["id"]] = {"authority": authority, "host": r["host"], "title": r["title"], "reason": reason,
                        "key": scoped_key("b08-port", authority or "unresolved", r["id"])}
        if authority:
            by.setdefault(authority, []).append(r["id"])
    return {"records": out, "by_authority": {a: sorted(v) for a, v in by.items()},
            "hosts": sorted({r["host"] for r in records})}


ISSUER = re.compile(r"Issued by\s*:\s*(.+?),\s*(.+)")
WATERWAY = re.compile(r"\b(NW-[0-9]+)\b")
REACH = re.compile(r"Reach from (.+?) to (.+?)\.?$", re.M)


def read_waterway_notice(notice, authorities):
    """B08.19 Authority, waterway and reach endpoints come from the scope and schedule, never the office location."""
    text = notice["text"]
    issuer = ISSUER.search(text)
    if not issuer or issuer.group(2).strip() not in authorities:
        raise Rejected("authority-missing", notice=notice["id"])
    scope = next((l for l in text.splitlines() if l.startswith("Scope:")), "")
    waterway = WATERWAY.search(scope)
    if not waterway:
        raise Rejected("waterway-missing", notice=notice["id"])
    schedule = "\n".join(l for l in text.splitlines() if l.startswith("Schedule:"))
    reach = REACH.search(schedule)
    if not reach:
        raise Rejected("reach-missing", notice=notice["id"], office=issuer.group(1).strip())
    return {"notice": notice["id"], "authority": authorities[issuer.group(2).strip()],
            "office": issuer.group(1).strip(), "waterway": waterway.group(1),
            "reach": {"from": reach.group(1).strip(), "to": reach.group(2).strip()}}


SHIPPING = re.compile(r"charter|manning|ship management|vessel hire", re.I)
PORT_WORK = re.compile(r"quay|berth|jetty|dredging|fender", re.I)


def separate_opportunities(records):
    """B08.20 Issuer, reference and scope keep shipping and port jobs apart; a shared vessel is only a linked asset."""
    out, assets = {}, {}
    for r in records:
        category = "shipping" if SHIPPING.search(r["scope"]) else "port-maintenance" if PORT_WORK.search(r["scope"]) \
            else "unclassified"
        key = scoped_key("b08-opp", r["issuer"], comparison(r["ref"]))
        if key in out:
            raise Rejected("duplicate-opportunity", ref=r["ref"])
        out[key] = {"id": r["id"], "issuer": r["issuer"], "ref": r["ref"], "category": category}
        vessel = r.get("vessel")
        if vessel:
            assets.setdefault(vessel.get("imo") or comparison(vessel["name"]), []).append(r["id"])
    return {"opportunities": {v["id"]: v for v in out.values()}, "count": len(out),
            "assets": {k: sorted(v) for k, v in assets.items()}}


def place_claims(airport_queries, notices, terms, at, waterway_notices, authorities, directory, port_records):
    """B08-4 A place name in a title, airport name, office or platform never supplies district, reach or authority."""
    out = {}
    for q in airport_queries:
        r = resolve_airport_notice(q, notices, terms, at)
        out[r["tender_id"]] = {"named_place": q, "district": r["district"], "basis": r["district_basis"]}
    for n in waterway_notices:
        r = read_waterway_notice(n, authorities)
        out[n["id"]] = {"named_place": r["office"], "reach": r["reach"], "authority": r["authority"]}
    ports = map_port_listings(directory, port_records)
    for rid, r in ports["records"].items():
        out[rid] = {"named_place": r["host"], "authority": r["authority"]}
    return out
