"""B01 group 1 controls: Cabinet index, attached offices, statutory bodies, institutes and durable buyer IDs."""
import hashlib

from v3.b01.common import Rejected, digest, norm, overlaps, within

ENTRY_COUNT = 94


# B01.01 -----------------------------------------------------------------------------------------------
def freeze_cabinet_index(scan, amendments):
    """B01.01 Freeze 94 numbered entries with dated parent ministries; overlapping parents fail closed."""
    numbers = [row["no"] for row in scan["entries"]]
    duplicates = sorted({n for n in numbers if numbers.count(n) > 1})
    missing = sorted(set(range(1, ENTRY_COUNT + 1)) - set(numbers))
    if duplicates or missing or len(numbers) != ENTRY_COUNT:
        raise Rejected("entry-numbers", duplicates=duplicates, missing=missing)
    legal = [row["legal_id"] for row in scan["entries"]]
    if len(set(legal)) != len(legal):
        raise Rejected("legal-id-reused", legal_ids=sorted({x for x in legal if legal.count(x) > 1}))
    entries = {row["no"]: {"no": row["no"], "legal_id": row["legal_id"], "title": row["title"],
                           "parents": [{"ministry": row["ministry"], "from": scan["edition"], "to": None,
                                        "order": "scan"}]}
               for row in scan["entries"]}
    for order in sorted(amendments, key=lambda a: (a["from"], a["order"])):
        if order["no"] not in entries:
            raise Rejected("unknown-entry", no=order["no"])
        parents = entries[order["no"]]["parents"]
        for parent in parents:  # a transfer closes the open interval on its effective date
            if parent["to"] is None and parent["from"] < order["from"]:
                parent["to"] = order["from"]
        new = {"ministry": order["ministry"], "from": order["from"], "to": order.get("to"), "order": order["order"]}
        for parent in parents:
            if parent["ministry"] != new["ministry"] and overlaps(parent["from"], parent["to"], new["from"], new["to"]):
                raise Rejected("overlapping-parent", no=order["no"], orders=[parent["order"], new["order"]])
        parents.append(new)
    rows = [entries[n] for n in sorted(entries)]
    return {"edition": scan["edition"], "entry_count": len(rows), "entries": rows, "digest": digest(rows)}


def parent_on(index, no, day):
    hits = [p["ministry"] for p in index["entries"][no - 1]["parents"] if within(day, p["from"], p["to"])]
    return hits[0] if len(hits) == 1 else None


def roster_listing(index, listings, day):
    """B01.01 Map host listings to roster entries by legal ID; a second host adds a citation, not an entry."""
    by_legal = {row["legal_id"]: row["no"] for row in index["entries"]}
    hosts, unmatched = {}, []
    for item in listings:
        no = by_legal.get(item["legal_id"])
        if no is None or parent_on(index, no, day) is None:
            unmatched.append(item["listing_id"])
            continue
        hosts.setdefault(no, set()).add(item["host"])
    return {"entries": len(hosts), "hosts": {no: sorted(h) for no, h in sorted(hosts.items())},
            "unmatched": sorted(unmatched)}


# B01.02 -----------------------------------------------------------------------------------------------
def trace_offices(offices, routes, notices):
    """B01.02 Trace notices to directory offices through a dated route table, never through a shared portal alone."""
    index = {o["office_id"]: o for o in offices}
    if len(index) != len(offices):
        raise Rejected("duplicate-office")
    table = {}
    for route in routes:
        if route["office_id"] not in index:
            raise Rejected("unknown-office", office_id=route["office_id"])
        table.setdefault((route["portal_id"], route["account"]), []).append(route)
    results = {}
    for notice in notices:
        rows = table.get((notice["portal_id"], notice.get("account")), [])
        offices_hit = sorted({r["office_id"] for r in rows if within(notice["date"], r["from"], r.get("to"))})
        if len(offices_hit) == 1:
            results[notice["notice_id"]] = {"office_id": offices_hit[0], "status": "traced",
                                            "ministry": index[offices_hit[0]]["ministry"]}
        else:
            results[notice["notice_id"]] = {"office_id": None, "status": "unresolved",
                                            "reason": "ambiguous-route" if offices_hit else "no-route"}
    per_office = {}
    for oid in sorted(index):
        record = {"office": index[oid],
                  "routes": sorted([[r["portal_id"], r["account"], r["from"], r.get("to")]
                                    for r in routes if r["office_id"] == oid], key=str),
                  "notices": sorted(n for n, r in results.items() if r["office_id"] == oid)}
        per_office[oid] = dict(record, digest=digest(record))
    return {"notices": results, "offices": per_office,
            "traced_offices": sorted(o for o, r in per_office.items() if r["notices"])}


