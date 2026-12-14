"""B27 group 5 (regional): purchasing versus hosting links, NEC postings, boundary versions, goods orders, gap counts."""
import re

from v3.b27.common import Rejected, ref_key

LINK_KINDS = ("purchasing", "hosting")


# ---------------------------------------------------------------- B27.21
def hierarchies(invitations, links):
    """B27.21 Follow only purchasing links to a root; hosting links are kept beside the chain, never in it."""
    parents, hosts = {}, {}
    for link in links:
        if link["kind"] not in LINK_KINDS:
            raise Rejected("unknown-link-kind", source=link["from"], kind=link["kind"])
        if link["kind"] == "hosting":
            hosts.setdefault(link["from"], []).append(link["to"])
            continue
        if link["from"] in parents and parents[link["from"]] != link["to"]:
            raise Rejected("multiple-purchasing-parents", node=link["from"],
                           parents=sorted([parents[link["from"]], link["to"]]))
        parents[link["from"]] = link["to"]
    chains, roots = {}, {}
    for inv in sorted(invitations):
        chain, node = [inv], inv
        while node in parents:
            node = parents[node]
            if node in chain:
                raise Rejected("purchasing-cycle", node=node)
            chain.append(node)
        if len(chain) == 1:
            raise Rejected("no-purchasing-link", invitation=inv)
        chains[inv] = chain
        roots.setdefault(chain[-1], []).append(inv)
    return {"purchasing": chains, "purchaser": {i: c[1] for i, c in chains.items()},
            "roots": {r: sorted(v) for r, v in sorted(roots.items())},
            "hosting": {i: sorted(hosts.get(i, [])) for i in sorted(invitations)}}


# ---------------------------------------------------------------- B27.22
def nec_invitations(postings, annexes):
    """B27.22 Key by the NEC reference; each location needs an annex row; portal postings never add records."""
    records, by_key = {}, {ref_key(k): v for k, v in annexes.items()}
    for p in sorted(postings, key=lambda p: (ref_key(p["nec_ref"]), p["portal"])):
        k = ref_key(p["nec_ref"])
        slot = records.setdefault(k, {"nec_ref": k, "postings": [], "locations": [], "unsupported": []})
        slot["postings"].append({"portal": p["portal"], "state": p["state"]})
    for k, slot in records.items():
        annex = by_key.get(k)
        if annex is None:
            raise Rejected("no-location-annex", nec_ref=slot["nec_ref"])
        for row in sorted(annex, key=lambda r: r["row"]):
            target = slot["locations"] if row.get("citation") else slot["unsupported"]
            target.append({"state": row["state"], "place": row["place"], "annex_row": row["row"]})
        slot["states"] = sorted({loc["state"] for loc in slot["locations"]})
    return {"invitations": [records[k] for k in sorted(records)], "count": len(records)}


# ---------------------------------------------------------------- B27.23
def site_district(site, notice_date, versions):
    """B27.23 Use the boundary version in force on the notice date; the current mapping sits in its own lookup."""
    ordered = sorted(versions, key=lambda v: v["effective_from"])
    in_force = [v for v in ordered if v["effective_from"] <= notice_date]
    if not in_force:
        raise Rejected("no-boundary-version", site=site, notice_date=notice_date)
    version, latest = in_force[-1], ordered[-1]
    if site not in version["mapping"]:
        raise Rejected("site-not-in-version", site=site, version=version["version"])
    return {"site": site, "notice_date": notice_date, "district": version["mapping"][site],
            "version": version["version"], "current": {"district": latest["mapping"].get(site),
                                                       "version": latest["version"]}}


# ---------------------------------------------------------------- B27.24
WORKS_LINE = re.compile(r"^(?:construction|repair|renovation|earthwork|excavation|providing and laying|"
                        r"laying|erection|painting)\b", re.I)
DELIVERY = re.compile(r"\b(?:supply|deliver(?:y|ed)?)\b", re.I)


def classify_order(order, roster):
    """B27.24 Class from priced lines and delivery duty; the consignee is only the destination."""
    priced = [ln for ln in order["lines"] if ln.get("rate") is not None and ln.get("qty")]
    if not priced:
        cls, reason = "unclassified", "no-priced-lines"
    elif any(WORKS_LINE.search(ln["item"]) for ln in priced):
        cls, reason = ("mixed", None) if any(not WORKS_LINE.search(ln["item"]) for ln in priced) else ("works", None)
    elif DELIVERY.search(order.get("obligation", "")):
        cls, reason = "goods", None
    else:
        cls, reason = "unclassified", "no-delivery-obligation"
    consignee = order.get("consignee")
    dest = roster.get(consignee) if consignee else None
    if consignee and dest is None:
        raise Rejected("unregistered-consignee", order=order["id"], consignee=consignee)
    return {"order": order["id"], "class": cls, "reason": reason,
            "value": round(sum(ln["qty"] * ln["rate"] for ln in priced), 2),
            "destination": {"office": dest["id"], "kind": dest["kind"]} if dest else None}


# ---------------------------------------------------------------- B27.25
UNRESOLVED = ("inaccessible", "timeout", "unverified", "access-gap")


def unverified_counts(checks):
    """B27.25 Channel total counts distinct unresolved routes; area total counts each affected jurisdiction once."""
    verified = {c["route"] for c in checks if c["status"] == "verified"}
    routes, areas = {}, {}
    for c in checks:
        if c["status"] not in UNRESOLVED + ("verified",):
            raise Rejected("unknown-check-status", route=c["route"], status=c["status"])
        if c["status"] in UNRESOLVED and c["route"] not in verified:
            if routes.setdefault(c["route"], c["jurisdiction"]) != c["jurisdiction"]:
                raise Rejected("route-jurisdiction-conflict", route=c["route"])
            areas.setdefault(c["jurisdiction"], set()).add(c["route"])
    return {"channels": {"total": len(routes), "routes": sorted(routes)},
            "areas": {"total": len(areas), "jurisdictions": sorted(areas)},
            "by_area": {a: sorted(r) for a, r in sorted(areas.items())}}
