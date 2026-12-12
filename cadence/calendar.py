"""Compare scheduled listing checks with a separate set of publisher observations."""
from bisect import bisect_left

from policy.model import fields, require

from .core import MINUTE, clock, count, stamp
from .dispatch import dispatch
from .measure import frequency, observations


def calendar(args):
    fields(args, "host hourly_cap start end interval_minutes observations", "previous_starts maintenance")
    start, end = clock(args["start"]), clock(args["end"])
    interval = count(args["interval_minutes"], 1)
    require(start < end, "Invalid analysis window")
    minutes = (end - start) // MINUTE
    require((minutes - 1) // interval < 100_000, "Reduce the window or increase the interval")
    jobs = [dict(id=f"listing-{m:06}", channel="listing", due_at=stamp(start + m * MINUTE))
            for m in range(0, minutes, interval)]
    budget = frequency(dict(hourly_cap=args["hourly_cap"], polls=[dict(due_at=j["due_at"]) for j in jobs]))
    require(budget["permitted"], "Requested cadence exceeds the stated limit")
    host = dispatch(dict(host=args["host"], hourly_cap=args["hourly_cap"], jobs=jobs,
                         previous_starts=args.get("previous_starts", []), maintenance=args.get("maintenance", [])))
    checks = [dict(due_at=s["due_at"], start=s["start"], queue_minutes=s["queue_minutes"], arrivals=[])
              for s in host["starts"]]
    times = [check["start"] for check in checks]
    evidence = observations(args["observations"])
    for key, observation in sorted(evidence.items()):
        seen = observation["first_visible"]
        if seen is not None:
            index = bisect_left(times, seen)
            if index < len(checks):
                checks[index]["arrivals"].append(key)
    return dict(interval_minutes=interval, host=host["host"], hourly_cap=host["hourly_cap"],
                peak_hourly=host["peak_hourly"], checks=checks, observations=evidence)
