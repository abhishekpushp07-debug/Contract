"""Scope checks and projection of local observations into safe operational events."""
from hashlib import sha256
import json
import re

from drift import diagnose
from policy.model import fields, require, rows
from rights.schema import canonical_origin
from sources.onboarding import evaluate
from validators.metadata import headers, utc

MAX_BYTES = 4 * 1024 * 1024
FEEDS = ("listing", "amendments", "documents")
SUCCESS = ("parsed", "confirmed_empty")
PARSER_FAILURES = ("exception", "unreadable", "template_changed", "empty_render", "incomplete")
BOUNDARY = ("permission_denied", "login_page", "access_boundary")
CLOCKS = ("observed_at", "fetched_at", "processed_at")
BINDING = "source_key selector url"


def bounded(value):
    """Limit caller objects before serializing, including repeated references."""
    remaining = MAX_BYTES

    def visit(item, depth):
        nonlocal remaining
        remaining -= 1
        require(depth <= 24 and remaining >= 0, "Input too large")
        if type(item) is dict:
            require(len(item) <= 256, "Too many fields")
            for key, child in item.items():
                require(type(key) is str, "Expected text field name")
                visit(key, depth + 1)
                visit(child, depth + 1)
        elif type(item) is list:
            require(len(item) <= 100_000, "Too many rows")
            for child in item:
                visit(child, depth + 1)
        elif type(item) is str:
            remaining -= len(item)
            require(remaining >= 0, "Input too large")
        else:
            require(item is None or type(item) is bool or
                    (type(item) is int and item.bit_length() <= 63), "Unsupported value")

    visit(value, 0)
    require(len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()) <= MAX_BYTES,
            "Input too large")


def token(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.+-]{0,79}", value),
            "Expected a short identifier")
    return value


def count(value, minimum=0):
    require(type(value) is int and minimum <= value <= 1_000_000_000, "Invalid count")
    return value


def elapsed(start, end):
    interval = int((utc(end) - utc(start)).total_seconds())
    require(interval >= 0, "Reversed clocks")
    return interval


def match(record, scope):
    require(all(record[k] == v for k, v in scope.items()), "Observation outside route")


def bind(metrics):
    """Require one exact, cited profile and an explicit summary-retention choice."""
    fields(metrics, "identity access adapter_version normalization_version now",
           "jobs comparison operations fetch_log")
    utc(metrics["now"])
    token(metrics["adapter_version"])
    token(metrics["normalization_version"])
    if "operations" in metrics:
        require(isinstance(metrics["operations"], dict), "Expected operations object")
    identity = metrics["identity"]
    fields(identity, "candidates links")
    require(len(rows(identity["candidates"], "candidates")) == 1 and
            len(rows(identity["links"], "links")) == 1, "One identity per run")
    profiles = evaluate(identity)["profiles"]
    require(len(profiles) == 1, "Expected official route evidence")
    profile = profiles[0]
    for k in ("source_id", "buyer", "tenant", "selector"):
        token(profile[k])
    canonical_origin(profile["url"])
    require(len(profile["url"]) <= 2048, "Route too long")
    elapsed(profile["evidence"]["observed_at"], metrics["now"])
    scope = {k: profile[k] for k in BINDING.split()}
    access = metrics["access"]
    fields(access, BINDING + " retention reference")
    match(access, scope)
    token(access["reference"])
    require(access["retention"] == "summary", "Summary review required")
    require(("jobs" in metrics) != ("comparison" in metrics), "Supply one observation mode")
    return profile, scope


def _transport(status):
    if status in ("timeout", "unreachable"):
        return status
    require(type(status) is int and 100 <= status <= 599, "Invalid HTTP status")
    if status in (401, 403):
        return "permission_denied"
    if status == 429:
        return "rate_limited"
    if status >= 500:
        return "server_error"
    if status == 304:
        return "not_modified"
    return "http_error"


def _parse(job, now):
    evidence = job["response"]
    fields(evidence, "observed_at fetched_at processed_at sha256 result", "rows")
    digest = evidence["sha256"]
    require(isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest), "Invalid digest")
    elapsed(job["attempted_at"], evidence["fetched_at"])
    elapsed(evidence["observed_at"], evidence["processed_at"])
    elapsed(evidence["fetched_at"], evidence["processed_at"])
    elapsed(evidence["processed_at"], now)
    result = evidence["result"]
    require(result in SUCCESS + PARSER_FAILURES + ("login_page", "access_boundary", "maintenance"),
            "Invalid parser outcome")
    if result in SUCCESS:
        size = count(evidence.get("rows"))
        require((result == "confirmed_empty") == (size == 0), "Unconfirmed row count")
    else:
        require("rows" not in evidence, "Failed parse cannot establish count")
    return result