# B01.03 -----------------------------------------------------------------------------------------------
def enumerate_bodies(registry, directories, profiles):
    """B01.03 Every statutory or autonomous buyer carries a directory citation or an explicit identity gap."""
    by_name = {norm(b["name"]): b["body_id"] for b in registry}
    cited, basisless, unmatched = {}, set(), []
    for page in directories:
        for entry in page["entries"]:
            body_id = by_name.get(norm(entry["name"]))
            if body_id is None:
                unmatched.append({"ministry": page["ministry"], "page": page["page"], "name": entry["name"]})
            elif (entry.get("legal_basis") or "").strip():
                cited.setdefault(body_id, {"page": page["page"], "entry": entry["entry"],
                                           "legal_basis": entry["legal_basis"]})
            else:
                basisless.add(body_id)
    bodies = {}
    for body in registry:
        citation = cited.get(body["body_id"])
        bodies[body["body_id"]] = {"name": body["name"], "kind": body["kind"], "citation": citation,
                                   "status": "cited" if citation else "identity-gap",
                                   "gap": None if citation else ("no-legal-basis" if body["body_id"] in basisless
                                                                 else "no-directory-citation"), "profiles": []}
    for profile in profiles:
        body = bodies.get(profile["body_id"])
        if body is None:
            bodies[profile["body_id"]] = body = {"name": profile["name"], "kind": "unknown", "citation": None,
                                                 "status": "identity-gap", "gap": "unregistered-profile",
                                                 "profiles": []}
        body["profiles"].append(profile["profile_id"])
    violations = sorted(b for b, row in bodies.items() if row["citation"] is None and not row["gap"])
    return {"bodies": bodies, "unmatched": unmatched, "violations": violations,
            "counts": {"cited": sum(r["status"] == "cited" for r in bodies.values()),
                       "gaps": sum(r["status"] == "identity-gap" for r in bodies.values())}}


# B01.04 -----------------------------------------------------------------------------------------------
def attribute_invitations(nits, copies):
    """B01.04 The NIT's contracting party owns the invitation; a ministry copy is only a second citation."""
    invitations = {}
    for nit in nits:
        invitations[nit["ref"]] = {"ref": nit["ref"], "owner": nit["contracting_party"],
                                   "signatory": nit["signatory"], "citations": [nit["nit_id"]], "copies": []}
    unattached = []
    for copy in copies:
        inv = invitations.get(copy["ref"])
        if inv is None:
            unattached.append({"copy_id": copy["copy_id"], "reason": "no-matching-nit"})
        elif norm(copy["signatory"]) != norm(inv["signatory"]):
            unattached.append({"copy_id": copy["copy_id"], "reason": "signatory-differs"})
        else:
            inv["citations"].append(copy["copy_id"])
            inv["copies"].append({"copy_id": copy["copy_id"], "host": copy["host"],
                                  "funding_ministry": copy["funding_ministry"]})
    owners = {}
    for inv in invitations.values():
        owners.setdefault(inv["owner"], []).append(inv["ref"])
    return {"invitations": invitations, "owners": {k: sorted(v) for k, v in sorted(owners.items())},
            "unattached": unattached}


# B01.05 -----------------------------------------------------------------------------------------------
def buyer_id(legal_key):
    """B01.05 Immutable ID derived from the legal identity key, so renames and replays never mint a second ID."""
    return "BUY-" + hashlib.sha256(legal_key.encode("utf-8")).hexdigest()[:12]


def allocate_ids(entities):
    out = {}
    for entity in entities:
        bid = buyer_id(entity["legal_key"])
        if bid in out:
            raise Rejected("duplicate-legal-key", legal_key=entity["legal_key"])
        out[bid] = {"legal_key": entity["legal_key"], "role": entity["role"],
                    "aliases": sorted(entity["aliases"], key=lambda a: (a["from"], a["name"]))}
    return out


def resolve_name(buyers, notice):
    """B01.05 Resolve an exact name at the notice date; a name later reused stays unresolved without identity proof."""
    if notice.get("legal_key"):
        bid = buyer_id(notice["legal_key"])
        return {"buyer_id": bid if bid in buyers else None, "status": "resolved" if bid in buyers else "unresolved",
                "reason": "legal-key" if bid in buyers else "unknown-legal-key", "candidates": []}
    key, day = norm(notice["printed_name"]), notice["date"]
    holders = {}
    for bid, row in buyers.items():
        if row["role"] != "purchasing-office":
            continue  # a platform operator never becomes the buyer of a hosted notice
        for alias in row["aliases"]:
            if norm(alias["name"]) == key:
                holders.setdefault(bid, []).append(alias)
    at_day = sorted(b for b, rows in holders.items() if any(within(day, a["from"], a.get("to")) for a in rows))
    started = sorted(b for b, rows in holders.items() if any(a["from"] <= day for a in rows))
    if len(at_day) == 1 and started == at_day:
        return {"buyer_id": at_day[0], "status": "resolved", "reason": "name-at-date", "candidates": at_day}
    if at_day:
        return {"buyer_id": None, "status": "unresolved", "reason": "reused-name", "candidates": started}
    reason = "retired-name" if started else "unknown-name"
    return {"buyer_id": None, "status": "unresolved", "reason": reason, "candidates": started}


# B01-1 ------------------------------------------------------------------------------------------------
def count_buyers(publications):
    """B01-1 Count distinct legal buyers across publication records; portals add citations, never buyers."""
    buyers, unresolved = {}, []
    for pub in publications:
        if pub.get("buyer_id"):
            buyers.setdefault(pub["buyer_id"], set()).add(pub["portal"])
        else:
            unresolved.append(pub["pub_id"])
    return {"buyers": len(buyers), "portals": {b: sorted(p) for b, p in sorted(buyers.items())},
            "publications": len(publications), "unresolved": sorted(unresolved)}
