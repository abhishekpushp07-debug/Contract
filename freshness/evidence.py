"""Join validated source-health and delivery records without borrowing another route's clocks."""
from datetime import datetime, time, timedelta
from urllib.parse import urlsplit

from dispatch import deliver
from policy.model import fields, require
from registry.model import items, key
from sampling.design import IST, digest, number
from telemetry import observe_source_run

from .clocks import gap, instant, latency, local_day, printed, require_observation_day


def identity(row):
    return (key(row["source"]), key(row["tender"]), key(row["lot"]),
            number(row["version"], 1, 2**31 - 1))


def outages(panels, tenant, sources, units, now):
    histories = {}
    for panel in items(panels, 128):
        fields(panel, "identity access adapter_version normalization_version now jobs")
        for job in items(panel["jobs"], 256):
            fields(job, "source_key selector url feed trace_id attempted_at status", "response indexed_at")
        report = observe_source_run(panel)
        scope = report["scope"]
        source = scope["source_id"]
        require(source in sources and source not in histories
                and scope["tenant"] == tenant and scope["url"] == sources[source]["route"]
                and scope["buyer"] in sources[source]["buyers"] and instant(report["as_of"]) == now,
                "Unmatched health history")
        # A health check can enter a transport interval even without a response.
        # Processing and indexing are separate worker steps.
        for attempt in report["events"]:
            require_observation_day(units, source, local_day(instant(attempt["attempted_at"])))
            if attempt["evidence"]:
                for field in ("observed_at", "fetched_at"):
                    require_observation_day(units, source, local_day(instant(attempt["evidence"][field])))
        histories[source] = dict(buyer=scope["buyer"], feeds=report["feeds"],
                                 reference=scope["review"], sha256=digest(panel))
    return histories


def impact(history, event, lower, first, times, now):
    if history is None or history["buyer"] != event["buyer"]:
        return None
    feed = "amendments" if event["kind"] == "amendment" else "listing"
    info = history["feeds"][feed]
    if not info["attempts"]:
        return None
    day = datetime.combine(datetime.fromisoformat(event["day"]), time.min, IST)
    start = lower or day
    # A visible item can still be unreachable for the collector. Stop at the
    # earliest known worker step, retaining the independent observation interval.
    worker = next((t for t in times if t), None)
    end = max(first, worker or first) if first else max(day + timedelta(days=1), start, worker or start)
    affected = []
    for interval in info["transport_outages"]:
        since = instant(interval["start"])
        recovered = interval["recovered_at"]
        starts_in_time = since <= end if first else since < end
        if starts_in_time and (recovered is None or start < instant(recovered)):
            affected.append(dict(interval, observed_until=printed(now) if not recovered else recovered))
    return dict(feed=feed, reference=history["reference"], sha256=history["sha256"],
                window_start=printed(start), window_end=printed(end), overlaps=affected)


def notifications(intents, subscriber, tenant, sources, events, units, now):
    """Receive C079 recorder inputs, never claimed delivery times or unverified exports."""
    messages = {k: {} for k in events}
    seen, recorded_keys = set(), set()
    for intent in items(intents, 128):
        require(type(intent) is dict, "Recorder input required")
        for job in items(intent.get("jobs"), 256):
            require(type(job) is dict and "temporary_link" not in job, "Static evidence only")
        report = deliver(intent)
        scope = report["scope"]
        sid, channel = scope["source"], scope["channel"]
        require(sid in sources and scope["tenant"] == tenant
                and scope["host"] == urlsplit(sources[sid]["route"]).hostname
                and instant(report["as_of"]) == now and (sid, channel) not in seen,
                "Recorder outside sampled scope")
        seen.add((sid, channel))
        # Standalone revisions can suppress jobs. Each must be in scope.
        # Alert queues, retries and confirmations may follow on a later day.
        for revision in report["updates"]:
            require_observation_day(units, sid, local_day(instant(revision["at"])))
        pin = digest(intent)
        for message in report["messages"]:
            ident = identity(dict(message, source=sid))
            require(ident in events and channel not in messages[ident]
                    and message["subscriber"] == subscriber
                    and message["kind"] in ("deadline", "correction")
                    and events[ident]["kind"] == "amendment"
                    and message["evidence"] == events[ident]["evidence"],
                    "Unmatched or repeated amendment alert")
            require(message["key"] not in recorded_keys, "Repeated canonical alert")
            recorded_keys.add(message["key"])
            messages[ident][channel] = message, pin
    return messages


def receipt(message, pin, lower, first, times):
    accepted = instant(message["accepted_at"]) if "accepted_at" in message else None
    delivered = instant(message["received_at"]) if message["status"] == "delivered" else None
    _, index, published = times
    attempts = [instant(a["at"]) for a in message["attempts"]]
    if attempts:
        for t in times:
            gap(t, attempts[0])
        if lower:
            require(attempts[0] > lower or attempts[0] == lower == first, "Attempt before visibility")
    return dict(alert_key=message["key"], recorder_sha256=pin, status=message["status"],
                attempts=len(attempts), additional_attempts=max(0, len(attempts) - 1),
                accepted_at=printed(accepted), delivered_at=printed(delivered),
                accepted_ist=accepted.astimezone(IST).isoformat() if accepted else None,
                delivery="confirmed" if delivered else "bounced" if message["status"] == "bounced" else "unknown",
                visibility_to_acceptance=latency(lower, first, accepted),
                visibility_to_delivery=latency(lower, first, delivered),
                index_to_acceptance_seconds=gap(index, accepted),
                publication_to_acceptance_seconds=gap(published, accepted),
                publication_to_delivery_seconds=gap(published, delivered),
                acceptance_to_delivery_seconds=gap(accepted, delivered))
