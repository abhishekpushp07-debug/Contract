"""B08 group 2 controls: NHAI invitations (issuer signatures, chainage, corridor packages, contract models, RFP channels)."""
import re
from decimal import Decimal

import buyers  # reuse the edition-scoped legal buyer and office resolver

from v3.b08.common import Rejected, comparison, scoped_key

PORTAL_ID = re.compile(r"^(\d{4})_([A-Z]+)_(\d+)_(\d+)$")


def portal_code(portal_id):
    match = PORTAL_ID.match(portal_id)
    return match.group(2) if match else None


def attribute_issuers(nits, edition, signatures):
    """B08.06 The legal issuer comes from each NIT's signature; a shared portal prefix is stored but never used."""
    observations = []
    for n in nits:
        office = signatures.get(comparison(n["signature"])) if n.get("signature") else None
        row = {"id": n["id"], "printed_name": n.get("signature") or n["portal_id"], "source": n["source"]}
        if office:
            row["office_id"] = office
        observations.append(row)
    result = buyers.evaluate(dict(edition, observations=observations))
    decided = {r["observation"]["id"]: r for r in result["results"]}
    out = {}
    for n in nits:
        d = decided[n["id"]]
        out[n["id"]] = {"portal_id": n["portal_id"], "portal_code": portal_code(n["portal_id"]),
                        "issuer": d["buyer_id"], "office": d["office_id"], "status": d["status"],
                        "reason": d.get("reason") if d["status"] != "resolved" else None,
                        "evidence": n.get("signature") if d["status"] == "resolved" else None}
    issuers = {}
    for row in out.values():
        if row["issuer"]:
            issuers.setdefault(row["issuer"], set()).add(row["evidence"])
    codes = {}
    for nid, row in out.items():
        if row["portal_code"]:
            codes.setdefault(row["portal_code"], set()).add(row["issuer"] or "unresolved")
    shared = {c: sorted(i) for c, i in codes.items() if len(i) > 1}
    return {"nits": out, "issuers": sorted(issuers), "shared_portal_codes": shared,
            "separately_evidenced": len(issuers) > 1 and all(len(e) == 1 for e in issuers.values())
            and len({next(iter(e)) for e in issuers.values()}) == len(issuers)}


SECTION = re.compile(r"(Section\s+\w+)\s*:\s*from\s+Km\s*([0-9]+)[+.]([0-9]{3})\s+to\s+Km\s*([0-9]+)[+.]([0-9]{3})"
                     r"(?:\s*\(length\s+([0-9]+(?:\.[0-9]+)?)\s*km\))?", re.I)


def _km(whole, metres):
    return Decimal(whole) + Decimal(metres) / 1000


def read_chainage(text):
    """B08.07 Read from-km and to-km labels as ordered chainage; a quoted length is kept beside, never used for it."""
    out = {}
    for m in SECTION.finditer(text):
        start, end = _km(m.group(2), m.group(3)), _km(m.group(4), m.group(5))
        span = abs(end - start)
        quoted = Decimal(m.group(6)) if m.group(6) else None
        out[m.group(1)] = {"from_km": "%.3f" % start, "to_km": "%.3f" % end,
                           "direction": "ascending" if end >= start else "descending", "span_km": "%.3f" % span,
                           "quoted_length_km": None if quoted is None else "%.3f" % quoted,
                           "length_check": None if quoted is None else ("consistent" if quoted == span else "differs")}
    if not out:
        raise Rejected("no-chainage", text=text[:40])
    return out


PACKAGE = re.compile(r"^[A-Z]{2,4}-[0-9]{2}$")


def corridor_packages(corridors, notices):
    """B08.08 Corridors keep only cited spans; packages join on their full suffixed code, never title or date."""
    spans = {}
    for cid, c in corridors.items():
        for s in c["spans"]:
            if not s.get("citation"):
                raise Rejected("uncited-span", corridor=cid, span=s["id"])
        spans[cid] = [{"id": s["id"], "from_km": s["from_km"], "to_km": s["to_km"], "citation": s["citation"]}
                      for s in c["spans"]]
    packages = {}
    for n in notices:
        code = comparison(n["package"])
        if not PACKAGE.match(code):
            raise Rejected("package-suffix-missing", notice=n["id"], package=n["package"])
        if n.get("span") and n["span"] not in {s["id"] for s in spans[n["corridor"]]}:
            raise Rejected("span-not-evidenced", notice=n["id"], span=n["span"])
        key = scoped_key("b08-pkg", n["corridor"], code)
        row = packages.setdefault(key, {"corridor": n["corridor"], "package": code, "notices": [], "titles": [],
                                        "openings": [], "spans": []})
        row["notices"].append(n["id"])
        for field, value in (("titles", n["title"]), ("openings", n["opening"]), ("spans", n.get("span"))):
            if value and value not in row[field]:
                row[field].append(value)
    by_corridor = {cid: sorted(p["package"] for p in packages.values() if p["corridor"] == cid) for cid in corridors}
    return {"spans": spans, "packages": {p["package"]: p for p in packages.values()}, "by_corridor": by_corridor}


