"""B27 group 2 (Arunachal Pradesh): sampled channels, road worksites, scheme parties, board timelines, extensions."""
from datetime import timezone

from v3.b27.common import IST, Rejected, at, month, party


# ---------------------------------------------------------------- B27.06
def channel_checks(routes, sampled, observations, window):
    """B27.06 A route is verified only by its own dated check; statewide listing needs the state index itself."""
    by_route = {r["route"]: r for r in routes}
    seen = {}
    for obs in observations:
        if obs["route"] not in by_route:
            raise Rejected("unknown-route", route=obs["route"])
        if obs["route"] not in sampled:
            raise Rejected("unsampled-route", route=obs["route"])
        if window["start"] <= obs["checked_on"] <= window["end"] and obs.get("found"):
            seen.setdefault(obs["route"], []).append(obs)
    rows = {}
    for rid in sorted(by_route):
        if rid not in sampled:
            rows[rid] = {"kind": by_route[rid]["kind"], "status": "not-sampled", "checked_on": None, "evidence": None}
            continue
        hits = sorted(seen.get(rid, []), key=lambda o: (o["checked_on"], o["found"]))
        rows[rid] = {"kind": by_route[rid]["kind"], "status": "verified" if hits else "unverified",
                     "checked_on": hits[0]["checked_on"] if hits else None,
                     "evidence": hits[0]["found"] if hits else None}
    index = [rid for rid, row in rows.items() if row["kind"] == "state-index"]
    statewide = "verified" if index and all(rows[i]["status"] == "verified" for i in index) else "not-established"
    return {"routes": rows, "statewide_listing": statewide,
            "departments_verified": sorted(by_route[r]["department"] for r, row in rows.items()
                                           if row["kind"] == "department" and row["status"] == "verified")}


# ---------------------------------------------------------------- B27.07
def road_worksite(invitation, route_map):
    """B27.07 Site district only from chainage on a route map dated before the notice; ambiguity stays unassigned."""
    candidates = sorted(invitation["division_districts"])
    out = {"invitation": invitation["id"], "road": invitation["road"], "division": invitation["division"],
           "candidates": candidates, "district": None}
    segment = invitation.get("segment")
    if not segment:
        return dict(out, status="unresolved", reason="no-route-evidence")
    if route_map["dated"] > invitation["published_on"]:
        return dict(out, status="unresolved", reason="route-map-after-notice")
    spans = route_map["roads"].get(invitation["road"])
    if not spans:
        return dict(out, status="unresolved", reason="road-not-on-map")
    lo, hi = segment["from_km"], segment["to_km"]
    hits = sorted({s["district"] for s in spans if s["from_km"] < hi and lo < s["to_km"]})
    covered = any(s["from_km"] <= lo for s in spans) and any(hi <= s["to_km"] for s in spans)
    if not covered or not hits:
        return dict(out, status="unresolved", reason="segment-off-map")
    if len(hits) > 1:
        return dict(out, status="unresolved", reason="ambiguous-segment", spans=hits)
    return dict(out, status="assigned", reason=None, district=hits[0], map=route_map["map"],
                segment={"from_km": lo, "to_km": hi})


# ---------------------------------------------------------------- B27.08
def scheme_parties(award, supply, register):
    """B27.08 Contracting body from the scheme award; the generator is linked only through the supply arrangement."""
    if supply["scheme"] != award["scheme"]:
        raise Rejected("supply-scheme-mismatch", scheme=award["scheme"], supply=supply["arrangement"])
    body = party(award.get("signatory"), register, "signatory")
    operator = party(supply["operator"], register, "operator")
    return {"scheme": award["scheme"], "award": award["award_id"], "contracting_body": body["id"],
            "contracting_kind": body["kind"], "supplier": operator["id"], "supplier_kind": operator["kind"],
            "supply_link": {"arrangement": supply["arrangement"], "station": supply["station"]}}


# ---------------------------------------------------------------- B27.09
def board_timeline(board, entries, months):
    """B27.09 Anchor the board at its earliest verified entry; earlier months stay unknown, not quiet."""
    verified = sorted(e["published_on"] for e in entries if e.get("verified") is True)
    anchor = verified[0] if verified else None
    seen = {month(d) for d in verified}
    timeline = {}
    for m in months:
        if anchor is None or m < month(anchor):
            timeline[m] = "unknown"
        else:
            timeline[m] = "notice" if m in seen else "no-notice-observed"
    return {"board": board, "anchor": anchor, "months": timeline,
            "covered_from": month(anchor) if anchor else None,
            "unknown": [m for m in months if timeline[m] == "unknown"]}


# ---------------------------------------------------------------- B27.10
def _ist(stamp):
    return at(stamp).astimezone(timezone(IST))


def reconcile_extension(tender, extension):
    """B27.10 Compare full IST timestamps first; the calendar date is derived only after conversion."""
    if extension["tender"] != tender["id"]:
        raise Rejected("extension-for-other-tender", extension=extension["id"], tender=extension["tender"])
    before, after = _ist(tender["closes"]), _ist(extension["new_close"])
    minutes = int((after - before).total_seconds() // 60)
    if minutes < 0:
        kind = "curtailed"
    elif minutes == 0:
        kind = "unchanged"
    else:
        kind = "time-only" if after.date() == before.date() else "date-changed"
    return {"tender": tender["id"], "extension": extension["id"], "previous": before.isoformat(),
            "deadline": after.isoformat(), "delta_minutes": minutes, "kind": kind,
            "submission_date": after.date().isoformat(), "date_changed": after.date() != before.date()}
