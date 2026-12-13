"""Validate scoped jobs, source evidence and recorder inputs before replay."""
from datetime import date, time, datetime, timezone, timedelta
import re

from identity.model import key
from indexing.model import bounded, integer, string
from policy.model import fields, require, rows
from validators.metadata import stamp, utc
from watches import replay as match


def identifier(value):
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", string(value, 128)), "Invalid ID")
    return value


def instant(value):
    dt = utc(value)
    require(1900 <= dt.year <= 9900, "Unsupported year")
    return dt


def alert_key(tenant, subscriber, channel, tender, lot, at):
    """Match the canonical C078 identity across retries, watch rules and mirrors."""
    for part in tenant, subscriber, tender, lot:
        identifier(part)
    require(channel in ("local", "email", "sms"), "Unknown channel")
    instant(at)
    return key("alert", tenant, subscriber, channel, tender, lot, at)


def _list(value, limit, minimum=0):
    require(minimum <= len(rows(value, "records")) <= limit, "Invalid record count")
    return value


def validate_scope(intent):
    bounded(intent)
    fields(intent, "tenant source issuer host access transport channel as_of policy subscriptions jobs",
           "receipts updates spend_paise")
    for name in "tenant source".split():
        identifier(intent[name])
    require(intent["access"] == "public" and intent["transport"] == "recorder", "Unsupported scope")
    require(intent["channel"] in ("local", "email", "sms"), "Unknown channel")
    instant(intent["as_of"])
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 &.,()-]*", string(intent["issuer"], 80)),
            "Invalid public issuer")
    require(re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}",
                         string(intent["host"], 253)), "Static issuer host required")
    p = intent["policy"]
    fields(p, "per_minute retry_seconds max_attempts offset sms_limit advance", "digest quiet")
    integer(p["per_minute"], 1, 1000)
    integer(p["retry_seconds"], 1, 3600)
    integer(p["max_attempts"], 1, 10)
    integer(p["offset"], -720, 840)
    integer(p["sms_limit"], 1, 480)
    require(p["advance"] in ("urgent", "normal"), "Invalid urgency rule")
    if "quiet" in p:
        start, end = _list(p["quiet"], 2, 2)
        require(start != end, "Ambiguous quiet period")
    for clock in p.get("quiet", []) + ([p["digest"]] if "digest" in p else []):
        require(re.fullmatch(r"[0-9]{2}:[0-9]{2}", string(clock, 5)), "Expected HH:MM")
        time.fromisoformat(clock)
    if "spend_paise" in intent:
        integer(intent["spend_paise"], 0, 10**12)
    subscriptions = {}
    for route in _list(intent["subscriptions"], 256, 1):
        fields(route, "subscriber consent_at", "revoked_at invalid_at")
        subscriber = identifier(route["subscriber"])
        consent = instant(route["consent_at"])
        for k in ("revoked_at", "invalid_at"):
            if k in route:
                require(consent <= instant(route[k]), "Invalid consent history")
        require(subscriber not in subscriptions, "Ambiguous subscription")
        subscriptions[subscriber] = route
    return subscriptions


def _job(intent, job):
    fields(job, "subscriber tender lot at version evidence kind path expires_at runs",
           "previous deadline original service temporary_link available_at")
    k = alert_key(intent["tenant"], job["subscriber"], intent["channel"],
                  job["tender"], job["lot"], job["at"])
    identifier(job["evidence"])
    integer(job["version"])
    require(instant(job["at"]) < instant(job["expires_at"]) and job["at"] <= intent["as_of"],
            "Invalid event window")
    if "available_at" in job:
        require(instant(job["available_at"]) >= instant(job["at"]), "Invalid hold")
    path = string(job["path"], 384)
    require(re.fullmatch(r"(?:/[A-Za-z0-9_-][A-Za-z0-9._-]*)+", path), "Static source path required")
    if "temporary_link" in job:
        base = "https://" + intent["host"] + path
        require(re.fullmatch(re.escape(base) + r"\?session=[A-Za-z0-9_-]+",
                             string(job["temporary_link"], 1024)), "Unrecognized transient reference")
    required = {"deadline": {"previous", "deadline"}, "correction": {"previous", "deadline", "original"},
                "reminder": {"deadline"}, "outage": {"service"}}
    kind = string(job["kind"])
    require(kind in required and required[kind] == job.keys() & {"previous", "deadline", "original", "service"},
            "Incomplete or contradictory event")
    if "deadline" in job:
        instant(job["deadline"])
    if "previous" in job:
        require(instant(job["previous"]) != instant(job["deadline"]), "Unchanged deadline")
    if "original" in job:
        identifier(job["original"])
    if "service" in job:
        require(job["service"] in ("documents", "listing", "search"), "Unknown outage scope")
    return k


def _history(intent, jobs):
    # Preserve independent, possibly newer effective versions even without recipient jobs.
    versions = {}
    for u in _list(intent.get("updates", []), 512):
        fields(u, "tender lot version at evidence")
        identifier(u["evidence"])
        pair = identifier(u["tender"]), identifier(u["lot"])
        require(instant(u["at"]) <= instant(intent["as_of"]), "Future revision")
        versions.setdefault(pair, set()).add((u["at"], integer(u["version"])))
    deadlines, previous = {}, {}
    for j in jobs.values():
        pair = j["tender"], j["lot"]
        if j["kind"] != "outage":
            versions.setdefault(pair, set()).add((j["at"], j["version"]))
            slot = pair, j["version"]
            # All recipients share the published revision. Reminders cite only its new close.
            require(deadlines.setdefault(slot, j["deadline"]) == j["deadline"], "Conflicting deadlines")
            if "previous" in j:
                require(previous.setdefault(slot, j["previous"]) == j["previous"], "Conflicting prior deadlines")
        if j["kind"] == "correction":
            prior = jobs.get(j["original"])
            require(prior and prior["kind"] in ("deadline", "correction")
                    and all(prior[f] == j[f] for f in ("subscriber", "tender", "lot"))
                    and prior["at"] < j["at"] and prior["version"] < j["version"]
                    and any(prior[f] != j[f] for f in ("previous", "deadline")),
                    "Unresolved original alert")
    history = {}
    for pair, values in versions.items():
        ordered = sorted(values)
        require(all(t < u and v <= w for (t, v), (u, w) in zip(ordered, ordered[1:])),
                "Contradictory version history")
        history[pair] = ordered
    return history


