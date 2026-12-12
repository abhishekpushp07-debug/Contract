"""Independent acceptance facts addressed by paths into the scheduling decision."""


def when(clock):
    return "2026-06-01T10:" + clock + "Z"


def request(key, clock):
    return dict(job=key, at=when(clock))


EAST = "src-961ae80b584f5a8699816f785fe86505eb06890d66dfc05a1776c14dc182fbd0"
NOTICE = "73556046f1d0a04576bcfe02b1921d5e7aaef6bf3f074253c362ba98d21ffc91"
FACTS = {
    1: {"events.1.outcome": "connect_timeout", "events.1.transient": True, "jobs.J.state": "waiting"},
    2: {"events.1.outcome": "read_timeout", "events.1.complete": False, "events.1.bytes_received": 15,
        "events.1.published": False, "jobs.J.current": "revision-1"},
    3: {"events.1.outcome": "interrupted", "events.1.published": False, "events.1.bytes_received": 15,
        "jobs.J.current": "revision-1"},
    4: {"events.1.status": 429, "events.1.outcome": "throttled", "events.1.transient": True},
    5: {"events.1.due": when("02:00"), "events.2.admitted": False, "events.3.admitted": True,
        "events.3.at": when("02:00")},
    6: {"events.1.server_until": when("05:00"), "events.1.due": when("05:00")},
    7: {"events.1.server_until": when("00:05"), "events.1.due": when("00:30"),
        "events.2.admitted": False, "events.3.admitted": True},
    8: {"events.1.outcome": "maintenance", "events.1.maintenance": [
            dict(start=when("00:01"), end=when("05:00"), evidence="hours-6")],
        "events.1.due": when("05:00"), "events.2.admitted": False, "events.3.admitted": True},
    9: {"jobs.J.state": "unavailable", "events.2.admitted": False, "metrics.requests": 1},
    10: {"events.1.outcome": "expired", "events.1.reinspect": "https://port.example/notices",
         "events.2.admitted": False},
    11: {"events.1.outcome": "denied", "events.2.admitted": False, "jobs.J.state": "blocked"},
    12: {"events.1.outcome": "malformed", "events.1.review.reason": "sample_review",
         "events.1.published": False, "events.2.admitted": False},
    13: {"events.5.review.reason": "attempt_cap", "events.6.admitted": False, "metrics.requests": 3},
    14: {"events.1.review.reason": "elapsed", "events.2.admitted": False, "metrics.requests": 1},
    15: {**{f"jobs.W{i}.due": when(clock) for i, clock in enumerate([
        "00:41", "00:54", "00:35", "00:46", "00:51", "00:39", "00:32", "00:59", "00:35", "01:00"])},
        "metrics.jobs": 10},
    16: {"circuits.host.open": True, "events.4.reason": "circuit", "events.5.reason": "circuit"},
    17: {f"circuits.{EAST}.open": True, "circuits.host.open": False,
         "events.4.admitted": False, "events.5.admitted": True},
    18: {"events.4.probes": ["host"], "circuits.host.probe": "J",
         "admitted": [request("J", "00:00"), request("K", "00:00"), request("J", "01:00")],
         **{f"events.{i}.reason": "probe_running" for i in range(5, 14)}},
    19: {"events.14.circuits.host": "closed", "events.14.outcome": "valid",
         "circuits.host.open": False, "events.15.admitted": True, "jobs.J.current": NOTICE},
    20: {"events.2.pending.J": when("02:00"), "events.3.reason": "cooling",
         "events.3.admitted": False, "events.4.admitted": True, "events.4.previous": 1},
    21: {"events.5.review": dict(file="boq-8", failure="interrupted", reason="attempt_cap", attempt=3),
         "jobs.J.state": "review", "events.6.admitted": False},
    22: {"events.1.followups": [dict(owner="parent", previous=1, due=when("00:30"))]},
    23: {"events.1.sample": dict(body="[redacted]", session_field=True, length=24)},
    24: {"admitted": [request("J", "00:00"), request("J", "10:00"), request("J", "12:00"),
                      request("K", "12:00"), request("L", "13:00"), request("M", "13:00")],
         "events.1.status": 429, "events.1.due": when("10:00"),
         "events.5.status": 503, "events.5.due": when("12:00"),
         **{f"events.{i}.admitted": False for i in (2, 3, 6, 7, 12, 13)},
         **{f"events.{i}.current": "revision-1" for i in range(9)},
         "events.9.circuits.host": "closed", "events.12.reason": "rate", "events.13.reason": "rate",
         **{f"jobs.{key}.current": NOTICE for key in "JKLM"}},
    25: {"metrics.jobs": 10, "metrics.requests": 13, "metrics.amplification": 1.3},
    26: {"jobs.J.history.2.review": "attempt_cap", "jobs.J.history.3.author": "operator-2",
         "jobs.J.history.3.previous": 3, "jobs.J.history.3.approval": "approval-6",
         "jobs.J.history.3.attempt": 4, "jobs.J.history.3.outcome": "valid"},
}
