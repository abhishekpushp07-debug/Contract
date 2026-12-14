"""B29 group 4 controls: shared upstream incidents, incremental timely notices, event support, gap ranking, requests."""
from v3.b29.common import Rejected, digest

CHANGE_EVENTS = ("cancellation", "corrigendum", "extension")
HARMFUL = ("missed-cancellation", "missed-corrigendum", "missed-extension", "missed-invitation")
REQUEST_KEYS = ("fields", "licence", "permitted_use", "refresh", "territory")
MAX_DEPTH = 8


# B29.16 -----------------------------------------------------------------------------------------------
def origin_of(sources, name):
    """B29.16 Follow upstream links to the originating register."""
    seen = []
    while True:
        if name not in sources:
            raise Rejected("unknown-source", source=name)
        if sources[name]["upstream"] is None:
            return name
        seen.append(name)
        if len(seen) > MAX_DEPTH or sources[name]["upstream"] in seen:
            raise Rejected("upstream-cycle", path=seen)
        name = sources[name]["upstream"]


def independent_incidents(sources, failures):
    """B29.16 Count each upstream outage once per originating register, however many copies report it."""
    incidents = {}
    for f in failures:
        origin = origin_of(sources, f["source"])
        row = incidents.setdefault((origin, f["outage_id"]), {"origin": origin, "outage_id": f["outage_id"],
                                                              "reports": [], "first_seen": f["first_seen"]})
        row["reports"].append(f["source"])
        row["first_seen"] = min(row["first_seen"], f["first_seen"])
    by_outage = {}
    for (origin, outage), row in incidents.items():
        by_outage.setdefault(outage, set()).add(origin)
    rows = []
    for key in sorted(incidents):
        row = incidents[key]
        row["reports"].sort()
        row["independent_confirmations"] = len(by_outage[row["outage_id"]])
        row["copies"] = len(row["reports"])
        rows.append(row)
    return {"incidents": len(rows), "rows": rows}


# B29.17 -----------------------------------------------------------------------------------------------
def incremental_timely(observations, closes):
    """B29.17 A route's increment is its own timely original bids that no other route found in time."""
    timely, excluded = {}, {}
    for obs in observations:
        route = obs["route"]
        timely.setdefault(route, set())
        if obs["bid"] not in closes:
            raise Rejected("unknown-bid", bid=obs["bid"])
        if obs["kind"] != "original":
            excluded.setdefault(route, []).append({"bid": obs["bid"], "reason": obs["kind"]})
        elif obs["first_seen"] >= closes[obs["bid"]]:
            excluded.setdefault(route, []).append({"bid": obs["bid"], "reason": "after-close"})
        else:
            timely[route].add(obs["bid"])
    out = {}
    for route in sorted(timely):
        others = set().union(*[v for r, v in timely.items() if r != route])
        out[route] = {"timely": sorted(timely[route]), "incremental": sorted(timely[route] - others),
                      "excluded": sorted(excluded.get(route, []), key=lambda e: e["bid"])}
    return out


# B29.18 -----------------------------------------------------------------------------------------------
def event_support(buyers, routes, evidence):
    """B29.18 Per active buyer, each change type is green only when a real change was checked on some route."""
    checked = {}
    for ev in evidence:
        if ev["verified"]:
            checked.setdefault(ev["route"], set()).add(ev["event"])
    out = {}
    for buyer in sorted((b for b in buyers if b["status"] == "active"), key=lambda b: b["buyer"]):
        mine = [r["route"] for r in routes if r["buyer"] == buyer["buyer"]]
        events = set().union(*[checked.get(r, set()) for r in mine]) if mine else set()
        if "invitation" not in events:
            out[buyer["buyer"]] = {"routes": sorted(mine), "status": "red", "reason": "no-verified-route",
                                   "events": {e: "red" for e in CHANGE_EVENTS}}
            continue
        flags = {e: ("green" if e in events else "amber") for e in CHANGE_EVENTS}
        out[buyer["buyer"]] = {"routes": sorted(mine), "status": "green" if set(flags.values()) == {"green"} else "amber",
                               "reason": None if set(flags.values()) == {"green"} else "invitation-only-for-some-changes",
                               "events": flags}
    return out


