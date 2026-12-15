"""B08 group 5 controls: urban and other infrastructure (metro issuers, warehousing, second issuer, channels, gaps)."""
import re

import buyers  # reuse the edition-scoped legal buyer and office resolver

from v3.b08.common import Rejected, comparison, digest

CENTRAL = re.compile(r"Government of India|Ministry of|central", re.I)


def metro_issuers(rfps, edition, signatures):
    """B08.21 The transit issuer is resolved from the RFP signature; funding bodies sit only on the financing record."""
    obs = []
    for r in rfps:
        row = {"id": r["id"], "printed_name": r.get("signature") or r["package"], "source": "rfp"}
        office = signatures.get(comparison(r["signature"])) if r.get("signature") else None
        if office:
            row["office_id"] = office
        obs.append(row)
    decided = {d["observation"]["id"]: d for d in buyers.evaluate(dict(edition, observations=obs))["results"]}
    out = {}
    for r in rfps:
        d = decided[r["id"]]
        out[r["id"]] = {"package": r["package"], "issuer": d["buyer_id"], "issuer_status": d["status"],
                        "financing": [dict(f) for f in r["financing"]],
                        "central_funding": any(CENTRAL.search(f["body"]) for f in r["financing"])}
    return out


LINES = {"procurer": re.compile(r"^Procuring entity\s*:\s*(.+)$", re.M),
         "depot": re.compile(r"^Depot\s*:\s*(.+)$", re.M),
         "operator": re.compile(r"^Handling and transport contractor\s*:\s*(.+?), from (\d{2})\.(\d{2})\.(\d{4})$", re.M)}


def handling_roles(versions, registry):
    """B08.22 Buyer, depot and handling operator are separate roles; replacing the operator leaves the other two."""
    history, fixed = [], None
    for v in versions:
        found = {k: rx.search(v["schedule"]) for k, rx in LINES.items()}
        if not found["procurer"]:
            raise Rejected("procurer-missing", version=v["id"])
        procurer = registry.get(comparison(found["procurer"].group(1)))
        if procurer is None:
            raise Rejected("unregistered-procurer", printed=found["procurer"].group(1))
        op = found["operator"]
        if op and comparison(op.group(1)) == comparison(found["procurer"].group(1)):
            raise Rejected("role-collision", version=v["id"])
        roles = (procurer, found["depot"].group(1).strip() if found["depot"] else None)
        if fixed and roles != fixed:
            raise Rejected("buyer-or-depot-changed", version=v["id"])
        fixed = roles
        if op:
            history.append({"operator": op.group(1).strip(), "from": "%s-%s-%s" % (op.group(4), op.group(3),
                                                                                  op.group(2)), "version": v["id"]})
    return {"procurer": fixed[0], "depot": fixed[1], "operator": history[-1]["operator"] if history else None,
            "operator_history": history}


NEEDED = ("notice_date", "reference", "issuing_clause", "url")


def accept_second_example(first, candidate, hosts):
    """B08.23 A second transport example needs a distinct issuer and its own traceable official invitation."""
    if candidate.get("body_sha256") == first["body_sha256"] or \
            comparison(candidate.get("reference", "")) == comparison(first["reference"]):
        raise Rejected("mirror-of-first", brand=candidate.get("brand"), reference=candidate.get("reference"))
    if candidate["issuer"] == first["issuer"]:
        raise Rejected("same-issuer", issuer=candidate["issuer"])
    missing = [f for f in NEEDED if not candidate.get(f)]
    if missing:
        raise Rejected("incomplete-example", missing=missing)
    host = re.match(r"https://([^/]+)/", candidate["url"]).group(1)
    if host not in hosts.get(candidate["issuer"], []):
        raise Rejected("not-official-host", issuer=candidate["issuer"], host=host)
    return {"accepted": True, "issuer": candidate["issuer"], "reference": candidate["reference"],
            "trace": {"host": host, "url": candidate["url"], "notice_date": candidate["notice_date"],
                      "clause": candidate["issuing_clause"]}, "first_issuer": first["issuer"]}


def _carries(row, rev):
    """B08.24 A portal row carries an agency revision when it names the same rev label or the same clause digest."""
    named = bool(row.get("rev")) and comparison(row["rev"]) == comparison(rev["rev"])
    return named or row.get("clauses_sha256") == digest(rev["clauses"])


def compare_channels(agency_revisions, portal_revisions):
    """B08.24 Each agency board revision is classified and checked against later bidding-portal rows of its package."""
    out = {}
    groups = {}
    for r in sorted(agency_revisions, key=lambda r: (r["agency"], r["package"], r["date"])):
        groups.setdefault("%s/%s" % (r["agency"], r["package"]), []).append(r)
    for key, revs in groups.items():
        rows = []
        for before, after in zip(revs, revs[1:]):
            clauses = sorted(c for c in set(before["clauses"]) | set(after["clauses"])
                             if digest(before["clauses"].get(c)) != digest(after["clauses"].get(c)))
            moved = before["deadline"] != after["deadline"]
            kind = "deadline+clause" if moved and clauses else "deadline-only" if moved else \
                "clause-only" if clauses else "no-change"
            later = [p for p in portal_revisions if p["package"] == after["package"] and p["date"] >= after["date"]]
            if moved:
                portal = "mirrored" if any(p["deadline"] == after["deadline"] for p in later) else "portal-lagging"
            else:
                portal = "mirrored" if any(_carries(p, after) for p in later) else "agency-only"
            rows.append({"rev": after["rev"], "date": after["date"], "kind": kind, "changed_clauses": clauses,
                         "deadline": after["deadline"], "portal": portal})
        out[key] = rows
    return out


def gap_list(roster, routes):
    """B08.25 Left join the dated unit roster to verified routes; a unit never inherits its region's coverage."""
    rostered = {u["id"] for u in roster["units"]}
    verified = {r["unit"] for r in routes if r.get("link") and r.get("verified_on")}
    gaps = [{"unit": u["id"], "kind": u["kind"], "region": u["region"], "corridors": u["corridors"],
             "packages": u["packages"], "reason": "no-verified-route"}
            for u in roster["units"] if u["id"] not in verified]
    return {"edition": roster["edition"], "covered": sorted(rostered & verified), "gaps": gaps,
            "unrostered_routes": sorted(verified - rostered)}


def buyer_view(rfps, edition, signatures, versions, registry):
    """B08-5 Co-funded transit and handling contracts keep the issuer named in the contract as buyer."""
    metro = metro_issuers(rfps, edition, signatures)
    handling = handling_roles(versions, registry)
    names = {b["id"]: comparison(b["name"]) for b in edition["legal_buyers"]}
    funders = sorted({comparison(f["body"]) for r in rfps for f in r["financing"]})
    rows = {rid: {"buyer": m["issuer"], "status": m["issuer_status"], "central_funding": m["central_funding"]}
            for rid, m in metro.items()}
    rows["handling"] = {"buyer": handling["procurer"], "status": "resolved", "central_funding": False}
    return {"packages": rows, "funders": funders, "operator": handling["operator"],
            "funder_as_buyer": sorted(rid for rid, r in rows.items() if names.get(r["buyer"]) in funders),
            "central_funded": sorted(rid for rid, m in metro.items() if m["central_funding"])}
