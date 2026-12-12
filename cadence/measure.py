"""Publisher observations and access limits are distinct inputs."""
from datetime import date
import re
from statistics import median

from policy.model import fields, require, rows
from .core import MINUTE, clock, code, count, stamp


def _timestamps(records, field):
    times = []
    for record in rows(records, "events"):
        fields(record, field, "processed_at")
        if "processed_at" in record:
            clock(record["processed_at"])
        times.append(clock(record[field]))
    return sorted(times)


def refresh(args):
    fields(args, "events")
    times = _timestamps(args["events"], "refreshed_at")
    require(len(times) >= 2 and len(set(times)) == len(times), "Need distinct refreshes")
    gaps = [(end - start) // MINUTE for start, end in zip(times, times[1:])]
    return dict(intervals_minutes=gaps, native_minutes=median(gaps))


def peak_hour(times):
    """Maximum arrivals in any half-open rolling hour. Input must be sorted."""
    peak = left = 0
    for right, current in enumerate(times):
        while current - times[left] >= 60 * MINUTE:
            left += 1
        peak = max(peak, right - left + 1)
    return peak


def frequency(args):
    fields(args, "polls hourly_cap")
    limit = count(args["hourly_cap"])
    polls = _timestamps(args["polls"], "due_at")
    require(polls, "Need proposed polls")
    peak = peak_hour(polls)
    return dict(hourly_cap=limit, peak_polls=peak, permitted=peak <= limit)


def visibility(args):
    fields(args, "published visible_at")
    published = args["published"]
    seen = [clock(t) for t in rows(args["visible_at"], "visible_at")]
    first = min(seen) if seen else None
    lag = None
    if published is None:
        precision = "unknown"
    elif isinstance(published, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", published):
        date.fromisoformat(published)
        precision = "day"
    else:
        at = clock(published)
        precision = "minute"
        published = stamp(at)
        if first is not None:
            require(first >= at, "Conflicting publication and visibility clocks")
            lag = (first - at) // MINUTE
    return dict(published=published, precision=precision,
                first_visible=stamp(first) if first else None, publication_lag_minutes=lag)


def health(args, source):
    """An empty successful read advances coverage without implying a publication."""
    fields(args, "monitored_since as_of interval_minutes idle_minutes reads publications")
    start, now = clock(args["monitored_since"]), clock(args["as_of"])
    require(start <= now, "Reversed coverage window")
    interval = count(args["interval_minutes"], 1)
    threshold = count(args["idle_minutes"], 1)
    reads = {}
    for read in rows(args["reads"], "reads"):
        fields(read, "at valid reference")
        at = clock(read["at"])
        require(start <= at <= now and at not in reads, "Invalid read time")
        require(type(read["valid"]) is bool, "Need an explicit read status")
        reads[at] = (read["valid"], code(read["reference"]))
    published = [clock(t) for t in rows(args["publications"], "publications")]
    require(all(start <= t <= now for t in published), "Publication outside window")
    last = max((t for t, (valid, _) in reads.items() if valid), default=None)
    age = (now - (last or start)) // MINUTE
    state = "stalled" if age > interval else ("current" if last else "unknown")
    activity = "unknown"
    if state == "current":
        quiet = (now - max(published, default=start)) // MINUTE
        if quiet >= threshold:
            activity = "idle"
        elif published:
            activity = "active"
    alert = None
    if state == "stalled":
        alert = dict(source=source.copy(), interval_minutes=interval, overdue_minutes=age - interval,
                     last_valid=stamp(last) if last else None, reference=reads[last][1] if last else None)
    return dict(activity=activity, listing_health=state,
                minutes_since_valid=age if last else None, alert=alert)


def timing(args):
    fields(args, "due_at started_at", "finished_at processed_at")
    due, start = clock(args["due_at"]), clock(args["started_at"])
    require(due <= start, "Request started before it was due")
    finish = clock(args["finished_at"]) if "finished_at" in args else None
    if finish:
        require(start <= finish, "Request ended before it started")
    if "processed_at" in args:
        require((finish or start) <= clock(args["processed_at"]), "Invalid processing time")
    return dict(queue_minutes=(start - due) // MINUTE,
                fetch_minutes=(finish - start) // MINUTE if finish else None)


def observations(records):
    """Keep genuine date precision and never generate visibility from polling."""
    observed = {}
    for row in rows(records, "observations"):
        fields(row, "id published visible_at")
        key = code(row["id"])
        require(key not in observed, "Repeated observation")
        observed[key] = visibility(dict(published=row["published"], visible_at=row["visible_at"]))
    return observed


def band(args):
    fields(args, "observations")
    data = observations(args["observations"])
    require(data, "Supply the observation set")
    timed = [v for v in data.values() if v["publication_lag_minutes"] is not None]
    lags = sorted(v["publication_lag_minutes"] for v in timed)
    times = [v["first_visible"] for v in timed]
    n = len(lags)
    return dict(total=len(data), count=n, unknown=len(data) - n,
                from_visible=min(times, default=None), to_visible=max(times, default=None),
                p50_minutes=lags[(n - 1) // 2] if n else None,
                p90_minutes=lags[(n * 9 - 1) // 10] if n else None)
