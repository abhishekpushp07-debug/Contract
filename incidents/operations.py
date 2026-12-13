"""Secondary incident evidence. Every result is local and advisory."""
from datetime import timedelta

from adapter import TableReader, replay
from policy.model import require
from telemetry.evidence import elapsed, token
from validators.metadata import utc
from .evidence import distinct


def snapshots(scope):
    """Test the installed table reader, retaining only a safe structural regression fixture."""
    shapes = []
    for trace in scope.items("snapshots", 2):
        scope.scoped(trace, "trace_id body_b64")
        job = scope.job(trace["trace_id"], "listing")
        require(job["status"] == 200 and job["outcome"] not in ("login_page", "access_boundary")
                and not scope.boundary, "Need accessible HTML capture")
        profile = scope.health["scope"]
        tenant = {k: profile[k] for k in ("buyer", "source_id", "selector", "tenant")}
        event = next(e for e in scope.health["events"] if e["trace_id"] == trace["trace_id"])
        capture = dict(event["evidence"], source_key=profile["source_key"], url=profile["url"],
                       mime="text/html", body_b64=trace["body_b64"])
        parsed = replay(dict(identity=scope.monitor["identity"], request=dict(tenant, operation="listing"),
                             capture=capture), reader=TableReader())
        require(parsed["status"] == "parsed" and len(parsed["observations"]) == 1,
                "Expected one readable example row")
        row = parsed["observations"][0]
        labels = [f["label"] for f in row["fields"]]
        safe = ("Tender ID", "Title", "Lot", "File role", "Document type", "Documents")
        structure = [label if label in safe else None for label in labels]
        selectors = [label for label in structure if label in ("File role", "Document type")]
        index = labels.index(selectors[0]) if len(selectors) == 1 else None
        match = index is not None and row["fields"][index]["raw"] in ("BOQ", "Drawing", "SBD")
        files = [d for d in row["documents"] if d["anchor"]["url"]]
        passed = bool(match and len(files) == 1 and None not in structure and
                      len(set(structure)) == len(structure) and "Documents" in structure)
        require(not shapes or shapes[-1]["observed_at"] < job["at"], "Ambiguous snapshot order")
        shapes.append(dict(trace_id=job["trace_id"], observed_at=job["at"], sha256=job["sha256"],
                           columns=structure, role_column=index + 1 if index is not None else None,
                           selector=selectors[0] if index is not None else None, passed=passed,
                           credentials_retained=False, redacted_headers=event["redacted_headers"]))
    changed = len(shapes) == 2 and shapes[0]["columns"] != shapes[1]["columns"]
    verified = changed and all(s["passed"] for s in shapes)
    return dict(reader="flat-register-2", snapshots=shapes, changed=changed,
                regression_passed=verified if len(shapes) == 2 else None)


def canary(scope):
    if "canary" not in scope.panel:
        return None
    spec = scope.panel["canary"]
    scope.scoped(spec, "authorization notices checks")
    allowed = distinct(spec["notices"], 5)
    checks = spec["checks"]
    require(type(checks) is list and 0 < len(checks) <= 5 and scope.permitted, "Invalid canary")
    seen = set()
    traces = set()
    for check in checks:
        scope.scoped(check, "notice trace_id")
        job = scope.job(check["trace_id"], "listing")
        notice = token(check["notice"])
        require(notice in allowed and notice not in seen and job["trace_id"] not in traces and
                scope.in_window(job["attempted_at"]) and job["outcome"] == "parsed" and job["rows"] == 1,
                "Canary outside sample or unobserved")
        seen.add(notice)
        traces.add(job["trace_id"])
    return dict(authorization=token(spec["authorization"]), limit=len(allowed),
                observed=len(seen), notices=sorted(seen), traces=sorted(traces), dispatched=0)