MODELS = [("HAM", lambda p, r: re.search(r"40\s*%", p) and re.search(r"annuit", p, re.I)),
          ("EPC", lambda p, r: re.search(r"lump[- ]sum", p, re.I) and re.search(r"design.*construct", r, re.I)),
          ("O&M", lambda p, r: re.search(r"operation and maintenance", r, re.I) and not re.search(r"construct", r, re.I)),
          ("fee-collection", lambda p, r: re.search(r"fee collection", r, re.I) and not re.search(r"construct", r, re.I))]


def classify_contracts(contracts):
    """B08.09 Each contract's model comes from its own payment and responsibility clauses; earlier models are history."""
    out = {}
    for c in sorted(contracts, key=lambda c: (c["road"], c["year"], c["id"])):
        model = next((name for name, test in MODELS if test(c["payment"], c["responsibility"])), "unknown")
        prior = [{"contract": o["contract"], "model": o["current_model"]}
                 for o in (out[k] for k in out) if o["road"] == c["road"]]
        out[c["id"]] = {"contract": c["id"], "road": c["road"], "year": c["year"], "current_model": model,
                        "project_history": prior}
    return out


AMEND = re.compile(r"amendment[^.]*?(?:published|issued|posted)[^.]*?on the ([A-Za-z]+ (?:website|portal))", re.I)
SUBMIT = re.compile(r"bids? shall be submitted[^.]*?on the ([A-Za-z]+ (?:website|portal))", re.I)


def channel_roles(rfp, clause, channels):
    """B08.10 One RFP clause assigns the amendment channel and the submission channel as separate roles."""
    text = rfp["clauses"].get(clause)
    if not text:
        raise Rejected("clause-missing", package=rfp["package"], clause=clause)
    amend, submit = AMEND.search(text), SUBMIT.search(text)
    if not amend or not submit:
        raise Rejected("clause-role-missing", clause=clause, amendment=bool(amend), submission=bool(submit))
    roles = {}
    for role, m in (("amendment", amend), ("submission", submit)):
        name = m.group(1)
        if name not in channels:
            raise Rejected("unknown-channel", role=role, channel=name)
        roles[role] = {"channel": name, "host": channels[name]}
    return {"package": rfp["package"], "issuer": rfp["issuer"], "clause": clause, **roles}


def route_checks(roles, postings):
    """B08.10 Amendment checks read the clause's amendment host; submission checks stay on the submission host."""
    pkg = roles["package"]
    amendments = sorted(p["id"] for p in postings if p["package"] == pkg and p["kind"] == "amendment"
                        and p["host"] == roles["amendment"]["host"])
    listing = [p for p in postings if p["package"] == pkg and p["kind"] == "listing"
               and p["host"] == roles["submission"]["host"]]
    elsewhere = sorted(p["id"] for p in postings if p["package"] == pkg and p["kind"] == "amendment"
                       and p["host"] != roles["amendment"]["host"])
    return {"package": pkg,
            "amendment_check": {"host": roles["amendment"]["host"], "found": amendments,
                                "status": "amended" if amendments else "no-amendment"},
            "submission_check": {"host": roles["submission"]["host"],
                                 "listing": [p["digest"] for p in listing], "status": "submission-open" if listing
                                 else "listing-missing"},
            "non_controlling_amendments": elsewhere}


def issuer_separation(nits, edition, signatures, rfps, channels, postings):
    """B08-2 Records sharing the NHAI portal code keep their own issuers and their own amendment channels."""
    attributed = attribute_issuers(nits, edition, signatures)
    rows = {}
    for nid, row in attributed["nits"].items():
        rfp = rfps.get(nid)
        checks = route_checks(channel_roles(rfp, rfp["clause"], channels), postings) if rfp else None
        rows[row["portal_id"]] = {"issuer": row["issuer"] or "unresolved", "portal_code": row["portal_code"],
                                  "amendment_host": checks["amendment_check"]["host"] if checks else None,
                                  "amendments": checks["amendment_check"]["found"] if checks else []}
    keys = {pid: scoped_key("b08-issuer", r["issuer"], pid) for pid, r in rows.items()}
    return {"records": rows, "keys": keys, "shared_portal_codes": attributed["shared_portal_codes"],
            "separately_evidenced": attributed["separately_evidenced"]}
