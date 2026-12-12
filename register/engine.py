"""Public fields come from reviewed catalogue entries or typed observations."""
from dataclasses import dataclass
from datetime import datetime
import re


@dataclass(frozen=True)
class Scope:
    source_id: str
    source: str
    state: str
    buyer_id: str
    buyer: str
    authority_id: str | None
    official: str | None
    proof: str | None
    check_scope: str = "listing"


@dataclass(frozen=True)
class Directory:
    """Trusted code-side roster. Do not construct it from an operator panel."""
    regions: dict[str, str]
    scopes: dict[str, Scope]
    references: dict[str, tuple[str, str]]


def require(ok):
    if not ok:
        raise ValueError("Invalid coverage observation")


def moment(value):
    require(type(value) is str and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])", value))
    require(not value.endswith("-00:00"))
    return datetime.fromisoformat(value)


def unique(items):
    require(type(items) is list and all(type(v) is str for v in items) and len(set(items)) == len(items))
    return set(items)


ROLES = {"notices", "awards", "amendments", "documents", "archive"}


def reconcile(panel):
    """Compare role identities before merging repeated sector classifications."""
    approved = set()
    keys = set()
    for dossier in panel["dossiers"]:
        key = dossier["id"]
        require(type(key) is str and key not in keys)
        keys.add(key)
        roles = unique(dossier["roles"])
        require(roles and roles <= ROLES)
        approved.update((key, role) for role in roles)
    claims = {(c["id"], c["role"]) for c in panel["claims"]}
    return dict(approved=len(approved), claimed=len(claims),
                excess=len(claims - approved), missing=len(approved - claims))


def summarize(attempts, cutoff):
    """A failed refresh never moves the success clock or clears inventory."""
    timed = {}
    for item in attempts:
        t = moment(item["at"])
        result = item["result"]
        code = item.get("status")
        require(t <= cutoff and t not in timed and result in ("success", "failed"))
        if code is not None:
            require(type(code) is int and 100 <= code <= 599 and (200 <= code < 300) == (result == "success"))
        if "retainedCount" in item:
            require(result == "success" and type(item["retainedCount"]) is int and item["retainedCount"] >= 0)
        timed[t] = item
    latest = timed[max(timed)] if timed else {}
    success = next((timed[t] for t in sorted(timed, reverse=True) if timed[t]["result"] == "success"), {})
    return dict(lastAttempt=latest.get("at"), lastSuccess=success.get("at"),
                result=latest.get("result", "unknown"), httpStatus=latest.get("status"),
                retainedCount=success.get("retainedCount"))


def _lag(event, sampled):
    if event is None:
        return None
    start, end = moment(event["visible"]), moment(event["observed"])
    require(start <= end <= sampled)
    return (end - start).total_seconds() / 60


def measure(audit, cutoff):
    if audit is None:
        return "unmeasured", None
    sampled, expires = moment(audit["sampled"]), moment(audit["expires"])
    require(moment(audit["from"]) < moment(audit["to"]) <= sampled <= cutoff and sampled < expires)
    population, collected = unique(audit["reference"]), unique(audit["observed"])
    files = audit.get("files")
    accessible = None
    if files is not None:
        require(type(files) is dict and set(files.values()) <= {"accessible", "restricted"})
        accessible = sum(v == "accessible" for v in files.values())
    if not population:
        return "unmeasured", None
    metrics = {"auditRole": "notices", "from": audit["from"], "to": audit["to"], "sampled": audit["sampled"],
               "matched": len(population & collected), "total": len(population), "accessible": accessible,
               "sourceLagMinutes": _lag(audit.get("notice"), sampled),
               "amendmentLagMinutes": _lag(audit.get("amendment"), sampled)}
    return "stale" if cutoff >= expires else "current", metrics


