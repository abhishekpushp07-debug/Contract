"""Aggregate scoped fetch, parser and activity evidence without inferring coverage."""
from policy.model import require, rows
from .evidence import (BOUNDARY, FEEDS, PARSER_FAILURES, SUCCESS, bind, bounded,
                       elapsed, events_for, token)
from .operations import review


def _ratio(n, total):
    return dict(count=n, total=total, percent=round(100 * n / total, 2) if total else None)


def _summarize(events, now):
    latest = None
    outage = None
    intervals = []
    empty = login = 0
    for job in events:
        attempted = job["attempted_at"]
        result = job["outcome"]
        if result in ("timeout", "unreachable", "server_error"):
            outage = outage or attempted
        elif outage is not None:
            intervals.append(dict(start=outage, recovered_at=attempted, seconds=elapsed(outage, attempted)))
            outage = None
        empty = empty + 1 if result in ("empty_render", "confirmed_empty") else 0
        login = login + 1 if result == "login_page" else 0
        if result in SUCCESS:
            evidence = job["evidence"]
            if latest is None or evidence["observed_at"] > latest["observed_at"]:
                latest = dict(evidence, rows=job["rows"], trace_id=job["trace_id"])
    if outage is not None:
        intervals.append(dict(start=outage, recovered_at=None, seconds=elapsed(outage, now)))
    return dict(attempts=len(events), latest_attempt=events[-1]["attempted_at"] if events else None,
                latest_outcome=events[-1]["outcome"] if events else "unobserved",
                latest_rows=events[-1]["rows"] if events else None, last_success=latest,
                age_seconds=elapsed(latest["observed_at"], now) if latest else None,
                parse_success=_ratio(sum(e["outcome"] in SUCCESS for e in events),
                                     sum(e["status"] == 200 for e in events)),
                empty_streak=empty, login_streak=login, repeated_login=login >= 2,
                transport_outages=intervals)


def _incidents(events, operations):
    issues = []
    for job in events:
        result = job["outcome"]
        if result in SUCCESS or result == "not_modified":
            continue
        if result in BOUNDARY:
            kind = "access"
        elif result in PARSER_FAILURES:
            kind = "parser"
        else:
            kind = "refresh"
        issues.append(dict(kind=kind, reason=result, feed=job["feed"], trace_id=job["trace_id"]))
    if operations.get("row_drift", {}).get("flagged"):
        issues.append(dict(kind="volume", reason="row_drift", feed="listing"))
    if operations.get("activity", {}).get("below_baseline"):
        issues.append(dict(kind="volume", reason="below_baseline", feed="listing"))
    documents = operations.get("documents", {})
    for key, kind in (("missing", "attachment"), ("gated", "access"), ("failed", "refresh")):
        if documents.get(key):
            issues.append(dict(kind=kind, reason="document_" + key, feed="documents",
                               count=documents[key]))
    if operations.get("heartbeat", {}).get("missing"):
        issues.append(dict(kind="worker", reason="missing_heartbeat"))
    if operations.get("route", {}).get("breached"):
        issues.append(dict(kind="silence", reason="feed_silent", feed=operations["route"]["feed"]))
    if operations.get("incident", {}).get("escalate"):
        issues.append(dict(kind="escalation", reason="unacknowledged"))
    return issues


def observe_source_run(metrics):
    """Evaluate a finite batch for one approved summary scope. No network or state changes."""
    bounded(metrics)
    profile, scope = bind(metrics)
    events = events_for(metrics, profile, scope)
    feeds = {name: _summarize([e for e in events if e["feed"] == name], metrics["now"])
             for name in FEEDS}
    operations = review(metrics.get("operations"), scope, feeds, metrics["now"])
    require(events or operations, "Missing observations")
    issues = _incidents(events, operations)
    log_count = None
    if "fetch_log" in metrics:
        values = rows(metrics["fetch_log"], "fetch_log")
        for value in values:
            token(value)
        log_count = len(values)
    last = feeds["listing"]["last_success"]
    basis = "parsed_comparison" if "comparison" in metrics else "reported_metrics"
    return dict(evidence_basis=basis, revision=metrics.get("comparison", {}).get("revision"),
                scope=dict(scope, buyer=profile["buyer"], tenant=profile["tenant"],
                           source_id=profile["source_id"], normalization_version=metrics["normalization_version"],
                           review=metrics["access"]["reference"]),
                dimensions=dict(source=profile["source_id"], adapter=metrics["adapter_version"]),
                as_of=metrics["now"], feeds=feeds, events=events, incidents=issues,
                last_successful_listing_at=last["observed_at"] if last else None,
                denial_rate=_ratio(sum(e["outcome"] in BOUNDARY for e in events), len(events)),
                operations=operations, fetch_log_count=log_count,
                trace_policy=dict(percent=1, retain_critical=True, bodies_retained=False),
                warnings=sorted({issue["reason"] for issue in issues}),
                retention="summary", fetch_allowed=False, publish_allowed=False, live=False,
                withdrawals=[], feed_release="held")