def prepare(intent, subscriptions):
    jobs, runs, receipts = {}, {}, {}
    for job in _list(intent["jobs"], 256, 1):
        k = _job(intent, job)
        require(job["subscriber"] in subscriptions, "Unknown subscription")
        require(k not in jobs, "Duplicate event identity")
        jobs[k] = job
        for run in _list(job["runs"], 32):
            fields(run, "at outcome", "provider_id")
            require(instant(run["at"]) >= instant(job["at"]) and run["at"] <= intent["as_of"],
                    "Worker outside history")
            require(run["outcome"] in ("accepted", "timeout", "timeout_after_acceptance", "unavailable", "invalid_recipient"),
                    "Unknown recorder response")
            require(("provider_id" in run) == (run["outcome"] == "accepted"), "Invalid acknowledgement")
            if "provider_id" in run:
                identifier(run["provider_id"])
            require(runs.setdefault((run["at"], k), run) == run, "Conflicting worker attempts")
    require(len(runs) <= 2048, "Too many attempts")
    for receipt in _list(intent.get("receipts", []), 2048):
        fields(receipt, "key attempt provider_id at result")
        k = identifier(receipt["key"])
        require(k in jobs, "Unknown alert")
        integer(receipt["attempt"], 1, 10)
        identifier(receipt["provider_id"])
        require(instant(receipt["at"]) <= instant(intent["as_of"]), "Future receipt")
        result = receipt["result"]
        require(result in ("accepted", "delivered", "bounced"), "Unknown receipt")
        require(receipts.setdefault((k, result), receipt) == receipt, "Conflicting receipt")
    return jobs, runs, receipts, _history(intent, jobs)


def zone(policy):
    return timezone(timedelta(minutes=policy["offset"]))


def cutoff(day: date, policy):
    return datetime.combine(day, time.fromisoformat(policy["digest"]), zone(policy))


def quiet(at, policy):
    if "quiet" not in policy:
        return False
    start, end = map(time.fromisoformat, policy["quiet"])
    now = instant(at).astimezone(zone(policy)).time()
    return start <= now < end if start < end else now >= start or now < end


def schedule(job, policy):
    at = instant(job["at"])
    due = job.get("available_at", job["at"])
    advance = "previous" in job and job["previous"] > job["deadline"]
    if advance and policy["advance"] == "urgent":
        queue = "urgent"
    elif "digest" in policy:
        queue = "digest"
        end = cutoff(at.astimezone(zone(policy)).date(), policy)
        if end <= at:
            end += timedelta(days=1)
        due = max(due, stamp(end.astimezone(timezone.utc)))
    else:
        queue = "immediate"
    return dict(queue=queue, due_at=due, advance=advance, advance_rule=policy["advance"])


def from_watch(panel, alert_id, *, source, issuer, host, path, version, expires_at):
    """Build a recorder input from one fresh, public C078 deadline match."""
    report = match(panel)
    selected = [a for a in report["alerts"] if a["id"] == alert_id]
    require(len(selected) == 1, "No eligible watch alert")
    alert = selected[0]
    # A coalesced event can contain changes no eligible watch selected.
    closing = {m["watch"] for m in alert["matches"] if "submission" in m["selected"]}
    active = [w for w in report["watches"] if w["watch"] in closing
              and not w["paused"] and "submission" in w["kinds"]]
    require(active, "No active watch selected submission")
    citations = [s for s in alert["sources"] if s["source"] == source]
    require(len(citations) == 1 and "submission" in alert["kinds"], "Unresolved deadline evidence")
    require(not any(e["tender"] == alert["tender"] and e["lot"] == alert["lot"]
                    and e["at"] > alert["at"] for e in panel["events"]), "Later lot observation")
    scope = report["scope"]
    route = active[0]["route"]
    change = alert["changes"]["submission"]
    job = dict(subscriber=scope["subscriber"], tender=alert["tender"], lot=alert["lot"], at=alert["at"],
               available_at=max(report["as_of"], alert["due_at"]), evidence=citations[0]["evidence"],
               kind="deadline", version=version, previous=change["from"], deadline=change["to"],
               path=path, expires_at=expires_at, runs=[])
    policy = dict(offset=route["offset"], advance="normal", sms_limit=320, per_minute=10,
                  retry_seconds=60, max_attempts=3)
    for field in ("digest", "quiet"):
        if field in route:
            policy[field] = route[field]
    subscription = {k: route[k] for k in ("consent_at", "revoked_at", "invalid_at") if k in route}
    intent = dict(tenant=scope["tenant"], source=source, issuer=issuer, host=host, channel=alert["channel"],
                  access="public", transport="recorder", as_of=report["as_of"], jobs=[job],
                  policy=policy, subscriptions=[dict(subscription, subscriber=scope["subscriber"])])
    prepare(intent, validate_scope(intent))
    return intent
