"""B01 group 5 controls: frozen denominators, per-event health, investigation queues, priority manifest and fallbacks."""
import rights
from v3.b01.common import Rejected, digest

PRIORITY = ("CPWD", "NHAI-DIRECT", "RAILWAYS-IREPS-UNITS", "GEM", "BIHAR-EPROC2", "AP", "UP", "MP", "DELHI",
            "MAHARASHTRA", "GUJARAT", "KARNATAKA", "WEST-BENGAL")
COHORT_SIZES = {"original": 6, "added": 7}


# B01.21 -----------------------------------------------------------------------------------------------
def freeze_denominators(edition, inventory):
    """B01.21 Freeze distinct buyer, office and channel IDs per jurisdiction before any observation is joined."""
    base = {}
    for row in inventory:
        jur = base.setdefault(row["jurisdiction"], {"buyers": set(), "offices": set(), "channels": set(),
                                                    "unresolved": set()})
        if row.get("status") == "unresolved":
            jur["unresolved"].add(row["buyer"])
        else:
            jur["buyers"].add(row["buyer"])
        if row.get("office"):
            jur["offices"].add(row["office"])
        if row.get("channel"):
            jur["channels"].add(row["channel"])
    frozen = {j: {k: sorted(v) for k, v in sorted(d.items())} for j, d in sorted(base.items())}
    totals = {j: {k: len(v) for k, v in d.items()} for j, d in frozen.items()}
    return {"edition": edition, "base": frozen, "totals": totals, "digest": digest(frozen)}


def join_observations(frozen, observations):
    """B01.21 Observations add numerators per distinct channel; they never add to or remove from the base."""
    if digest(frozen["base"]) != frozen["digest"]:
        raise Rejected("base-changed")
    channels = {c: j for j, d in frozen["base"].items() for c in d["channels"]}
    seen, outside = {}, []
    for obs in observations:
        if obs["channel"] not in channels:
            outside.append(obs["obs_id"])
        elif obs["ok"]:
            seen.setdefault(channels[obs["channel"]], set()).add(obs["channel"])
    measured = {j: len(seen.get(j, ())) for j in frozen["base"]}
    unobserved = {j: sorted(set(d["channels"]) - seen.get(j, set())) for j, d in frozen["base"].items()}
    return {"totals": frozen["totals"], "measured_channels": measured, "unobserved": unobserved,
            "outside_base": sorted(outside), "base_digest": frozen["digest"]}


# B01.22 -----------------------------------------------------------------------------------------------
EVENT_ACTION = {"invitation": "listing", "file": "retrieve", "correction": "listing", "award": "listing"}


def route_health(panel, route, checks, at):
    """B01.22 Health per route and event type: its own permission at the check and its own interval."""
    requests = []
    for event, spec in route["events"].items():
        req = {"id": event, "at": at, "resource": spec["resource"], "action": EVENT_ACTION[event]}
        if req["action"] == "listing":
            req["interval_minutes"] = spec["interval_minutes"]
        requests.append(req)
    decisions = {d["id"]: d for d in rights.evaluate(dict(panel, requests=requests))["decisions"]}
    out = {}
    for event, spec in route["events"].items():
        decision = decisions[event]
        ok = sorted(c["minutes_before"] for c in checks if c["event"] == event and c["ok"])
        if decision["status"] != "allow":
            status = "no-permission"
        elif not ok:
            status = "unmeasured"
        elif ok[0] > spec["interval_minutes"]:
            status = "stale"
        else:
            status = "healthy"
        out[event] = {"status": status, "rights": decision["reason"], "age_minutes": ok[0] if ok else None}
    return {"route": route["route"], "events": out}


# B01.23 -----------------------------------------------------------------------------------------------
def investigation_queue(issues, today):
    """B01.23 Every ambiguous office or missing route stays countable as unresolved; gaps in ownership are listed."""
    ids = [i["issue_id"] for i in issues]
    if len(set(ids)) != len(ids):
        raise Rejected("duplicate-issue")
    for issue in issues:
        if not issue["candidates"] or not issue["evidence_gap"]:
            raise Rejected("incomplete-issue", issue_id=issue["issue_id"])
    unassigned = sorted(i["issue_id"] for i in issues if not i.get("investigator"))
    overdue = sorted(i["issue_id"] for i in issues if i["next_review"] < today)
    per = {}
    for issue in issues:
        if issue.get("investigator"):
            per.setdefault(issue["investigator"], []).append(issue["issue_id"])
    return {"unresolved": len(issues), "unassigned": unassigned, "overdue": overdue,
            "overdue_unassigned": sorted(set(unassigned) & set(overdue)),
            "per_investigator": {k: sorted(v) for k, v in sorted(per.items())},
            "issues": {i["issue_id"]: dict(i, digest=digest(i)) for i in issues}}


