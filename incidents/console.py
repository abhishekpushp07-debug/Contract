"""Fold one source's retained incident history into a dated private decision."""
from copy import deepcopy
import json

from policy.model import fields, require
from telemetry.evidence import FEEDS, PARSER_FAILURES, elapsed, token
from . import operations
from .documents import Inventory
from .evidence import Evidence, failed


def _repair(scope, first, feeds):
    if "repair" not in scope.panel:
        return None, None
    repair = scope.panel["repair"]
    scope.scoped(repair, "triaged_at repaired_at replayed_at citation", "edit_at verified_trace replay_start replay_end")
    triaged, repaired, replayed = (repair[key] for key in ("triaged_at", "repaired_at", "replayed_at"))
    elapsed(first, triaged)
    elapsed(triaged, repair.get("edit_at", repaired))
    elapsed(repair.get("edit_at", repaired), repaired)
    elapsed(repaired, replayed)
    elapsed(replayed, scope.now)
    require(repaired > first, "No affected interval")
    if "replay_start" in repair or "replay_end" in repair:
        require(repair.get("replay_start") == first and repair.get("replay_end") == repaired,
                "Replay does not match the failure window")
    backfill = dict(start=first, end=repaired, feeds=feeds, replayed_at=replayed,
                    citation=token(repair["citation"]), historical_dispatch=False,
                    accepted=scope.permitted and scope.in_window(replayed))
    result = dict(triaged_at=triaged, repaired_at=repaired, edit_at=repair.get("edit_at"),
                  verified_at=None, seconds_to_verified=None, verified_trace=None)
    if "verified_trace" in repair:
        job = scope.job(repair["verified_trace"])
        require(job["ok"] and job["feed"] in feeds and job["attempted_at"] >= replayed,
                "Unverified repair")
        if backfill["accepted"] and scope.in_window(job["attempted_at"]):
            result.update(verified_trace=job["trace_id"], verified_at=job["ready"],
                          seconds_to_verified=elapsed(triaged, job["ready"]))
    return result, backfill


def _trend(scope, feed, last, after, settings):
    window, ttl, minimum = (settings[key] for key in ("window_minutes", "ttl_minutes", "checks"))
    successes = []
    stable_at = None
    for event in scope.events.values():
        if event["feed"] != feed or not event["ok"] or event["attempted_at"] <= last:
            continue
        if after and event["attempted_at"] < after:
            continue
        if successes and elapsed(successes[-1], event["at"]) > ttl * 60:
            successes.clear()
            stable_at = None
        successes.append(event["at"])
        if len(successes) >= minimum and elapsed(successes[0], successes[-1]) >= window * 60:
            stable_at = stable_at or event["ready"]
    stable = stable_at is not None and elapsed(successes[-1], scope.now) <= ttl * 60
    return dict(settings, successes=len(successes), stable=stable, stable_since=stable_at if stable else None,
                first_at=successes[0] if successes else None, last_at=successes[-1] if successes else None)


def _diagnose(scope, failures, shape):
    # Superseding a boundary changes which later checks qualify, never the
    # kind of failure observed when the incident began.
    if scope.last_boundary is not None or scope.review["retrieval"] in ("withdrawn", "blocked"):
        return "policy_access_review", None
    if shape["regression_passed"]:
        old, new = shape["snapshots"]
        changed = scope.job(new["trace_id"])
        if (old["selector"] != new["selector"] and changed["outcome"] == "template_changed"
                and scope.job(old["trace_id"])["ok"]):
            return "parser", dict(code="file_role_label_changed", feed="listing",
                                  old_selector=old["selector"], new_selector=new["selector"],
                                  impact="attachment_roles_unreadable", trace_id=new["trace_id"])
    if any(f["outcome"] in PARSER_FAILURES for f in failures):
        return "parser", None
    for job in failures:
        if job.get("expired_link_review"):
            return "document", dict(code="expired_link", feed="documents",
                                    impact="file_unavailable", trace_id=job["trace_id"],
                                    citation=job["expired_link_review"])
    if all(j["feed"] == "documents" for j in failures):
        return "document", None
    return "route_failure", None


def _projection(scope):
    if "projection" not in scope.panel:
        return None
    item = scope.panel["projection"]
    scope.scoped(item, "previous_count trace_id")
    count = item["previous_count"]
    job = scope.job(item["trace_id"], "listing")
    require(type(count) is int and 0 <= count <= 1_000_000_000 and failed(job),
            "Expected failed projection")
    return dict(preserved=count, deleted=0, writes_frozen=True, trace_id=job["trace_id"])