# B29.19 -----------------------------------------------------------------------------------------------
def rank_gaps(gaps):
    """B29.19 Order uncovered channels by verified deadline harm, confirmed misses and recurrence; effort breaks ties."""
    scored = []
    for gap in gaps:
        verified = [e for e in gap["events"] if e["verified"]]
        harm = sum(e["type"] in HARMFUL for e in verified)
        misses = sum(e["type"].startswith("missed-") for e in verified)
        recurrence = len({e["week"] for e in verified})
        scored.append({"channel": gap["channel"], "harm": harm, "confirmed_misses": misses, "recurrence": recurrence,
                       "effort": gap["effort"], "volume": gap["volume"]})
    scored.sort(key=lambda g: (-g["harm"], -g["confirmed_misses"], -g["recurrence"], g["effort"], g["channel"]))
    for rank, row in enumerate(scored, 1):
        row["rank"] = rank
    return scored


# B29.20 -----------------------------------------------------------------------------------------------
def prepare_request(publisher, spec):
    """B29.20 A private request draft listing exact needs; every delivery action is disabled."""
    missing = [k for k in REQUEST_KEYS if not spec.get(k)]
    if missing:
        raise Rejected("request-incomplete", publisher=publisher, missing=missing)
    body = {k: spec[k] for k in REQUEST_KEYS}
    return {"publisher": publisher, "request": body, "request_digest": digest(body), "status": "draft",
            "contact": "not-approved", "actions": {"contact": "disabled", "purchase": "disabled", "transfer": "disabled"}}


def mark_ready(draft, approvals):
    """B29.20 Ready-for-review records the approval state only; it enables no action."""
    approved = bool((approvals.get(draft["publisher"]) or {}).get("contact_approval"))
    return dict(draft, status="ready-for-review", contact="approved-pending-owner" if approved else "not-approved")


def dispatch(draft, outbox):
    """B29.20 Offline: nothing is ever sent; the refusal names why and the outbox is left untouched."""
    if draft["contact"] != "approved-pending-owner":
        raise Rejected("contact-not-approved", publisher=draft["publisher"], outbox=len(outbox))
    raise Rejected("delivery-disabled-offline", publisher=draft["publisher"], outbox=len(outbox))


# B29-4 ------------------------------------------------------------------------------------------------
def group_check(fx):
    """B29-4 Copies of one feed, however labelled, add no independent capture or new discovery."""
    incidents = independent_incidents(fx["sources"], fx["failures"])
    by_origin = []
    for obs in fx["observations"]:
        source = fx["route_source"][obs["route"]]
        origin = origin_of(fx["sources"], source)
        kind = obs["kind"] if origin == source else "copy"
        by_origin.append(dict(obs, route=origin, kind=kind, via=source))
    increments = incremental_timely(by_origin, fx["closes"])
    support = event_support(fx["buyers"], fx["routes"], fx["evidence"])
    ranking = rank_gaps(fx["gaps"])
    drafts = {p: prepare_request(p, s) for p, s in sorted(fx["specs"].items())}
    if fx.get("ready"):
        drafts = {p: mark_ready(d, {}) for p, d in drafts.items()}
    return {"independent_origins": sorted(o for o, v in increments.items() if v["timely"]),
            "increments": {o: v["incremental"] for o, v in increments.items()},
            "relabelled_copies": sorted({o["via"] for o, raw in zip(by_origin, fx["observations"])
                                         if o["kind"] == "copy" and raw["kind"] == "original"}),
            "incidents": [[r["origin"], r["outage_id"], r["copies"]] for r in incidents["rows"]],
            "support": {b: v["status"] for b, v in support.items()}, "top_gap": ranking[0]["channel"],
            "requests": {p: [d["status"], d["actions"]["contact"]] for p, d in drafts.items()}}
