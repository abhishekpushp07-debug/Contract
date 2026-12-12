"""Evaluate independent channel clocks without using the processing time."""

from .validation import array, clock, fields, key, require


FAILURES = {"timeout": "network", "unavailable": "network", "mapping": "parse", "complaint": "rights"}
SUCCESS = ("ok", "empty")


def assess(channel, now):
    fields(channel, "ttl_minutes observations", "host maintenance tracking_since")
    ttl = channel["ttl_minutes"]
    require(type(ttl) is int and ttl > 0, "Expected a positive TTL")
    if "tracking_since" in channel:
        require(clock(channel["tracking_since"]) <= now, "Future tracking start")
    until = None
    if "maintenance" in channel:
        window = channel["maintenance"]
        fields(window, "start end")
        start, end = clock(window["start"]), clock(window["end"])
        require(start < end, "Empty maintenance window")
        if start <= now < end:
            until = window["end"]

    observations = array(channel["observations"])
    for event in observations:
        fields(event, "id at code", "issue worker record revision")
        require(clock(event["at"]) <= now, "Future observation")
        code = key(event["code"])
        if code in SUCCESS:
            fields(event, "id at code")
        else:
            require(code in FAILURES, "Unrecognized observation")
            fields(event, "id at code issue worker record revision")
        for name in event.keys() - {"at"}:
            key(event[name])

    ordered = sorted(observations, key=lambda row: (clock(row["at"]), row["id"]))
    polls = [row for row in ordered if row["code"] != "complaint"]
    failed_at = {clock(row["at"]) for row in polls if row["code"] in FAILURES}
    successes = [row for row in polls if row["code"] in SUCCESS and clock(row["at"]) not in failed_at]
    last = successes[-1]["at"] if successes else None
    stale = last is None or (now - clock(last)).total_seconds() > ttl * 60
    # A failure at the most recent instant wins a tie with a successful poll.
    last_poll = clock(polls[-1]["at"]) if polls else None
    latest = [row["code"] for row in polls if clock(row["at"]) == last_poll]
    if any(code in FAILURES for code in latest):
        status = "degraded"
    elif stale:
        status = "stale" if last else "unknown"
    else:
        status = "idle" if "ok" not in latest else "healthy"

    # Repeated failures separated by a success.
    runs = []
    for poll in polls:
        failed = clock(poll["at"]) in failed_at
        if not runs or failed != runs[-1]:
            runs.append(failed)
    health = dict(status=status, ttl_minutes=ttl, last_success_at=last,
                  suppressed_until=until, intermittent=runs.count(True) >= 2)
    return health, ordered, [clock(row["at"]) for row in successes]
