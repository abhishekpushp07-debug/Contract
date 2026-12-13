"""Private operations review. Alert delivery is to a local test mailbox only."""
from collections import Counter
from datetime import timedelta, timezone

from policy.model import fields, require, rows
from validators.metadata import utc
from .evidence import BINDING, FEEDS, count, elapsed, match, token

IST = timezone(timedelta(hours=5, minutes=30))
WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _activity(item, now):
    fields(item, "weekday_counts holidays notices reference")
    reference = token(item["reference"])
    day = utc(now).astimezone(IST).date()
    calendar = item["weekday_counts"]
    fields(calendar, " ".join(WEEK))
    for number in calendar.values():
        count(number)
    holidays = item["holidays"]
    require(isinstance(holidays, dict), "Expected holiday reference")
    for key, number in holidays.items():
        require(utc(key + "T00:00:00Z").date().isoformat() == key, "Invalid date")
        count(number)
    observed = item["notices"]
    if observed is not None:
        count(observed)
    date = day.isoformat()
    weekday = WEEK[day.weekday()]
    baseline = holidays.get(date, calendar[weekday])
    return dict(day=date, day_of_week=weekday, calendar="IST", reference=reference,
                basis="holiday" if date in holidays else "weekday", expected=baseline,
                notices=observed, below_baseline=None if observed is None else observed < baseline)


def _documents(items):
    """Count unique references. A failed lookup supplies no evidence of absence."""
    items = rows(items, "documents")
    require(len(items) <= 10_000, "Too many documents")
    seen = set()
    totals = Counter()
    for item in items:
        fields(item, "reference kind result")
        key = token(item["reference"])
        require(key not in seen, "Repeated reference")
        seen.add(key)
        require(item["kind"] in ("boq", "other"), "Unknown document type")
        result = item["result"]
        require(result in ("missing", "gated", "present", "failed", "unknown"), "Bad document result")
        totals[result] += 1
        if result == "missing" and item["kind"] == "boq":
            totals["missing_boq"] += 1
    return dict(referenced=len(items), **{k: totals[k] for k in
                ("missing", "gated", "present", "failed", "unknown", "missing_boq")})


def _cards(values):
    states = rows(values, "cards")
    require(all(state in ("stale", "fresh", "unknown") for state in states),
            "Unknown visible card state")
    return dict(unit="visible_card", total=len(states), stale=states.count("stale"),
                unknown=states.count("unknown"))


def _heartbeat(item, now):
    fields(item, "last_at max_gap_seconds tasks_before tasks_now")
    last = item["last_at"]
    limit = count(item["max_gap_seconds"], 1)
    age = elapsed(last, now) if last is not None else None
    return dict(last_at=last, age_seconds=age, max_gap_seconds=limit,
                tasks_unchanged=count(item["tasks_before"]) == count(item["tasks_now"]),
                missing=age is None or age > limit)


def _review(item, now):
    fields(item, "opened_at acknowledged_at urgent threshold_seconds", "sent_at")
    started = item["opened_at"]
    require(type(item["urgent"]) is bool, "Invalid urgency")
    limit = count(item["threshold_seconds"], 1)
    ack = item["acknowledged_at"]
    if ack is not None:
        elapsed(started, ack)
        elapsed(ack, now)
    if "sent_at" in item:
        elapsed(started, item["sent_at"])
        elapsed(item["sent_at"], now)
    seconds = elapsed(started, now)
    return dict(state="unacknowledged" if ack is None else "acknowledged", elapsed_seconds=seconds,
                threshold_seconds=limit, escalate=item["urgent"] and ack is None and seconds > limit)


def _route(route, feeds, now):
    fields(route, "feed max_silence_seconds monitoring_since on_call", "maintenance")
    feed = route["feed"]
    require(feed in FEEDS, "Unknown route")
    limit = count(route["max_silence_seconds"], 1)
    owner = token(route["on_call"])
    start = route["monitoring_since"]
    elapsed(start, now)
    success = feeds[feed]["last_success"]
    basis = max(start, success["observed_at"]) if success else start
    gap = elapsed(basis, now)
    muted = False
    window = route.get("maintenance")
    if "maintenance" in route:
        fields(window, "start end approved reference")
        require(type(window["approved"]) is bool, "Approval required")
        token(window["reference"])
        require(elapsed(window["start"], window["end"]) > 0, "Need bounded maintenance")
        muted = window["approved"] and window["start"] <= now < window["end"]
    breached = gap > limit
    mailbox = {}
    if breached and not muted:
        mailbox[owner] = [dict(feed=feed, severity="critical", reason="feed_silent", as_of=now)]
    return dict(feed=feed, silence_seconds=gap, max_silence_seconds=limit, since=basis,
                breached=breached, muted=muted, maintenance=window.copy() if window else None,
                local_mailbox=mailbox, dispatched=False)


def review(ops, scope, feeds, now):
    if ops is None:
        return {}
    fields(ops, BINDING, "baseline_rows activity documents cards eligible_rows heartbeat incident route")
    match(ops, scope)
    facts = {}
    if "baseline_rows" in ops:
        baseline = count(ops["baseline_rows"], 1)
        current = feeds["listing"]["latest_rows"]
        facts["row_drift"] = dict(baseline=baseline, current=current,
                                  flagged=None if current is None else abs(current-baseline) * 2 >= baseline)
    if "activity" in ops:
        facts["activity"] = _activity(ops["activity"], now)
    if "documents" in ops:
        facts["documents"] = _documents(ops["documents"])
    if "cards" in ops:
        facts["cards"] = _cards(ops["cards"])
    if "eligible_rows" in ops:
        value = ops["eligible_rows"]
        facts["eligible_rows"] = dict(known=value is not None,
                                      count=count(value) if value is not None else None)
    if "heartbeat" in ops:
        facts["heartbeat"] = _heartbeat(ops["heartbeat"], now)
    if "incident" in ops:
        facts["incident"] = _review(ops["incident"], now)
    if "route" in ops:
        facts["route"] = _route(ops["route"], feeds, now)
    return facts
