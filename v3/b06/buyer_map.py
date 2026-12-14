"""B06 group 2 (buyer mapping): affiliation, buyer, consignee sites, allocations and alias resolution."""
from v3.b06.common import Rejected, gem_kind


def _entity(directory, entity_id):
    return next((e for e in directory["entities"] if e["id"] == entity_id), None)


# ---------------------------------------------------------------- B06.06
def affiliation(bid, directory):
    """B06.06 Parent jurisdiction comes from the buyer directory; the marketplace operator stays separate."""
    gem_kind(bid["bid"])
    entity = _entity(directory, bid.get("buyer_org_id"))
    operator = directory["operators"][bid["marketplace"]]
    out = {"bid": bid["bid"], "edition": directory["edition"],
           "marketplace": {"operator": bid["marketplace"], "level": operator["level"]},
           "deliveries": {d["clause"]: {"state": d["state"], "level": d["level"]} for d in bid["deliveries"]}}
    if entity is None:
        out.update(status="unresolved", buyer=None, level=None, jurisdiction=None)
        return out
    out.update(status="resolved", buyer=entity["id"], level=entity["level"], jurisdiction=entity["jurisdiction"])
    return out


# ---------------------------------------------------------------- B06.07
def buyer_of(bid):
    """B06.07 The buying organisation and purchase-order signature name the buyer; recipients are linked by role."""
    org, sig = bid["buying_org"], bid["signature"]
    if sig["issuer"] != org:
        raise Rejected("buyer-signature-mismatch", bid=bid["bid"], buying_org=org, issuer=sig["issuer"])
    return {"bid": bid["bid"], "buyer": org, "evidence": ["buying-organisation-field", sig["role"]],
            "recipients": [{"clause": d["clause"], "role": "consignee", "name": d["recipient"]}
                           for d in bid["deliveries"]]}


# ---------------------------------------------------------------- B06.08
def consignee_sites(bid):
    """B06.08 One consignee record per delivery clause, tied to its item line; the office location is separate."""
    lines = {i["line"] for i in bid["items"]}
    sites = []
    for d in bid["deliveries"]:
        if d["line"] not in lines:
            raise Rejected("delivery-without-item", bid=bid["bid"], clause=d["clause"])
        sites.append({"clause": d["clause"], "line": d["line"], "dest": d["dest"], "site": d["site"],
                      "pin": d["pin"], "state": d["state"]})
    office = {"name": bid["office"]["name"], "pin": bid["office"]["pin"], "state": bid["office"]["state"]}
    return {"bid": bid["bid"], "office": office, "consignees": sites,
            "outside_office_state": sorted(s["clause"] for s in sites if s["state"] != office["state"])}


# ---------------------------------------------------------------- B06.09
def allocations(bid):
    """B06.09 Quantity per bid, item and destination; per-item sums are checked against the order."""
    table, flags = {}, []
    for d in bid["deliveries"]:
        key = "|".join((bid["bid"], d["line"], d["dest"]))
        if key in table:
            raise Rejected("duplicate-destination", key=key)
        table[key] = d["qty"]
    for item in bid["items"]:
        got = sum(q for k, q in table.items() if k.split("|")[1] == item["line"])
        if got != item["qty"]:
            flags.append({"line": item["line"], "ordered": item["qty"], "allocated": got,
                          "difference": got - item["qty"]})
    dests = sorted({k.split("|")[2] for k in table})
    return {"bid": bid["bid"], "quantities": table, "destinations": dests, "discrepancies": flags}


# ---------------------------------------------------------------- B06.10
def _parent_ok(entity, parent, on):
    return any(p["parent"] == parent and p["from"] <= on and (p["to"] is None or on <= p["to"])
               for p in entity["parents"])


def resolve_alias(notice, directory):
    """B06.10 An alias names candidates; a shared abbreviation needs an office code or a dated parent match."""
    name = notice["name"].casefold()
    cands = [e for e in directory["entities"]
             if name == e["name"].casefold() or name in (a.casefold() for a in e["aliases"])]
    ids = sorted(e["id"] for e in cands)
    if not cands:
        return {"notice": notice["id"], "status": "unknown", "candidates": []}
    if len(cands) == 1:
        return {"notice": notice["id"], "status": "resolved", "buyer": ids[0], "by": "unique-alias"}
    if notice.get("office_code"):
        hit = [e["id"] for e in cands if notice["office_code"] in e["office_codes"]]
        if len(hit) == 1:
            return {"notice": notice["id"], "status": "resolved", "buyer": hit[0], "by": "office-code"}
    if notice.get("parent"):
        hit = [e["id"] for e in cands if _parent_ok(e, notice["parent"], notice["on"])]
        if len(hit) == 1:
            return {"notice": notice["id"], "status": "resolved", "buyer": hit[0], "by": "dated-parent"}
    return {"notice": notice["id"], "status": "needs-evidence", "candidates": ids}
