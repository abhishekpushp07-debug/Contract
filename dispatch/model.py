"""Replay worker checks and signed-off caller evidence against a local recorder."""
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from policy.model import require
from validators.metadata import stamp
from .evidence import cutoff, instant, prepare, quiet, schedule, validate_scope, zone


ACTIVE = ("queued", "held", "retry")


def _message(intent, job, prior):
    policy = intent["policy"]

    def local(value):
        t = instant(value).astimezone(zone(policy))
        return t.isoformat(sep=" ", timespec="seconds" if t.second else "minutes")

    kind = job["kind"]
    official = "https://" + intent["host"] + job["path"]
    internal = f'/?tender={job["tender"]}&lot={job["lot"]}'
    subject = f'{job["tender"]} Lot {job["lot"]}'
    parts = []
    if kind == "outage":
        subject += " service notice"
        parts.append(f'{intent["source"]} {job["service"]} service unavailable')
    elif kind == "reminder":
        subject += " reminder"
        parts.append("Closes " + local(job["deadline"]))
    else:
        if prior:
            subject += " correction"
            parts.append(f'Corrects {prior["key"]} (receipt {prior["provider_id"]})')
            parts.append(f'Previously shown {local(prior["previous"])} to {local(prior["deadline"])}')
        else:
            subject += " closing change"
        parts.append("Old " + local(job["previous"]) + " / New " + local(job["deadline"]))
    parts.extend([intent["issuer"], official, internal])
    sms = intent["channel"] == "sms"
    body = " | ".join([subject, *parts]) if sms else "\n".join(parts)
    if sms and len(body) > policy["sms_limit"]:
        return None
    return dict(subject=subject, body=body, characters=len(body), channel=intent["channel"],
                issuer=intent["issuer"], official=official, internal=internal)


def _block(job, route, history, at):
    if job["at"] < route["consent_at"]:
        return "no_consent"
    for field, label in (("revoked_at", "unsubscribed"), ("invalid_at", "invalid_route")):
        if field in route and route[field] <= at:
            return label
    if at >= job["expires_at"] or ("deadline" in job and at >= job["deadline"]):
        return "expired"
    if job["kind"] != "outage":
        versions = history[job["tender"], job["lot"]]
        if any(t <= at and v > job["version"] for t, v in versions):
            return "superseded"
    return None


def _bind(mapping, record, provider_id):
    require(record.get("provider_id", provider_id) == provider_id and
            mapping.setdefault(provider_id, record["key"]) == record["key"],
            "Receipt belongs to another send")
    record["provider_id"] = provider_id


def _reconcile(record, receipt, mapping):
    attempts = record["attempts"]
    at = receipt["at"]
    require(len(attempts) == receipt["attempt"] and attempts[-1]["at"] <= at
            and record["status"] in ("accepted", "reconcile"), "Stale or contradictory receipt")
    _bind(mapping, record, receipt["provider_id"])
    result = receipt["result"]
    if result == "accepted":
        require(record.get("accepted_at", at) == at, "Conflicting acceptance time")
        record["accepted_at"] = at
    else:
        record["received_at"] = at
        if result == "delivered":
            accepted = record.get("accepted_at")
            record["delay_seconds"] = int((instant(at) - instant(accepted)).total_seconds()) if accepted else None
    record["status"] = result
    record["receipts"].append(receipt)


def _record(intent, job, row, run, message, mapping):
    policy = intent["policy"]
    sequence = len(row["attempts"]) + 1
    attempt = dict(run, key=row["key"], attempt=sequence, transport="recorder", message=message)
    row["attempts"].append(attempt)
    row.pop("retry_at", None)
    outcome = run["outcome"]
    if outcome == "accepted":
        _bind(mapping, row, run["provider_id"])
        row.update(status="accepted", accepted_at=run["at"])
    elif outcome in ("timeout", "timeout_after_acceptance"):
        row.update(status="reconcile")
    elif outcome == "invalid_recipient" or sequence >= policy["max_attempts"]:
        row.update(status="failed", reason="permanent" if outcome == "invalid_recipient" else "attempt_limit")
    else:
        retry = stamp(instant(run["at"]) + timedelta(seconds=policy["retry_seconds"]))
        if retry >= min(job["expires_at"], job.get("deadline", job["expires_at"])):
            row.update(status="expired", reason="retry_outside_window")
        else:
            row.update(status="retry", retry_at=retry)