def _evaluate(scope):
    panel = scope.panel
    owner = token(panel["owner"]) if panel.get("owner") is not None else None
    inventory = Inventory(scope)
    events = list(scope.events.values())
    failures = [job for job in events if failed(job)]
    failures.extend(dict(at=at, feed="documents", status=None, outcome="missing_from_inventory")
                    for at in inventory.missing.values())
    require(failures, "Need recorded failure evidence")
    first = min(j["at"] for j in failures)
    if "alert_at" in panel:
        elapsed(first, panel["alert_at"])
        elapsed(panel["alert_at"], scope.now)
    feeds = sorted({j["feed"] for j in failures})
    repair, replay = _repair(scope, first, feeds)
    after = replay["replayed_at"] if replay and replay["accepted"] else None
    shapes = operations.snapshots(scope)
    classification, cause = _diagnose(scope, failures, shapes)
    notices, correction = operations.notices(scope)
    settings = panel.get("trend", dict(window_minutes=30, ttl_minutes=60, checks=2))
    fields(settings, "window_minutes ttl_minutes checks")
    for key, maximum in (("window_minutes", 10080), ("ttl_minutes", 10080), ("checks", 256)):
        require(type(settings[key]) is int and (2 if key == "checks" else 1) <= settings[key] <= maximum,
                "Invalid monitoring threshold")

    gaps = inventory.reconcile(after, settings["ttl_minutes"])
    lots = sorted({(item["notice"], item["lot"], item["revision"]) for item in gaps})
    unresolved = [item for item in gaps if item["unresolved"]]
    blockers = []
    if owner is None:
        blockers.append("unassigned_escalation")
    if not scope.permitted:
        blockers.append("source_owner_review")
    if not repair or not repair["verified_at"] or not after:
        blockers.append("verification_missing")
    if replay and any(f["at"] >= replay["end"] for f in failures):
        blockers.append("failure_after_repair")
    if inventory.unknown_extent:
        blockers.append("document_extent_unknown")
    if any(not item["manifest_supplied"] for item in gaps):
        blockers.append("manifest_required")
    if unresolved:
        blockers.append("unresolved_files")
    # All jobs share one route and adapter release. Repeated captures of the
    # same representation on the same feed share a single regression result.
    template_changes = {(f["feed"], f["sha256"]) for f in failures if f["outcome"] == "template_changed"}
    tested = set()
    if shapes["regression_passed"]:
        old, new = (scope.job(item["trace_id"]) for item in shapes["snapshots"])
        if old["ok"] and new["outcome"] == "template_changed":
            tested.add((new["feed"], new["sha256"]))
    if shapes["regression_passed"] is False or not template_changes <= tested:
        blockers.append("regression_required")
    if correction:
        blockers.append("correction_review")
    trends = {}
    coverage = {}
    for feed in FEEDS:
        reliable = [job["at"] for job in events if job["feed"] == feed and job["ok"]
                    and (feed != "documents" or not gaps or "receipt" in job)]
        state = "observed" if reliable else "unknown"
        if reliable and elapsed(reliable[-1], scope.now) > settings["ttl_minutes"] * 60:
            state = "stale"
        if feed in feeds:
            last = max(j["at"] for j in failures if j["feed"] == feed)
            trend = trends[feed] = _trend(scope, feed, last, after, settings)
            if not trend["stable"]:
                blockers.append(feed + "_monitoring")
            state = "degraded"
        coverage[feed] = dict(state=state, last_reliable_at=max(reliable, default=None))

    recovered = None
    if not blockers:
        recovered = max([repair["verified_at"]] + [trend["stable_since"] for trend in trends.values()]
                        + [gap["verified_since"] for gap in gaps])
        for feed in feeds:
            coverage[feed]["state"] = "recovered"

    public_scope = {k: scope.health["scope"][k] for k in ("source_key", "buyer", "source_id", "tenant", "selector")}
    safe_keys = ("notice", "lot", "revision", "role", "document", "first_failure", "last_failure",
                 "reason", "last_reliable_at", "rechecked_at", "stale", "unresolved")
    public = dict(scope=public_scope, as_of=scope.now, first_known_failure=first, affected_feeds=feeds,
                  coverage=coverage, affected_lots=[dict(notice=n, lot=l, revision=r) for n, l, r in lots],
                  documents=[{k: g[k] for k in safe_keys} for g in gaps],
                  extent="reported_only", gap_visible=bool(blockers), unresolved_files=len(unresolved),
                  recovered_at=recovered, live=False)
    return dict(incident=scope.incident, public=public, owner=owner, escalate=owner is None,
                classification=classification, status="open" if blockers else "closed",
                alert_at=panel.get("alert_at"), blockers=blockers, review=scope.review,
                next_step="source_owner_review" if not scope.permitted else
                          ("review_evidence" if blockers else "retain_recovery_record"),
                health=scope.health, file_gaps=gaps,
                file_checks=[job for job in events if "file" in job],
                manifests=[inventory.manifests[k] for k in sorted(inventory.manifests)],
                projection=_projection(scope), regression=shapes, canary=operations.canary(scope),
                repair=repair, replay=replay, amendments=operations.amendments(scope, replay),
                alerts=notices, correction=correction, trends=trends, root_cause=cause,
                exposure=operations.exposure(scope), recurrence=operations.recurrence(scope, first, owner, cause),
                warnings=sorted(set(blockers + scope.health["warnings"])), live=False, publish_allowed=False,
                fetch_allowed=False, writes_allowed=False, dispatch_allowed=False, withdrawals=[])


def handle(source_incident):
    """Return an independent offline snapshot. Reject malformed or contradictory evidence."""
    return deepcopy(_evaluate(Evidence(source_incident)))


def validate(source_incident, decision):
    """Recompute from the supplied evidence, checking types as well as values."""
    def encode(obj):
        return json.dumps(obj, allow_nan=False, sort_keys=True, ensure_ascii=False)
    require(encode(handle(source_incident)) == encode(decision), "Incident decision mismatch")
    return True