def project(job, scope, now):
    fields(job, BINDING + " feed trace_id attempted_at status",
           "response headers indexed_at visible_at delivered_at")
    match(job, scope)
    require(job["feed"] in FEEDS, "Unknown feed")
    elapsed(job["attempted_at"], now)
    trace = job["trace_id"]
    require(isinstance(trace, str) and re.fullmatch(r"[a-f0-9]{32}", trace)
            and trace != "0" * 32, "Invalid trace")
    status = job["status"]
    result = _transport(status)
    require(("response" in job) == (status == 200), "Missing or conflicting parser evidence")
    if status == 200:
        result = _parse(job, now)
    evidence = job.get("response", {})
    stages = [dict(stage="acquisition", trace_id=trace)]
    if status == 200:
        stages.append(dict(stage="parser", trace_id=trace))
    index = alert = None
    if "indexed_at" in job:
        require(result == "parsed", "Cannot index failed or empty response")
        elapsed(evidence["processed_at"], job["indexed_at"])
        elapsed(job["indexed_at"], now)
        index = elapsed(evidence["fetched_at"], job["indexed_at"])
        stages.append(dict(stage="index", trace_id=trace))
    if "visible_at" in job or "delivered_at" in job:
        require(result == "parsed" and job["feed"] == "amendments" and
                "visible_at" in job and "delivered_at" in job, "Incomplete delivery evidence")
        elapsed(job["visible_at"], evidence["fetched_at"])
        elapsed(evidence["processed_at"], job["delivered_at"])
        elapsed(job["delivered_at"], now)
        alert = dict(seconds=elapsed(job["visible_at"], job["delivered_at"]),
                     basis="visible_to_delivered", visible_at=job["visible_at"],
                     delivered_at=job["delivered_at"])
        stages.append(dict(stage="delivery", trace_id=trace))

    # Neither unreviewed header names nor values are diagnostic fields.
    supplied = headers(job.get("headers", {}))
    redacted = {key: "[redacted]" for key in ("authorization", "cookie") if key in supplied}
    critical = result not in (*SUCCESS, "not_modified")
    selected = int(sha256(trace.encode()).hexdigest(), 16) % 100 == 0
    sample = "critical" if critical else ("sampled" if selected else "omitted")
    detail = None
    if sample != "omitted":
        detail = dict(stage_count=len(stages), headers_removed=len(supplied),
                      fetch_seconds=elapsed(job["attempted_at"], evidence["fetched_at"]) if evidence else None,
                      processing_seconds=elapsed(evidence["fetched_at"], evidence["processed_at"])
                      if evidence else None)
    return dict(feed=job["feed"], attempted_at=job["attempted_at"], status=status,
                outcome=result, trace_id=trace, stages=stages, sample=sample, detail=detail,
                redacted_headers=redacted, headers_removed=len(supplied),
                evidence={k: evidence[k] for k in (*CLOCKS, "sha256")} if evidence else None,
                rows=evidence.get("rows"), acquisition_to_index_seconds=index, amendment_lag=alert)


def _compare(metrics, profile, scope):
    """Parse two original byte sequences through the scoped drift reader."""
    pair = metrics["comparison"]
    fields(pair, "baseline current revision")
    token(pair["revision"])
    request = {k: profile[k] for k in ("buyer", "source_id", "tenant", "selector")}
    check = dict(pair, identity=metrics["identity"], request=dict(request, operation="listing"),
                 retention="summary")
    report = diagnose({"checks": [check]})["checks"][0]
    events = []
    for position in ("baseline", "current"):
        sample = report[position]
        source = sample["source"]
        match(source, scope)
        require(sample["declared"] == "text/html" or position == "current", "Need HTML baseline")
        require(source["parser_version"] == metrics["adapter_version"] and
                source["normalization_version"] == metrics["normalization_version"],
                "Reader release mismatch")
        status = sample["http_status"]
        trace = sha256(json.dumps([scope, source["sha256"], source["observed_at"]],
                                  sort_keys=True).encode()).hexdigest()[:32]
        job = dict(scope, feed="listing", trace_id=trace, attempted_at=source["fetched_at"],
                   status=status)
        codes = sorted({issue["code"] for issue in sample["issues"]})
        if status == 200:
            state = sample["state"]
            response = {k: source[k] for k in (*CLOCKS, "sha256")}
            if sample["accepted"]:
                result = "confirmed_empty" if state == "confirmed_empty" else "parsed"
                response["rows"] = sample["statistics"]["rows"]
            elif state in ("access_boundary", "maintenance"):
                result = state
            elif set(codes) & {"layout_changed", "header_changed", "missing_landmark",
                               "missing_column", "duplicate_column"}:
                result = "template_changed"
            elif state == "unconfirmed_empty":
                result = "empty_render"
            else:
                result = "unreadable" if state in ("unreadable", "class_mismatch") else "incomplete"
            job["response"] = dict(response, result=result)
        event = project(job, scope, metrics["now"])
        event.update(issues=codes, disposition="accept" if sample["accepted"] else "quarantine",
                     response_sha256=source["sha256"])
        elapsed(source["processed_at"], metrics["now"])
        events.append(event)
    return events


def events_for(metrics, profile, scope):
    if "comparison" in metrics:
        events = _compare(metrics, profile, scope)
    else:
        jobs = rows(metrics["jobs"], "jobs")
        require(len(jobs) <= 256, "Too many jobs")
        events = [project(job, scope, metrics["now"]) for job in jobs]
    seen = set()
    prior = {}
    observations = set()
    for event in events:
        trace = event["trace_id"]
        require(trace not in seen, "Repeated job")
        seen.add(trace)
        feed = event["feed"]
        attempt = event["attempted_at"]
        require(profile["evidence"]["observed_at"] <= attempt, "Job predates route")
        require(attempt > prior.get(feed, ""), "Require ordered distinct attempts per feed")
        prior[feed] = attempt
        if event["evidence"]:
            observed = event["evidence"]["observed_at"]
            require(observed >= profile["evidence"]["observed_at"], "Observation predates route")
            key = (feed, observed)
            require(key not in observations, "Ambiguous observation time")
            observations.add(key)
    return events
