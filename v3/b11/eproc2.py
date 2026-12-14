"""B11 group 2 controls: eProc2 entry checks, list windows, detail keys, file packs and the designated change route."""
from copy import deepcopy

from v3.b11.common import Rejected, at, comparison, minutes, scoped_key


def entry_check(history, check, instructions):
    """B11.06 Log an eProc2 entry check beside the prior one; a failed response opens an access gap and deletes nothing."""
    if check["route"] != instructions["route"]:
        raise Rejected("route-not-named", route=check["route"], named=instructions["route"])
    state = deepcopy(history)
    row = {"at": check["at"], "status": check["status"], "route": check["route"],
           "controls": sorted(check["controls"]) if check["status"] == 200 else None}
    earlier = [c for c in state["checks"] if c["at"] == row["at"]]
    if earlier:
        if earlier[0] != row:
            raise Rejected("conflicting-check", at=row["at"])
        return state
    state["checks"].append(row)
    open_gaps = [g for g in state["gaps"] if g["closed_at"] is None]
    if row["status"] == 200:
        state["controls"] = row["controls"]
        for gap in open_gaps:
            gap["closed_at"] = row["at"]
    elif not open_gaps:
        state["gaps"].append({"route": row["route"], "opened_at": row["at"], "reason": "http-%d" % row["status"],
                              "retest": check.get("retest"), "closed_at": None})
    state["state"] = "access-gap" if any(g["closed_at"] is None for g in state["gaps"]) else "reachable"
    return state


def read_list(window, pages, export):
    """B11.07 Save list edges per page and reconcile the ID set with a same-window export, naming lost tail rows."""
    if export["window"] != window:
        raise Rejected("export-window-mismatch")
    edges, ids = [], []
    for page in sorted(pages, key=lambda p: p["page"]):
        rows = page["ids"]
        edges.append({"page": page["page"], "first": rows[0] if rows else None, "last": rows[-1] if rows else None,
                      "rows": len(rows)})
        ids.extend(rows)
    if len(ids) != len(set(ids)):
        raise Rejected("duplicate-row", ids=sorted({i for i in ids if ids.count(i) > 1}))
    expected = export["ids"]
    missing = [i for i in expected if i not in set(ids)]
    last_seen = max((expected.index(i) for i in ids if i in expected), default=-1)
    tail = [i for i in missing if expected.index(i) > last_seen]
    extra = [i for i in ids if i not in set(expected)]
    return {"window": window, "edges": edges, "ids": ids, "state": "matched" if not missing and not extra else "incomplete",
            "missing_tail": tail, "missing_inner": [i for i in missing if i not in tail], "extra": extra,
            "cancelled": []}


def key_details(rows, details):
    """B11.08 Match list and detail IDs, then key each bid by authority, PR number, financial year, package and round."""
    listed = {r["notice_id"]: r for r in rows}
    bids = {}
    for detail in details:
        row = listed.get(detail["notice_id"])
        if row is None or row["authority"] != detail["authority"]:
            raise Rejected("list-detail-mismatch", notice=detail["notice_id"])
        pr = comparison(detail["pr"])
        key = scoped_key("b11-bid", detail["authority"], pr, detail["fy"], detail["package"], detail["round"])
        if key in bids and bids[key]["notice_id"] != detail["notice_id"]:
            raise Rejected("key-collision", notices=[bids[key]["notice_id"], detail["notice_id"]])
        bids[key] = {"notice_id": detail["notice_id"], "authority": detail["authority"], "pr": pr,
                     "fy": detail["fy"], "package": detail["package"], "round": detail["round"]}
    return {"bids": bids, "count": len(bids)}


def file_pack(nit, observed):
    """B11.09 Build a manifest from the NIT file list with per-file permission and retrieval; any gap leaves it incomplete."""
    manifest, gaps = [], []
    for item in nit["files"]:
        seen = observed.get(item["name"], {})
        row = dict(item, permission=seen.get("permission", "unknown"), retrieval=seen.get("retrieval", "not-attempted"))
        manifest.append(row)
        if row["permission"] != "public" or row["retrieval"] != "retrieved":
            gaps.append("%s:%s/%s" % (row["name"], row["permission"], row["retrieval"]))
    listed = {f["name"] for f in nit["files"]}
    return {"nit": nit["id"], "manifest": manifest, "complete": not gaps, "gaps": gaps,
            "unlisted": sorted(set(observed) - listed)}


def amendment_freshness(nit, checks, now, max_age):
    """B11.10 Certify amendment freshness only from the change route that the controlling NIT designates."""
    latest = {}
    for check in checks:
        latest[check["channel"]] = max(latest.get(check["channel"], check["at"]), check["at"])
    route = nit["change_route"]
    age = minutes(at(latest[route]), at(now)) if route in latest else None
    fresh = age is not None and 0 <= age <= max_age
    return {"route": route, "clause": nit["clause"], "checks": latest, "designated_age": age, "fresh": fresh,
            "certified_by": route if fresh else None}


def channel_verdict(entry, listing, freshness, district_seen):
    """B11-2 Report eProc2 and district outcomes apart; a district success never fills an eProc2 access gap."""
    if entry["state"] == "access-gap":
        primary = "access-gap"
    elif listing["state"] != "matched":
        primary = "incomplete"
    else:
        primary = "observed"
    return {"eproc2": primary, "district": "observed" if district_seen else "not-seen",
            "primary_proof": primary == "observed" and freshness["fresh"],
            "amendments_fresh": freshness["fresh"], "secondary_only": bool(district_seen) and primary != "observed"}
