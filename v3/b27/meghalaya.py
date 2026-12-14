"""B27 group 3 (Meghalaya): mirrored listings, hospital supply parties, council boards, local registers, corrections."""
import re

from v3.b27.common import Rejected, host, party, ref_key


# ---------------------------------------------------------------- B27.11
def comparison_set(observations):
    """B27.11 Trace department copies to their state listing; one observation per upstream reference."""
    listings = {o["url"]: o for o in observations if o["kind"] == "state-listing"}
    groups, held, independent = {}, [], []
    for o in sorted(listings.values(), key=lambda o: o["url"]):
        groups[ref_key(o["ref"])] = {"ref": o["ref"], "source": o["url"], "mirrors": []}
    for o in sorted(observations, key=lambda o: o["url"]):
        if o["kind"] == "department-copy":
            upstream = listings.get(o.get("upstream"))
            if upstream is None:
                held.append({"url": o["url"], "reason": "untraced-copy"})
            elif ref_key(upstream["ref"]) != ref_key(o["ref"]):
                held.append({"url": o["url"], "reason": "upstream-reference-mismatch"})
            else:
                groups[ref_key(upstream["ref"])]["mirrors"].append(o["url"])
        elif o["kind"] == "department-original":
            if ref_key(o["ref"]) in groups:
                held.append({"url": o["url"], "reason": "shared-original"})
            else:
                independent.append(o["ref"])
        elif o["kind"] != "state-listing":
            raise Rejected("unknown-observation-kind", url=o["url"], kind=o["kind"])
    return {"observations": [groups[k] for k in sorted(groups)], "count": len(groups),
            "independent": sorted(independent), "held": held}


# ---------------------------------------------------------------- B27.12
def supply_parties(tender, register):
    """B27.12 Contracting office from the bid signature; hospitals are consignee rows, never the buyer."""
    office = party(tender.get("signature"), register, "signature")
    if office["kind"] == "hospital":
        raise Rejected("signature-is-consignee", tender=tender["id"], office=office["id"])
    consignees = []
    for row in tender["schedule"]:
        entry = register.get(row["consignee"])
        if entry is None or entry["kind"] != "hospital":
            raise Rejected("unregistered-consignee", tender=tender["id"], row=row["row"])
        consignees.append({"row": row["row"], "facility": entry["id"], "item": row["item"]})
    return {"tender": tender["id"], "contracting_office": office["id"], "office_kind": office["kind"],
            "consignees": consignees, "facilities": sorted({c["facility"] for c in consignees})}


# ---------------------------------------------------------------- B27.13
def council_evidence(directory, checks):
    """B27.13 Left join councils to dated board checks; only the council's own board or a recorded gap counts."""
    boards = {host(c["board"]): c["council"] for c in directory}
    rows = {}
    for council in sorted(directory, key=lambda c: c["council"]):
        cid, own = council["council"], host(council["board"])
        mine = sorted((c for c in checks if c["council"] == cid), key=lambda c: (c["checked_on"], c["url"]))
        evidence = [c for c in mine if host(c["url"]) == own and c["result"] == "notice-seen"]
        gaps = [c for c in mine if host(c["url"]) == own and c["result"] == "access-gap"]
        foreign = [boards.get(host(c["url"]), host(c["url"])) for c in mine if host(c["url"]) != own]
        if evidence:
            row = {"status": "evidenced", "evidence": evidence[0]["url"], "checked_on": evidence[0]["checked_on"],
                   "access": "ok"}
        elif gaps:
            row = {"status": "access-gap", "evidence": None, "checked_on": gaps[0]["checked_on"],
                   "access": gaps[0]["access"]}
        else:
            row = {"status": "missing", "evidence": None, "checked_on": None,
                   "access": "not-checked" if not mine else "link-not-own-board"}
        if foreign:
            row["rejected_links"] = sorted(foreign)
        rows[cid] = row
    return {"councils": rows, "missing": [c for c, r in rows.items() if r["status"] == "missing"]}


# ---------------------------------------------------------------- B27.14
def local_register_coverage(owner, local_entries, state_list, register):
    """B27.14 Reposts of state entries never count; only an unmatched notice signed by the council itself does."""
    state_refs = {ref_key(r) for r in state_list}
    rows = []
    for e in sorted(local_entries, key=lambda e: e["id"]):
        if ref_key(e["ref"]) in state_refs:
            rows.append({"id": e["id"], "class": "state-repost"})
            continue
        try:
            signer = party(e.get("signature"), register, "signature")["id"]
        except Rejected as err:
            rows.append({"id": e["id"], "class": "held", "reason": err.reason})
            continue
        rows.append({"id": e["id"], "class": "council-original" if signer == owner else "held",
                     **({} if signer == owner else {"reason": "not-council-signed"})})
    originals = [r["id"] for r in rows if r["class"] == "council-original"]
    return {"owner": owner, "rows": rows, "originals": originals,
            "coverage": "established" if originals else "not-established",
            "reason": None if originals else ("state-reposts-only" if all(r["class"] == "state-repost" for r in rows)
                                              else "no-council-original")}


# ---------------------------------------------------------------- B27.15
QUOTED = re.compile(r"\bNIT\s+No\.?\s*([0-9A-Za-z][0-9A-Za-z/\-]*[0-9A-Za-z])", re.I)


def link_correction(correction, invitations):
    """B27.15 Link a correction by the invitation number quoted in its body, within the issuing office only."""
    match = QUOTED.search(correction["body"])
    out = {"correction": correction["id"], "office": correction["office"],
           "quoted": match.group(1) if match else None, "parent": None,
           "titles": {"correction": correction["heading"], "invitation": None}}
    if not match:
        return dict(out, status="unresolved", reason="no-quoted-invitation", title_changed=None)
    hits = [i for i in invitations if i["office"] == correction["office"]
            and ref_key(i["number"]) == ref_key(match.group(1))]
    if len(hits) != 1:
        return dict(out, status="unresolved", reason="quoted-number-not-in-office" if not hits else "ambiguous",
                    title_changed=None)
    parent = hits[0]
    out["titles"]["invitation"] = parent["title"]
    stem = correction["heading"].split(":", 1)[-1].strip()
    return dict(out, status="linked", reason=None, parent=parent["id"], title_changed=stem != parent["title"])
