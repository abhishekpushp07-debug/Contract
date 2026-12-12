"""UTC publication windows and source constraints for a single offline import."""
from dataclasses import dataclass, replace
from datetime import date, timedelta
import re

from cadence.core import clock, count, stamp
from policy.model import fields, require, rows


DAY = timedelta(days=1)


def day(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value),
            "Expected calendar date")
    return date.fromisoformat(value)


def flag(value):
    require(type(value) is bool, "Expected boolean")
    return value


@dataclass(frozen=True)
class Window:
    start: date
    end: date
    query_start: date
    first_id: int | None = None
    after_id: int | None = None
    supported: bool = True

    @property
    def key(self):
        return self.start, self.end, self.first_id

    def describe(self, inclusive):
        return dict(start=str(self.start), end=str(self.end), query_start=str(self.query_start),
                    inclusive_midnight=inclusive, first_id=self.first_id, after_id=self.after_id)

    def split(self):
        middle = self.start + DAY * ((self.end - self.start).days // 2)
        if middle == self.start:
            return ()
        return replace(self, end=middle), replace(self, start=middle, query_start=middle)


class Plan:
    def __init__(self, spec):
        fields(spec, "cutoff end as_of retention_days partition_days byte_limit",
               "overlap_days inclusive_midnight id_range portal_cap unavailable")
        cutoff, self.end, self.as_of = map(day, (spec["cutoff"], spec["end"], spec["as_of"]))
        require(cutoff < self.end <= self.as_of, "Invalid history range")
        horizon = count(spec["retention_days"], 1)
        self.floor = date.fromordinal(max(1, self.as_of.toordinal() - horizon))
        self.start = max(cutoff, self.floor)
        self.limit = count(spec["byte_limit"], 1)
        self.inclusive = flag(spec.get("inclusive_midnight", False))
        self.cap = count(spec["portal_cap"], 1) if "portal_cap" in spec else None
        length = count(spec["partition_days"], 1)
        overlap = count(spec.get("overlap_days", 0))
        require(overlap < length, "Overlap must be shorter than partition")

        ranges = [(None, None)]
        if "id_range" in spec:
            ids = spec["id_range"]
            fields(ids, "first after step")
            first, after, step = count(ids["first"]), count(ids["after"]), count(ids["step"], 1)
            starts = range(first, after, step)
            require(0 < len(starts) <= 10000, "Invalid stable ID range")
            ranges = [(i, min(after, i + step)) for i in starts]

        # Break at disallowed intervals. Even overlapping requests must never enter one.
        excluded = []
        for gap in rows(spec.get("unavailable", []), "unavailable"):
            fields(gap, "start end")
            a, b = day(gap["start"]), day(gap["end"])
            require(a < b, "Invalid unavailable interval")
            if b > self.start and a < self.end:
                excluded.append((max(a, self.start), min(b, self.end)))
        self.windows = []
        cursor = self.start
        for left, right in sorted(excluded) + [(self.end, self.end)]:
            if right <= cursor:
                continue
            segment = cursor
            while cursor < left:
                stop = cursor + DAY * min(length, (left - cursor).days)
                lower = cursor - DAY * min(overlap, (cursor - segment).days)
                for first_id, after_id in ranges:
                    self.windows.append(Window(cursor, stop, lower, first_id, after_id))
                require(len(self.windows) <= 10000, "Too many partitions")
                cursor = stop
            if left != right:
                self.windows.append(Window(cursor, right, cursor, supported=False))
                cursor = right
        require(len(self.windows) <= 10000, "Too many partitions")


def forecast(sample):
    fields(sample, "backlog completed from_at through_at processed_at")
    backlog = count(sample["backlog"])
    completed = count(sample["completed"], 1)
    start, end, processed = (clock(sample[k]) for k in ("from_at", "through_at", "processed_at"))
    require(start < end <= processed, "Invalid rate sample")
    elapsed = (end - start).total_seconds() / 3600
    return dict(backlog=backlog, hours=backlog * elapsed / completed, per_hour=completed / elapsed,
                observed_through=stamp(end), processed_at=stamp(processed))