def _row(directory, dossier, cutoff):
    key = dossier["id"]
    scope = directory.scopes[key]
    stage, permission = dossier["stage"], dossier["permission"]
    require(stage in ("archive", "candidate", "active", "unavailable"))
    require(permission in ("index-only", "link-only", "unreviewed", "mirror"))
    if permission == "index-only":
        permission = "link-only"
    summary = summarize(dossier["attempts"], cutoff)
    require(stage != "active" or summary["lastSuccess"] is not None)
    records = []
    seen = set()
    for record in dossier["records"]:
        rid, checked = record["id"], record["checked"]
        owner, reference = directory.references[rid]
        require(rid not in seen and owner == key and summary["lastSuccess"] is not None)
        require(moment(checked) <= moment(summary["lastSuccess"]))
        seen.add(rid)
        records.append(dict(id=rid, checked=checked, reference=reference))
    retained = summary["retainedCount"]
    require(retained is None or (scope.check_scope == "listing" and retained >= len(records)))
    require(dossier.get("audit") is None or "notices" in dossier["roles"])
    freshness, metrics = measure(dossier.get("audit"), cutoff)
    gaps = []
    if stage != "active":
        gaps.append({"archive": "Archived examples only", "candidate": "No activation",
                     "unavailable": "Channel unavailable"}[stage])
    if summary["result"] == "failed":
        gaps.append("Latest refresh failed")
    if freshness != "current":
        gaps.append("Stale audit" if freshness == "stale" else "Recall unmeasured")
    if metrics and metrics["total"] > metrics["matched"]:
        gaps.append(f'Unmatched reference invitations ({metrics["total"] - metrics["matched"]})')
    issuer = scope.official if scope.proof and scope.proof == dossier.get("issuerProof") else None
    return dict(sourceId=scope.source_id, source=scope.source, state=scope.state,
                buyerId=scope.buyer_id, buyer=scope.buyer, authorityId=scope.authority_id,
                roles=sorted(dossier["roles"]), stage=stage, permission=permission, official=issuer,
                gaps=gaps, checkScope=scope.check_scope, records=sorted(records, key=lambda x: x["id"]),
                freshness=freshness, audit=metrics, **summary)


def _status(rows):
    if not rows:
        return "empty"
    states = set()
    for row in rows:
        # A historical failure is meaningful at the listing level but cannot
        # establish a present regional outage or a current coverage estimate.
        if row["stage"] in ("archive", "candidate"):
            states.add("unverified")
        elif row["stage"] == "unavailable" or row["result"] == "failed":
            states.add("unavailable")
        elif row["freshness"] != "current":
            states.add("unverified")
        else:
            states.add("available")
    return "mixed" if len(states) > 1 else states.pop()


def publish(directory, panel, *, state=None, buyer=None):
    """Project a dated register. Unknown filters never widen the selection."""
    cutoff = moment(panel["asOf"])
    require(re.fullmatch(r"r[1-9][0-9]{0,8}", panel["revision"]))
    check = reconcile(panel)
    require(not check["excess"] and not check["missing"])
    areas = unique(panel["regions"])
    require(areas <= directory.regions.keys())
    if state is not None:
        require(type(state) is str)
        state = state.strip() or None
        if state:
            state = next((area for area in areas if area.casefold() == state.casefold()), state)
    if buyer is not None:
        require(type(buyer) is str)
        buyer = buyer.strip() or None
    rows = []
    for dossier in panel["dossiers"]:
        scope = directory.scopes[dossier["id"]]
        require(type(dossier["verified"]) is bool)
        if not dossier["verified"]:
            continue
        require(scope.state in areas)
        row = _row(directory, dossier, cutoff)
        if (state is None or state == scope.state) and (buyer is None or buyer in (scope.buyer_id, scope.buyer)):
            rows.append(row)
    rows.sort(key=lambda row: (row["state"], row["sourceId"], row["buyerId"]))
    regions = []
    if buyer is None:
        for area in sorted(areas):
            if state is not None and state != area:
                continue
            local = [row for row in rows if row["state"] == area]
            regions.append(dict(state=area, kind=directory.regions[area], status=_status(local),
                                sourceCount=len({row["sourceId"] for row in local})))
    identities = {row["authorityId"] for row in rows}
    return dict(schema=1, mode="offline", revision=panel["revision"], asOf=panel["asOf"],
                sourceCount=len({row["sourceId"] for row in rows}),
                buyerCount=len({row["buyerId"] for row in rows}),
                authorityCount=None if not identities or None in identities else len(identities),
                recordCount=len({r["id"] for row in rows for r in row["records"]}),
                regions=regions, rows=rows)


def operator_contacts(panel, key, *, authorize=None):
    """Local code must authorize the exact dossier. Never called by the API."""
    if not callable(authorize) or authorize(key) is not True:
        raise PermissionError("Access denied")
    rows = [r for r in panel["dossiers"] if r["id"] == key]
    require(len(rows) == 1)
    detail = rows[0].get("internal", {})
    return {k: detail[k] for k in ("owner", "escalation") if type(detail.get(k)) is str}
