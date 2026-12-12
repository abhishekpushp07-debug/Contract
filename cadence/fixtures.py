"""Synthetic local examples. No connection to a live publisher."""
from copy import deepcopy


_SOURCE = dict(buyer="jetty", source_id="gazette", tenant="coast")


def at(hm):
    return f"2026-06-01T{hm}:00Z"


def _channel(minutes, last="10:00"):
    return dict(last_checked=at(last), interval_minutes=minutes)


def _jobs(n):
    return [dict(id=f"revision-{i:03}", channel="amendment", due_at=at("10:00"), priority=8)
            for i in range(1, n + 1)]


_EXAMPLES = {
    1: ("refresh", dict(events=[
        dict(refreshed_at=at(r), processed_at=at(p))
        for r, p in [("09:00", "09:08"), ("09:15", "09:28"), ("09:30", "09:48")]])),
    2: ("frequency", dict(hourly_cap=4, polls=[
        dict(due_at=at(d), processed_at=at(p))
        for d, p in [("10:00", "10:01"), ("10:12", "10:16"), ("10:24", "10:31"),
                     ("10:36", "10:46"), ("10:48", "11:01")]])),
    3: ("visibility", dict(published=at("10:59"), visible_at=[at("11:12"), at("11:02")])),
    4: ("visibility", dict(published=at("10:00"), visible_at=[at("10:12")])),
    5: ("traffic", dict(hours=[dict(start=at("11:00"), arrivals=4), dict(start=at("12:00"), arrivals=9),
                               dict(start=at("13:00"), arrivals=4)])),
    6: ("traffic", dict(hours=[dict(start=at("12:00"), arrivals=100),
                               dict(start="2026-06-06T12:00:00Z", arrivals=10)])),
    7: ("traffic", dict(hours=[dict(start="2026-06-30T23:00:00+05:30", arrivals=80),
                               dict(start="2026-07-01T00:00:00+05:30", arrivals=3)])),
    8: ("traffic", dict(hours=[dict(start=at("08:00"), arrivals=2), dict(start=at("09:00"), arrivals=30)])),
    9: ("plan", dict(channels=dict(listing=_channel(30)))),
    10: ("plan", dict(channels=dict(listing=_channel(30), detail=_channel(1440, "11:00")))),
    11: ("plan", dict(channels=dict(listing=_channel(30),
                                    amendment=dict(_channel(10), processed_at=at("10:24"))))),
    12: ("plan", dict(channels=dict(archive=_channel(10080)))),
    13: ("plan", dict(channels=dict(amendment=_channel(20)), watch=dict(
        as_of=at("10:00"), deadline="2026-06-02T09:00:00Z", within_minutes=1440,
        risk_confirmed=True, priority=8))),
    14: ("dispatch", dict(host="quay.example", hourly_cap=25, jobs=_jobs(100))),
    15: ("dispatch", dict(host="quay.example", hourly_cap=10, jobs=_jobs(10), jitter_minutes=15)),
    16: ("dispatch", dict(host="quay.example", hourly_cap=3, restart=dict(at=at("10:00"), spread_minutes=6),
                          jobs=[dict(job, worker=worker) for job, worker in zip(_jobs(3), ["a", "b", "c"])])),
    17: ("dispatch", dict(host="quay.example", hourly_cap=1,
                          maintenance=[dict(start=at("12:00"), end=at("14:00"))],
                          jobs=[dict(id="panel", channel="listing", due_at=at("13:00"))])),
    18: ("visibility", dict(published=None, visible_at=[at("11:00")])),
    19: ("health", dict(monitored_since=at("08:00"), as_of=at("10:05"), interval_minutes=15,
                        idle_minutes=60, publications=[], reads=[
                            dict(at=at("09:45"), valid=True, reference="panel-1"),
                            dict(at=at("10:00"), valid=True, reference="panel-2")])),
    20: ("health", dict(monitored_since=at("09:00"), as_of=at("10:46"), interval_minutes=15,
                        idle_minutes=60, publications=[], reads=[
                            dict(at=at("10:00"), valid=True, reference="panel-3"),
                            dict(at=at("10:15"), valid=False, reference="panel-4"),
                            dict(at=at("10:30"), valid=False, reference="panel-5"),
                            dict(at=at("10:45"), valid=False, reference="panel-6")])),
    21: ("timing", dict(due_at=at("10:00"), started_at=at("10:04"), processed_at=at("10:08"))),
    22: ("timing", dict(due_at=at("10:00"), started_at=at("10:04"), finished_at=at("10:05"),
                        processed_at=at("10:08"))),
    23: ("headroom", dict(interval_minutes=60, capacity=60, demand=[18, 55, 37])),
    24: ("volume", dict(factor=2, workload=dict(host="quay.example", hourly_cap=2, jobs=_jobs(2)))),
    25: ("versions", dict(history=[
        dict(revision="spring", previous=None, intervals=dict(listing=30, amendment=10)),
        dict(revision="summer", previous="spring", intervals=dict(listing=15, amendment=5))],
        read="spring", restore_as="return", pending=_jobs(2))),
    26: ("band", dict(observations=[
        dict(id=f"item-{i}", published=at(f"10:{i:02}"), visible_at=[at(f"10:{2*i+1:02}")])
        for i in range(30)])),
}


def fixture(n):
    op, inputs = _EXAMPLES[n]
    return dict(source=_SOURCE.copy(), op=op, inputs=deepcopy(inputs))
