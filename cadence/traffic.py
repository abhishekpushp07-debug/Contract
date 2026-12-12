"""Profile supplied, complete publisher-local hours. Gaps remain unobserved."""
from calendar import monthrange
from collections import defaultdict
from datetime import timedelta
from statistics import mean

from policy.model import fields, require, rows
from .core import clock, count


def _profile(hours):
    by_hour = defaultdict(list)
    for start, arrivals in hours:
        by_hour[start.hour].append(arrivals)
    rates = {f"{h:02}:00": mean(values) for h, values in by_hour.items()}
    peak = max(rates.values(), default=None)
    return dict(samples=len(hours), mean_arrivals=rates,
                peak_bands=[k for k, v in sorted(rates.items()) if v == peak])


def traffic(args):
    fields(args, "hours", "factor")
    factor = count(args.get("factor", 3), minimum=2)
    hours = {}
    for bucket in rows(args["hours"], "hours"):
        fields(bucket, "start arrivals")
        start = clock(bucket["start"])
        require(start.minute == 0 and start not in hours, "Need distinct hourly buckets")
        hours[start] = count(bucket["arrivals"])
    require(len({t.utcoffset() for t in hours}) == 1, "Supply hours with one local offset")

    days = {"weekday": [], "weekend": []}
    month_end = defaultdict(int)
    bursts = []
    previous = None
    for t, arrivals in sorted(hours.items()):
        days["weekday" if t.weekday() < 5 else "weekend"].append((t, arrivals))
        if t.day == monthrange(t.year, t.month)[1]:
            month_end[t.date().isoformat()] += arrivals
        if (previous is not None and t - previous == timedelta(hours=1)
                and arrivals >= factor * max(1, hours[previous])):
            bursts.append(dict(start=t.isoformat(), previous=hours[previous], arrivals=arrivals))
        previous = t
    return dict(weekday=_profile(days["weekday"]), weekend=_profile(days["weekend"]),
                month_end=dict(month_end), factor=factor, bursts=bursts)
