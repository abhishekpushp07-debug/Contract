"""Simulate reserved live leases against ordered, ready archive work."""
from collections import deque
from datetime import UTC, datetime, timedelta

from cadence.core import clock, count, stamp
from policy.model import fields, require, rows
from .journal import notice


def _arrival(change, floor):
    fields(change, "visible_at row", "changed_at")
    visible = clock(change["visible_at"]).astimezone(UTC)
    record, first, last = notice(change["row"])
    # A month or day is eligible if it may intersect the scan.
    published = (datetime.fromisoformat(record["published"]).astimezone(UTC)
                 if record["precision"] == "instant" else None)
    if "changed_at" in change:
        event = clock(change["changed_at"]).astimezone(UTC)
        possible = published <= event if published is not None else first <= event.date()
        require(possible and event <= visible, "Invalid edit time")
    elif published is not None:
        event = published
        require(event <= visible, "Publication after visibility")
    else:
        require(first <= visible.date(), "Publication after visibility")
        event = min(visible, datetime.combine(last, datetime.max.time(), UTC))
    return visible, event, record, first >= floor


def dispatch(work, schedule, journal, plan):
    """Each archive lease takes one attempt. Unused live slots stay reserved."""
    queue = deque(work)
    if schedule is None:
        while queue:
            reader, attempt = queue.popleft()
            if not reader.stopped:
                reader.observe(attempt)
        return None
    fields(schedule, "first_scan interval_minutes lookback_minutes total_slots live_slots archive_workers changes")
    tick = clock(schedule["first_scan"]).astimezone(UTC)
    interval = timedelta(minutes=count(schedule["interval_minutes"], 1))
    lookback = timedelta(minutes=count(schedule["lookback_minutes"]))
    slots, live, workers = (count(schedule[k], 1) for k in ("total_slots", "live_slots", "archive_workers"))
    require(live < slots <= 10000 and tick.date() >= plan.as_of, "Invalid reservation or schedule")
    capacity = min(workers, slots - live)
    events = [_arrival(change, plan.floor) for change in rows(schedule["changes"], "changes")]
    arrivals = deque(sorted(events, key=lambda e: e[0]))
    # A revision occupies one live slot for the entire run, including time queued.
    # Archive sightings alone leave the first live promotion eligible.
    observed, scheduled = {}, set()
    due, scans = deque(), []
    skipped = archived = 0
    while queue or arrivals or due or not scans:
        require(len(scans) < 100000, "Schedule too long")
        lower = tick - interval - lookback
        while arrivals and arrivals[0][0] <= tick:
            visible, event, record, allowed = arrivals.popleft()
            key = record["id"], record["revision"]
            require(observed.setdefault(key, record) == record, "Conflicting live revision")
            if not allowed or event < lower or key in scheduled:
                skipped += 1
            else:
                scheduled.add(key)
                due.append((visible, record))
        admitted = []
        with journal.db:
            while due and len(admitted) < live:
                visible, record = due.popleft()
                journal.remember(record)
                admitted.append(dict(slot=len(admitted) + 1, id=record["id"], kind=record["kind"],
                                     revision=record["revision"], visible_at=stamp(visible)))
        before = archived
        leased = []
        while queue and len(leased) < capacity:
            reader, attempt = queue.popleft()
            if not reader.stopped:
                reader.observe(attempt)
                if reader.reads[-1]["result"] == "deferred":
                    continue
                leased.append(live + len(leased) + 1)
                if reader.reads[-1]["result"] == "committed":
                    archived += 1
        scans.append(dict(at=stamp(tick), since=stamp(lower), admitted=admitted, queued_live=len(due),
                          archive_slots=leased, committed_before=before, remaining_attempts=len(queue)))
        if queue or due or arrivals:
            tick += interval
    return dict(live_slots=live, archive_capacity=capacity, committed=archived, skipped_live=skipped, scans=scans)
