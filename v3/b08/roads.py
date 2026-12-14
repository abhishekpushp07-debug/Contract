"""B08 group 1 controls: road authority map (MoRTH agencies, NHAI roles, NHIDCL routes, PWD owners, bid links)."""
import re

from v3.b08.common import Rejected, comparison


def _covers(period, on):
    return period["from"] <= on and (period.get("to") is None or on <= period["to"])


def map_morth(offices, agencies, delegations, notices):
    """B08.01 The signing agency stays the contracting authority; the board that lists a notice is only its publisher."""
    for d in delegations:
        if not d.get("from") or not d.get("citation"):
            raise Rejected("undated-delegation", office=d["office"], agency=d["agency"])
        if d["office"] not in offices or d["agency"] not in agencies:
            raise Rejected("unknown-party", office=d["office"], agency=d["agency"])
    out = {}
    for n in notices:
        signer = n.get("signed_by")
        authority = signer if signer in agencies or signer in offices else None
        link = [d for d in delegations if d["agency"] == authority and _covers(d, n["date"])]
        out[n["id"]] = {"contracting_authority": authority or "unknown",
                        "authority_basis": n["clause"] if authority else None,
                        "publisher": n["board"],
                        "office_link": link[0]["office"] if link else None,
                        "delegation": link[0]["citation"] if link else None}
    return out


ROLES = ("project-office", "subsidiary", "concessionaire")


def corridor_roles(offices, links, corridor, dates):
    """B08.02 Office, subsidiary and concessionaire keep separate dated roles on one corridor."""
    mine = [l for l in links if l["corridor"] == corridor]
    held = {}
    for l in mine:
        if l["role"] not in ROLES:
            raise Rejected("unknown-role", party=l["party"], role=l["role"])
        if not l.get("citation") or not l.get("from"):
            raise Rejected("undated-role", party=l["party"])
        if held.setdefault(l["party"], l["role"]) != l["role"]:
            raise Rejected("role-collision", party=l["party"], roles=sorted({held[l["party"]], l["role"]}))
        if l["role"] == "project-office" and offices.get(l["party"], {}).get("kind") not in ("PIU", "RO"):
            raise Rejected("not-an-office", party=l["party"])
        if l["role"] != "project-office" and l["party"] in offices:
            raise Rejected("office-as-external-party", party=l["party"], role=l["role"])
    conc = sorted((l for l in mine if l["role"] == "concessionaire"), key=lambda l: l["from"])
    for a, b in zip(conc, conc[1:]):
        if a.get("to") is None or a["to"] >= b["from"]:
            raise Rejected("overlapping-concession", parties=[a["party"], b["party"]])
    chain = {}
    for l in mine:
        if l["role"] == "project-office":
            node, path = l["party"], []
            while node:
                path.append(node)
                node = offices[node].get("parent")
            chain[l["party"]] = path
    on = {}
    for day in dates:
        on[day] = {r: sorted(l["party"] for l in mine if l["role"] == r and _covers(l, day)) for r in ROLES}
    history = [{"party": l["party"], "role": l["role"], "from": l["from"], "to": l.get("to")}
               for l in sorted(mine, key=lambda l: (ROLES.index(l["role"]), l["from"], l["party"]))]
    return {"corridor": corridor, "office_chain": chain, "on": on, "history": history}


EVENTS = ("invitation", "corrigendum", "result")


def agency_routes(agency, routes, instructions):
    """B08.03 An agency's invitations are watch-ready only when its own filtered correction route is cited."""
    rule = instructions.get(agency)
    out = {}
    for event in EVENTS:
        found = [r for r in routes if r["event"] == event and r.get("org_filter") == agency]
        shared = [r["id"] for r in routes if r["event"] == event and r.get("org_filter") != agency and r["reachable"]]
        row = {"route": found[0]["id"] if found else None, "shared_portal_routes": sorted(shared)}
        if not found:
            row.update(status="missing-own-route", reason="no-agency-filter")
        elif not found[0]["reachable"]:
            row.update(status="unreachable", reason="route-down")
        elif event == "corrigendum":
            if not rule or rule.get("route") != found[0]["id"]:
                row.update(status="unverified", reason="no-amendment-instruction")
            elif rule["citation"] == found[0]["listing_citation"]:
                raise Rejected("instruction-not-separate", agency=agency, route=found[0]["id"])
            else:
                row.update(status="verified", reason=None, instruction=rule["citation"])
        else:
            row.update(status="verified", reason=None)
        out[event] = row
    ready = out["invitation"]["status"] == "verified" and out["corrigendum"]["status"] == "verified"
    return {"agency": agency, "events": out, "invitations_watch_ready": ready,
            "hold": None if ready else "correction-route-missing"}


