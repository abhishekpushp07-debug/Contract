"""Join each restored intent to the current transport log and deletion ledger."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from budget.model import code, fields
from dispatch import deliver
from dispatch.evidence import instant
from policy.model import require
from revisions.model import digest
from validators.metadata import stamp

from .checks import items


def _utc(local):
    # This bounded handoff supports only offset-free, issuer-local Indian timestamps.
    parsed = datetime.fromisoformat(local)
    require(parsed.tzinfo is None, "Unexpected issuer offset")
    return stamp(parsed.replace(tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc))


def _address(message, channel):
    return (message["version"], message["subscriber"], channel)


def _verify_job(job, event, host):
    source = event["citations"]["deadline"]
    require(event["zone"]["name"] == "Asia/Kolkata" and event["alert"] is True
            and job["tender"] == event["reference"] and job["lot"] == event["scope"]["lot"]
            and job["at"] == event["known_at"] and job["kind"] == ("reminder" if event["revision"] == 1 else "deadline")
            and job["deadline"] == _utc(event["facts"]["deadline"])
            and job["evidence"] == source["id"]
            and "https://" + host + job["path"] == source["receipt"]["url"],
            "Alert lost its evidence binding")
    if job["kind"] == "deadline":
        prior = event["material"]["deadline"]["before"]
        require(prior and _utc(prior) == job["previous"], "Wrong previous deadline")


def reconcile(p, snapshot, issues):
    scope, tail = p["scope"], p["tail"]
    intent = tail["dispatch"]
    require(intent["tenant"] == scope["tenant"] and intent["source"] == scope["source_id"]
            and intent["channel"] == "email" and intent["as_of"] == tail["through"]
            and intent["policy"]["offset"] == 330 and "updates" not in intent,
            "Dispatch scope or cutoff mismatch")
    require(all("temporary_link" not in job for job in items(intent["jobs"], 256)), "Static references only")
    # The outbox has no rows for amendments without recipients. Feed the
    # entire verified lot timeline into the recorder so each worker checks
    # freshness at its own instant, including retries and the final cutoff.
    updates = [dict(tender=e["reference"], lot=e["scope"]["lot"], version=e["revision"],
                    at=e["known_at"], evidence=e["event_id"]) for e in snapshot["events"]]
    history = deliver(dict(intent, updates=updates))
    latest = max(u["version"] for u in history["updates"])
    routes = {row["subscriber"]: row for row in intent["subscriptions"]}
    deleted = {}
    for entry in items(tail["deletions"], 256):
        fields(entry, "subscriber at")
        watcher = code(entry["subscriber"])
        require(watcher in routes and watcher not in deleted and
                instant(routes[watcher]["consent_at"]) <= instant(entry["at"]) <= instant(tail["through"]),
                "Unbound deletion request")
        deleted[watcher] = entry["at"]

    events = {e["event_id"]: e for e in snapshot["events"]}
    expected = {(events[row["event"]]["revision"], row["watcher"], row["channel"]): events[row["event"]]
                for row in snapshot["alerts"]}
    require(set(routes) == {a[1] for a in expected}, "Unexpected subscription scope")
    audit = {}
    duplicates = 0
    known = set()
    for row in items(tail["transport_audit"], 256):
        fields(row, "key provider_ids")
        k = code(row["key"])
        require(k not in audit, "Ambiguous transport register")
        providers = [code(v) for v in items(row["provider_ids"], 32)]
        duplicates += max(0, len(providers) - 1)
        if set(providers) & known:
            issues.append("shared_provider_receipt")
        known.update(providers)
        audit[k] = providers
    decisions, ready = [], []
    for message in history["messages"]:
        event = expected.pop(_address(message, intent["channel"]), None)
        require(event, "Unrecognized pending intent")
        _verify_job(message, event, intent["host"])
        key = message["key"]
        provider_id = message.get("provider_id")
        reported = audit.pop(key, None)
        status = message["status"]
        matched = reported == ([provider_id] if provider_id else [])
        if not matched or status == "reconcile":
            issues.append("unreconciled_transport")
        removal = deleted.get(message["subscriber"])
        if removal and any(attempt["at"] >= removal for attempt in message["attempts"]):
            issues.append("attempt_after_deletion")
        if removal:
            action = "deleted"
        elif matched and provider_id:
            action = "suppress_prior_acceptance"
        elif matched and status == "queued" and not message["attempts"]:
            require(event["revision"] == latest, "Stale recovered candidate")
            action = "candidate"
            ready.append(key)
        else:
            action = "hold"
        decisions.append(dict(key=key, revision=event["revision"], status=status, action=action, matched=matched,
                              provider_id=provider_id, receipts=message["receipts"],
                              accepted_at=message.get("accepted_at"), attempts=len(message["attempts"])))
    if duplicates:
        issues.append("duplicate_delivery")
    if audit or expected:
        issues.append("incomplete_outbox_reconciliation")
    return dict(decisions=decisions, latest_revision=latest, duplicate_deliveries=duplicates,
                deletions_applied=len(deleted), active_routes=sum(
                    k not in deleted and all(row.get(t, "Z") > tail["through"] for t in ("revoked_at", "invalid_at"))
                    for k, row in routes.items()),
                audit_sha256=digest(tail["transport_audit"]), recorder_sha256=digest(history),
                production_sends=history["production_sends"]), ready
