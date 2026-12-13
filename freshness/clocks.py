"""UTC interval arithmetic. A poll only bounds the transition it observes."""
from datetime import datetime, timezone
import re

from policy.model import fields, require
from registry.model import day, items, key
from sampling.design import IST, number
from validators.metadata import stamp

CLOCK = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                   r"(?:Z|[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00))")


def instant(value, cutoff=None):
    require(type(value) is str and CLOCK.fullmatch(value) and not value.endswith("-00:00"),
            "An explicit timezone and whole seconds are required")
    dt = datetime.fromisoformat(value)
    require(1900 <= dt.year <= 9900, "Unsupported year")
    dt = dt.astimezone(timezone.utc)
    require(cutoff is None or dt <= cutoff, "Observation after cutoff")
    return dt


def local_day(dt):
    return dt.astimezone(IST).date().isoformat()


def require_observation_day(units, source, day_ist):
    """A reviewed source can still have a reserved or unsampled calendar day."""
    require(source + "@" + day_ist in units, "Source observation outside selected development days")


def gap(start, end):
    if start is None or end is None:
        return None
    require(start <= end, "Reversed stage clocks")
    return int((end - start).total_seconds())


def printed(dt):
    return stamp(dt) if dt else None


def emergence(event, now, units):
    """Validate a single visibility episode, retaining unavailable polls."""
    last = first = transition = None
    previous = None
    seen = set()
    unavailable = []
    for poll in items(event["probes"], 128):
        fields(poll, "at reference result")
        at = instant(poll["at"], now)
        require_observation_day(units, event["source"], local_day(at))
        ref = key(poll["reference"])
        require(ref not in seen and (previous is None or previous < at), "Repeated or unordered probe")
        seen.add(ref)
        previous = at
        result = poll["result"]
        if result == "absent":
            require(first is None, "Split reappearing changes into separate episodes")
            last = at
        elif result == "present":
            first = first or at
        elif result == "transition":
            require(first is None, "A transition must be independently recorded at first display")
            transition = first = at
        else:
            require(result == "unavailable", "Unknown observation")
            unavailable.append(stamp(at))

    publisher = event.get("publisher")
    issuer = published_day = None
    if "publisher" in event:
        fields(publisher, "reference", "at date")
        require(("at" in publisher) != ("date" in publisher), "Select publisher time precision")
        require(key(publisher["reference"]) not in seen, "Independent probe required")
        if "at" in publisher:
            issuer = instant(publisher["at"], now)
            published_day = local_day(issuer)
        else:
            published_day = day(publisher["date"])
            require(published_day <= local_day(now), "Future publisher date")
        require_observation_day(units, event["source"], published_day)
    anchor = local_day(first) if first else published_day
    require(anchor in (None, event["day"]), "Event outside sampled day")
    if transition:
        basis = "independent_transition"
    elif first:
        basis = "interval" if last else "positive_only"
    else:
        basis = "missing"
    lower = transition or last
    display_gap = None
    warnings = []
    if unavailable:
        warnings.append("probe_unavailable")
    if issuer and first:
        if issuer <= first:
            display_gap = dict(minimum_seconds=gap(issuer, max(lower, issuer)) if lower else None,
                               maximum_seconds=gap(issuer, first), attribution="publisher_to_display")
        else:
            warnings.append("publisher_after_observation")
    assigned_by = "first_seen" if first else "issuer" if published_day else "register_evidence"
    result = dict(basis=basis, day_basis=assigned_by, last_absent_at=printed(last), first_seen_at=printed(first),
                  exact_visible_at=printed(transition), uncertainty_seconds=gap(lower, first),
                  probes=event["probes"], unavailable_at=unavailable, publisher=publisher,
                  publisher_at=printed(issuer), publisher_basis="issuer_record" if publisher else None,
                  source_display_gap=display_gap)
    return result, lower, first, warnings


def latency(lower, first, endpoint):
    """A minimum can be known without an upper bound. An absence alone is insufficient."""
    if endpoint is None or first is None:
        return None
    if lower == first:
        exact = gap(first, endpoint)
        return dict(minimum_seconds=exact, maximum_seconds=exact, maximum_exclusive=False)
    require(lower is None or endpoint > lower, "Stage contradicts confirmed absence")
    return dict(minimum_seconds=gap(min(first, endpoint), endpoint),
                maximum_seconds=gap(lower, endpoint), maximum_exclusive=lower is not None)


def clocks(log, now, lower, first, warnings):
    fields(log, "source tender lot version evidence reference worker_offset_seconds",
           "fetched_at indexed_at published_at")
    key(log["reference"])
    skew = log["worker_offset_seconds"]
    if skew is None:
        warnings.append("worker_clock_unknown")
    elif number(skew, -86400, 86400):
        warnings.append("worker_clock_skew")
    names = ("fetched_at", "indexed_at", "published_at")
    times = [instant(log[name], now) if name in log else None for name in names]
    if skew != 0:
        times = [None] * 3
    known = [t for t in times if t]
    require(known == sorted(known), "Reversed stage clocks")
    if known and lower:
        require(known[0] > lower or known[0] == lower == first, "Stage before source visibility")
    fetch, index, published = times
    return dict(worker=log, fetched_at=printed(fetch), indexed_at=printed(index),
                published_at=printed(published), published_ist=published.astimezone(IST).isoformat() if published else None,
                fetch_to_index_seconds=gap(fetch, index),
                index_to_publication_seconds=gap(index, published),
                visibility_to_publication=latency(lower, first, published)), times


def refresh_windows(records, sources, units):
    results = {}
    for record in items(records, 512):
        fields(record, "source stated_seconds reference updates")
        sid = key(record["source"])
        require(sid in sources and sid not in results, "Unknown or repeated source refresh history")
        stated = number(record["stated_seconds"], 1, 31_536_000)
        refs = {key(record["reference"])}
        ticks = []
        for update in items(record["updates"], 1024):
            fields(update, "at reference")
            at = instant(update["at"])
            require_observation_day(units, sid, local_day(at))
            require(not ticks or ticks[-1] < at, "Invalid refresh sequence")
            require(key(update["reference"]) not in refs, "Repeated refresh observation")
            refs.add(update["reference"])
            ticks.append(at)
        intervals = [gap(a, b) for a, b in zip(ticks, ticks[1:])]
        results[sid] = dict(stated_seconds=stated, reference=record["reference"], n=len(intervals),
                            observed_min_seconds=min(intervals, default=None),
                            observed_max_seconds=max(intervals, default=None),
                            exceeded=sum(s > stated for s in intervals), delivery_guarantee=False)
    return results