def _worker(intent, jobs, records, subscriptions, history, mapping, window, k, run):
    job, row = jobs[k], records[k]
    at = run["at"]
    blocked = _block(job, subscriptions[job["subscriber"]], history, at)
    check = dict(at=at, queue=row["schedule"]["queue"], consent_checked=True, attempted=False)
    row["checks"].append(check)
    if row["status"] not in ACTIVE:
        check["result"] = row["status"]
        return
    if blocked:
        row["status"] = blocked
        row.pop("retry_at", None)
    elif at < row["schedule"]["due_at"]:
        row["status"] = "held"
    elif quiet(at, intent["policy"]):
        row["status"] = "held"
        check["result"] = "quiet"
        return
    elif "retry_at" in row and at < row["retry_at"]:
        row["status"] = "retry"
    else:
        prior = records.get(job.get("original"))
        if prior and prior["status"] != "delivered":
            row["status"] = "held"
            check["result"] = "await_original"
            return
        message = _message(intent, job, prior)
        now = instant(at)
        window[:] = [t for t in window if now - t < timedelta(minutes=1)]
        if message is None:
            row["status"] = "template_overflow"
        elif len(window) >= intent["policy"]["per_minute"]:
            row["status"] = "queued"
            check["result"] = "rate_limited"
            return
        else:
            _record(intent, job, row, run, message, mapping)
            window.append(now)
            check["attempted"] = True
    check["result"] = row["status"]


def _digest(policy, now, messages):
    local = instant(now).astimezone(zone(policy))
    day = timedelta(days=1)
    boundary = cutoff(local.date(), policy)
    if boundary > local:
        boundary -= day

    def interval(start):
        end = start + day
        keys = [r["key"] for r in messages if r["schedule"]["queue"] == "digest"
                and start <= instant(r["at"]) < end]
        return dict(start=start.isoformat(), end=end.isoformat(), keys=keys)

    return dict(closed=interval(boundary - day), next=interval(boundary))


def _metrics(intent, messages):
    total = len(messages)
    delivered = sum(m["status"] == "delivered" for m in messages)
    bounced = sum(m["status"] == "bounced" for m in messages)
    attempts = sum(len(m["attempts"]) for m in messages)
    attempted = sum(bool(m["attempts"]) for m in messages)
    result = dict(channel=intent["channel"], jobs=total, attempts=attempts,
                  accepted=sum("accepted_at" in m for m in messages), delivered=delivered,
                  queued=sum(m["status"] == "queued" for m in messages),
                  bounced=bounced, bounce_denominator=attempted,
                  bounce_percent=str(round(Decimal(100 * bounced) / attempted, 2)) if attempted else None)
    if "spend_paise" in intent:
        spend = intent["spend_paise"]
        result["cost"] = dict(spend_paise=spend, unit="delivered message", denominator=delivered,
                              inr_per_delivery=(str((Decimal(spend) / (100 * delivered)).quantize(
                                  Decimal("0.01"), rounding=ROUND_HALF_UP)) if delivered else None))
    return result


def deliver(intent):
    """Replay one bounded source and channel cohort. No external provider exists."""
    subscriptions = validate_scope(intent)
    jobs, runs, receipts, history = prepare(intent, subscriptions)
    now, policy = intent["as_of"], intent["policy"]
    records = {}
    for k, job in sorted(jobs.items(), key=lambda item: (item[1]["at"], item[0])):
        plan = schedule(job, policy)
        public = {f: v for f, v in job.items() if f not in ("temporary_link", "runs")}
        records[k] = dict(public, key=k, schedule=plan, attempts=[], checks=[], receipts=[],
                          status="held" if plan["due_at"] > now else "queued")

    # Arrival order cannot grant extra attempts or let late observations regress delivery.
    events = [(at, 0, k, run) for (at, k), run in runs.items()]
    events.extend((r["at"], 1 if result == "accepted" else 2, k, r) for (k, result), r in receipts.items())
    mapping, window = {}, []
    for at, phase, k, item in sorted(events, key=lambda x: x[:3]):
        if phase == 0:
            _worker(intent, jobs, records, subscriptions, history, mapping, window, k, item)
        else:
            _reconcile(records[k], item, mapping)
    for k, row in records.items():
        if row["status"] in ACTIVE:
            blocked = _block(jobs[k], subscriptions[row["subscriber"]], history, now)
            if blocked:
                row.update(status=blocked)
                row.pop("retry_at", None)
            elif row["schedule"]["due_at"] > now or quiet(now, policy):
                row["status"] = "held"
            elif "original" in row and records[row["original"]]["status"] != "delivered":
                row["status"] = "held"
            elif row["status"] == "held":
                row["status"] = "retry" if "retry_at" in row else "queued"
    messages = list(records.values())
    result = dict(scope={name: intent[name] for name in ("tenant", "source", "issuer", "host", "channel")},
                  as_of=now, transport="recorder", production_sends=0, messages=messages, policy=policy,
                  updates=sorted(intent.get("updates", []), key=lambda x: (x["at"], x["tender"], x["lot"], x["evidence"])),
                  reconcile=[m["key"] for m in messages if m["status"] == "reconcile"],
                  metrics=_metrics(intent, messages),
                  warning="Offline replay only. Caller must verify publisher, permissions, consent and receipts.")
    if "digest" in policy:
        result["digest"] = _digest(policy, now, messages)
    return result