# B01.24 -----------------------------------------------------------------------------------------------
def freeze_priority(manifest, expected=PRIORITY):
    """B01.24 Freeze the dated 13-target manifest; exact membership and cohort sizes are checked before scoring."""
    members = [m["id"] for m in manifest["members"]]
    missing = sorted(set(expected) - set(members))
    unexpected = sorted(set(members) - set(expected))
    duplicates = sorted({m for m in members if members.count(m) > 1})
    cohorts = {c: sum(m["cohort"] == c for m in manifest["members"]) for c in COHORT_SIZES}
    if not manifest.get("dated"):
        raise Rejected("undated-manifest")
    if missing or unexpected or duplicates:
        raise Rejected("membership-mismatch", missing=missing, unexpected=unexpected, duplicates=duplicates,
                       cohorts=cohorts)
    if cohorts != COHORT_SIZES:
        raise Rejected("cohort-size", cohorts=cohorts)
    body = {"dated": manifest["dated"], "members": sorted(manifest["members"], key=lambda m: m["id"])}
    return dict(body, digest=digest(body))


def may_score(frozen, manifest):
    body = {"dated": manifest["dated"], "members": sorted(manifest["members"], key=lambda m: m["id"])}
    return digest(body) == frozen["digest"]


# B01.25 -----------------------------------------------------------------------------------------------
def rehearse_outage(panel, targets, outage_at):
    """B01.25 With each primary disabled, find an independent check and a permitted, dated fallback."""
    requests = [{"id": t["target"], "at": outage_at, "resource": t["fallback"]["resource"],
                 "action": t["fallback"]["action"]} for t in targets]
    decisions = {d["id"]: d for d in rights.evaluate(dict(panel, requests=requests))["decisions"]}
    out = {}
    for t in targets:
        decision = decisions[t["target"]]
        if t["check"]["root"] == t["primary"]["root"]:
            status, reason = "not-ready", "check-shares-primary-root"
        elif decision["status"] != "allow":
            status, reason = "not-ready", "fallback-" + decision["reason"]
        elif not t["fallback"].get("due"):
            status, reason = "not-ready", "fallback-undated"
        else:
            status, reason = "ready", None
        out[t["target"]] = {"status": status, "reason": reason, "check": t["check"]["route"],
                            "fallback": t["fallback"]["action"], "due": t["fallback"].get("due")}
    return {"targets": out, "ready": sorted(k for k, v in out.items() if v["status"] == "ready")}


# B01-5 ------------------------------------------------------------------------------------------------
def coverage_report(frozen, verified_buyers):
    """B01-5 Unknown departments stay in the reported base; a percentage is withheld while any remain unresolved."""
    known = sum(len(d["buyers"]) for d in frozen["base"].values())
    unresolved = sorted(u for d in frozen["base"].values() for u in d["unresolved"])
    measured = len(set(verified_buyers) & {b for d in frozen["base"].values() for b in d["buyers"]})
    percent = None if unresolved else round(100.0 * measured / known, 1)
    return {"measured": measured, "known_at_least": known, "unresolved": unresolved, "percent": percent}


# B01-exit ---------------------------------------------------------------------------------------------
def exit_reconcile(jurisdictions, cabinet, priority, rehearsal, queue, matrix):
    """B01-exit Each priority route needs an alternative channel, a gap owner and its own amendment test."""
    routes = {}
    owners = {}
    for issue in queue["issues"].values():
        if issue.get("investigator"):
            owners.setdefault(issue["route"], issue["investigator"])
    for member in priority["members"]:
        target = member["id"]
        ready = rehearsal["targets"].get(target, {})
        amend = matrix["matrix"].get(target)
        missing = [name for name, ok in (("alternative-channel", ready.get("status") == "ready"),
                                         ("gap-owner", target in owners),
                                         ("amendment-test", amend is not None)) if not ok]
        routes[target] = {"alternative": ready.get("check"), "gap_owner": owners.get(target),
                          "amendment": amend["amendment"] if amend else None, "missing": missing}
    return {"states": jurisdictions["counts"]["State"], "uts": jurisdictions["counts"]["UT"],
            "central_entries": cabinet["entry_count"], "routes": routes,
            "complete": sorted(t for t, r in routes.items() if not r["missing"]),
            "incomplete": sorted(t for t, r in routes.items() if r["missing"])}
