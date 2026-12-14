"""B27 group 4 (Sikkim): directory validity, printed district wording, signing agency, municipal reposts, amendments."""
from v3.b27.common import Rejected, party, ref_key


# ---------------------------------------------------------------- B27.16
def directory_validity(revisions, order, as_of, scope="district"):
    """B27.16 Current coverage needs a directory dated on or after the boundary order; legacy routes never count."""
    by_route = {r["route"]: r for r in revisions}
    rows = []
    for r in sorted(revisions, key=lambda r: (r["valid_from"], r["route"])):
        successor = by_route.get(r.get("successor")) if r.get("successor") else None
        valid_to = successor["valid_from"] if successor else None
        if r["valid_from"] < order["effective"]:
            if successor is None:
                status = "legacy-successor-missing" if r.get("successor") else "legacy-no-successor"
            else:
                status = "superseded" if successor["valid_from"] <= as_of else "legacy-awaiting-successor"
        elif r["valid_from"] > as_of:
            status = "not-yet-valid"
        else:
            status = "current" if valid_to is None or valid_to > as_of else "superseded"
        rows.append({"route": r["route"], "scope": r["scope"], "valid_from": r["valid_from"], "valid_to": valid_to,
                     "online": r["online"], "status": status})
    current = [r["route"] for r in rows if r["scope"] == scope and r["status"] == "current"]
    return {"order": order["order"], "as_of": as_of, "routes": rows, "current": current,
            "coverage": "established" if current else "not-established",
            "reason": None if current else "no-dated-successor-directory"}


def _label(text):
    words = text.split()
    if words and words[-1].casefold() == "district":
        words = words[:-1]
    return " ".join(words).casefold()


# ---------------------------------------------------------------- B27.17
def district_wording(notice, crosswalk):
    """B27.17 Keep the printed district verbatim; add the current district only from a dated crosswalk entry."""
    hits = [c for c in crosswalk if _label(c["label"]) == _label(notice["district_printed"])]
    current = sorted({c["current"] for c in hits})
    if len(current) > 1:
        return {"notice": notice["id"], "printed": notice["district_printed"], "current": None,
                "status": "ambiguous", "candidates": current, "crosswalk": None}
    if not current:
        return {"notice": notice["id"], "printed": notice["district_printed"], "current": None,
                "status": "unmapped", "crosswalk": None}
    entry = sorted(hits, key=lambda c: c["effective"])[-1]
    return {"notice": notice["id"], "printed": notice["district_printed"], "current": current[0], "status": "mapped",
            "crosswalk": {"label": entry["label"], "order": entry["order"], "effective": entry["effective"]}}


# ---------------------------------------------------------------- B27.18
def signing_agency(invitation, roster):
    """B27.18 The agency that signed the invitation is the buyer; electrical work is a trade, approvals are roles."""
    buyer = party(invitation.get("signatory"), roster, "signatory")
    approvals = [{"role": a["role"], "body": party(a["by"], roster, "approver")["id"]}
                 for a in invitation.get("approvals", [])]
    return {"invitation": invitation["id"], "buyer": buyer["id"], "buyer_kind": buyer["kind"],
            "trades": sorted({row["trade"] for row in invitation["schedule"]}), "approvals": approvals}


# ---------------------------------------------------------------- B27.19
def municipal_postings(postings, predecessor_map):
    """B27.19 Reconcile district labels through the documented predecessor map, then count each bid once."""
    groups, held = {}, []
    for p in sorted(postings, key=lambda p: p["id"]):
        mapped = predecessor_map.get(p["district_label"])
        if mapped is None:
            held.append({"id": p["id"], "reason": "undocumented-district-label", "label": p["district_label"]})
            continue
        k = (mapped["current"], p["municipality"], ref_key(p["ref"]), p["original_published_on"])
        slot = groups.setdefault(k, {"district": mapped["current"], "municipality": p["municipality"],
                                     "ref": p["ref"], "original_published_on": p["original_published_on"],
                                     "postings": [], "labels": []})
        slot["postings"].append(p["id"])
        if p["district_label"] not in slot["labels"]:
            slot["labels"].append(p["district_label"])
    bids = [groups[k] for k in sorted(groups)]
    return {"bids": bids, "count": len(bids), "held": held,
            "districts": sorted({b["district"] for b in bids})}


# ---------------------------------------------------------------- B27.20
def resolve_by_parent(amendment, register):
    """B27.20 The cited parent number must exist in the issuer register; a title match alone never links."""
    entries = register.get(amendment["issuer"])
    if entries is None:
        raise Rejected("unknown-issuer", amendment=amendment["id"], issuer=amendment["issuer"])
    cited = [e for e in entries if ref_key(e["ref"]) == ref_key(amendment["cites"])]
    titled = sorted(e["ref"] for e in entries if e["title"].casefold() == amendment["title"].casefold())
    out = {"amendment": amendment["id"], "cites": amendment["cites"], "title_candidates": titled, "parent": None}
    if not cited:
        return dict(out, status="unresolved", reason="cited-parent-not-in-register")
    parent = cited[0]
    if titled and parent["ref"] not in titled:
        return dict(out, status="unresolved", reason="reference-title-conflict")
    return dict(out, status="resolved", reason=None, parent=parent["ref"])