def amendments(scope, backfill):
    reconciled = []
    seen = set()
    for amendment in scope.items("amendments", 128):
        scope.scoped(amendment, "notice lot amendment published_at trace_id citation")
        job = scope.job(amendment["trace_id"], "amendments")
        key = tuple(token(amendment[k]) for k in ("notice", "lot", "amendment"))
        published = amendment["published_at"]
        elapsed(published, job["at"])
        require(key not in seen and job["outcome"] == "parsed", "Ambiguous amendment")
        seen.add(key)
        during = bool(backfill and backfill["start"] <= published < backfill["end"])
        reconciled.append(dict(notice=key[0], lot=key[1], amendment=key[2], published_at=published,
                               observed_at=job["at"], trace_id=job["trace_id"], during_outage=during,
                               citation=token(amendment["citation"]), dispatch=False))
    return reconciled


def notices(scope):
    decisions = []
    for alert in scope.items("alerts", 256):
        scope.scoped(alert, "notice lot id status recovered_at")
        require(alert["status"] in ("closed", "open", "unknown"), "Invalid tender state")
        decisions.append(dict(notice=token(alert["notice"]), lot=token(alert["lot"]),
                              id=token(alert["id"]), recovered_at=scope.observed(alert["recovered_at"]),
                              disposition="suppress_historical" if alert["status"] == "closed"
                              else "review_before_delivery", urgent=False))
    if "correction" not in scope.panel:
        return decisions, None
    correction = scope.panel["correction"]
    scope.scoped(correction, "notice lot prior_notice prior_recipients sent_at prior_deadline "
                             "corrected_deadline observed_at citation")
    sent = scope.observed(correction["sent_at"])
    observed = scope.observed(correction["observed_at"])
    elapsed(sent, observed)
    require(utc(correction["prior_deadline"]) != utc(correction["corrected_deadline"]), "Unchanged deadline")
    return decisions, dict(notice=token(correction["notice"]), lot=token(correction["lot"]),
                           prior_notice=token(correction["prior_notice"]), sent_at=sent,
                           prior_deadline=correction["prior_deadline"], citation=token(correction["citation"]),
                           corrected_deadline=correction["corrected_deadline"], observed_at=observed,
                           recipients=sorted(distinct(correction["prior_recipients"], 256)),
                           action="draft_for_review", sent=False)


def exposure(scope):
    sample = scope.items("sample", 1000)
    if not sample:
        return None
    units = set()
    missed = unknown = 0
    for item in sample:
        scope.scoped(item, "notice lot found citation")
        key = token(item["notice"]), token(item["lot"])
        token(item["citation"])
        require(key not in units and (item["found"] is None or type(item["found"]) is bool),
                "Ambiguous sample")
        units.add(key)
        missed += item["found"] is False
        unknown += item["found"] is None
    return dict(missed=missed, evaluated=len(units)-unknown, unknown=unknown,
                source_key=scope.binding["source_key"], unit="sampled_lots", extrapolation=None)


def _quarter(stamp):
    local = utc(stamp) + timedelta(hours=5, minutes=30)
    return local.year, (local.month - 1) // 3 + 1


def recurrence(scope, first, owner, cause):
    prior = []
    ids = {scope.incident}
    for item in scope.items("history", 256):
        scope.scoped(item, "incident feed cause opened_at citation")
        token(item["citation"])
        token(item["cause"])
        require(item["feed"] in ("listing", "amendments", "documents"), "Unknown prior feed")
        key = token(item["incident"])
        require(key not in ids and elapsed(item["opened_at"], first) > 0, "Ambiguous prior episode")
        ids.add(key)
        if (_quarter(first) == _quarter(item["opened_at"]) and cause and
                cause["code"] == item["cause"] and cause["feed"] == item["feed"]):
            prior.append(key)
    if not cause:
        return None
    actions = []
    if prior:
        actions = (["review_official_link_refresh", "monitor_expiry"] if cause["code"] == "expired_link"
                   else ["add_regression_fixture", "monitor_selector"])
    return dict(cause=cause["code"], owner=owner, previous=sorted(prior), occurrences=len(prior)+1,
                period="opening_quarter_IST", actions=actions)