ROAD = re.compile(r"Road\s*No\.?\s*:\s*(NH|SH|MDR|ODR)[- ]?([0-9]+[A-Z]?)", re.I)
PARTY = re.compile(r"Contracting\s+party\s*:\s*(.+)", re.I)
OWNERS = {"NH": "national:MoRTH", "SH": "state", "MDR": "state", "ODR": "state"}


def read_pwd_nit(nit, buyers):
    """B08.04 The PWD contracting party is read from the NIT; road number and highway owner are project fields."""
    party = PARTY.search(nit["text"])
    if not party:
        raise Rejected("no-contracting-party", nit=nit["id"])
    printed = party.group(1).strip()
    buyer = buyers.get(comparison(printed))
    if buyer is None:
        raise Rejected("unregistered-party", nit=nit["id"], printed=printed)
    road = ROAD.search(nit["text"])
    road_class = road.group(1).upper() if road else None
    return {"nit": nit["id"], "buyer": buyer, "printed_party": printed,
            "project": {"road_number": "%s-%s" % (road_class, road.group(2)) if road else None,
                        "road_class": road_class, "highway_owner": OWNERS.get(road_class)}}


def join_bid_link(notice, target):
    """B08.05 A bid link joins only on a detail record whose issuer, package and scope match the notice."""
    if target["kind"] != "detail" or not target.get("tender_id"):
        return {"notice": notice["id"], "status": "link-unmatched", "reason": "homepage-only",
                "tender_id": None, "transaction_verified": False}
    for field in ("issuer", "package", "road", "scope"):
        if comparison(str(target.get(field))) != comparison(str(notice[field])):
            raise Rejected("%s-mismatch" % field, notice=notice["id"], tender_id=target["tender_id"],
                           expected=notice[field], found=target.get(field))
    return {"notice": notice["id"], "status": "joined", "reason": None, "tender_id": target["tender_id"],
            "transaction_verified": True}


def authority_view(ministry, pwd, bids, portal_rows, nhai, routes):
    """B08-1 Resolve each NH-numbered record's contracting authority from its own evidence, never the road prefix."""
    agencies, offices, delegations, notices = ministry
    board = map_morth(offices, agencies, delegations, notices)
    rows = {}
    for n in notices:
        rows[n["id"]] = {"road": n["road"], "authority": board[n["id"]]["contracting_authority"],
                         "basis": "signature" if board[n["id"]]["authority_basis"] else None}
    nits, registry = pwd
    for nit in nits:
        read = read_pwd_nit(nit, registry)
        rows[nit["id"]] = {"road": read["project"]["road_number"], "authority": read["buyer"], "basis": "nit-party"}
    tree, links, corridor = nhai
    chain = corridor_roles(tree, links, corridor, [])["office_chain"]
    for notice, target in bids:
        joined = join_bid_link(notice, target)
        office = notice["issuer"] if joined["transaction_verified"] else None
        top = chain[office][-1] if office in chain else None
        rows[notice["id"]] = {"road": notice["road"], "authority": office or "unknown",
                              "basis": "detail-record:%s" % joined["tender_id"] if office else None, "legal_top": top}
    for row in portal_rows:
        rows[row["id"]] = {"road": row["road"], "authority": "unknown", "basis": None}
    portal, rules = routes
    for agency in sorted({"NHIDCL", "NHAI"}):
        state = agency_routes(agency, portal, rules)
        for row in rows.values():
            if row["authority"] == "AG-" + agency:
                row["correction_route"] = state["events"]["corrigendum"]["status"]
    nh = {k: v for k, v in rows.items() if (v["road"] or "").startswith("NH-")}
    return {"records": rows, "nh_records": sorted(nh),
            "nh_authorities": sorted({v["authority"] for v in nh.values()}),
            "unknown": sorted(k for k, v in nh.items() if v["authority"] == "unknown")}
