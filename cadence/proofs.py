"""Literal acceptance facts and negative controls independent of the simulation."""
from copy import deepcopy
from hashlib import sha256
import json

from . import simulate
from .dispatch import _schedule, expand
from .exit_check import check_phase
from .fixtures import fixture
from .history import BrokenHistory
from .trace import encode


def _revision(i, hm, wait):
    return dict(id=f"revision-{i:03}", channel="amendment", due_at="2026-06-01T10:00:00Z",
                start=f"2026-06-01T{hm}:00Z", queue_minutes=wait)


_EMPTY = dict(samples=0, mean_arrivals={}, peak_bands=[])
FACTS = {
    1: dict(intervals_minutes=[15, 15], native_minutes=15.0),
    2: dict(hourly_cap=4, peak_polls=5, permitted=False),
    3: dict(published="2026-06-01T10:59:00Z", precision="minute",
            first_visible="2026-06-01T11:02:00Z", publication_lag_minutes=3),
    4: dict(published="2026-06-01T10:00:00Z", precision="minute",
            first_visible="2026-06-01T10:12:00Z", publication_lag_minutes=12),
    5: dict(weekday=dict(samples=3, mean_arrivals={"11:00": 4, "12:00": 9, "13:00": 4},
                         peak_bands=["12:00"]), weekend=_EMPTY, month_end={}, factor=3, bursts=[]),
    6: dict(weekday=dict(samples=1, mean_arrivals={"12:00": 100}, peak_bands=["12:00"]),
            weekend=dict(samples=1, mean_arrivals={"12:00": 10}, peak_bands=["12:00"]),
            month_end={}, factor=3, bursts=[]),
    7: dict(weekday=dict(samples=2, mean_arrivals={"00:00": 3, "23:00": 80}, peak_bands=["23:00"]),
            weekend=_EMPTY, month_end={"2026-06-30": 80}, factor=3, bursts=[]),
    8: dict(weekday=dict(samples=2, mean_arrivals={"08:00": 2, "09:00": 30}, peak_bands=["09:00"]),
            weekend=_EMPTY, month_end={}, factor=3, bursts=[
                dict(start="2026-06-01T09:00:00+00:00", previous=2, arrivals=30)]),
    9: dict(due=dict(listing="2026-06-01T10:30:00Z"), first_channel="listing"),
    10: dict(due=dict(listing="2026-06-01T10:30:00Z", detail="2026-06-02T11:00:00Z"),
             first_channel="listing"),
    11: dict(due=dict(listing="2026-06-01T10:30:00Z", amendment="2026-06-01T10:10:00Z"),
             first_channel="amendment"),
    12: dict(due=dict(archive="2026-06-08T10:00:00Z"), first_channel="archive"),
    13: dict(due=dict(amendment="2026-06-01T10:20:00Z"), first_channel="amendment",
             amendment_priority=8),
    14: dict(host="quay.example", hourly_cap=25, peak_hourly=25, blocked=[], max_queue_minutes=180,
             starts=[_revision(i, "10:00", 0) for i in range(1, 26)] +
                    [_revision(i, "11:00", 60) for i in range(26, 51)] +
                    [_revision(i, "12:00", 120) for i in range(51, 76)] +
                    [_revision(i, "13:00", 180) for i in range(76, 101)]),
    15: dict(host="quay.example", hourly_cap=10, peak_hourly=10, blocked=[], max_queue_minutes=15,
             offsets_minutes={f"revision-{i:03}": m for i, m in enumerate([13, 11, 14, 0, 5, 15, 6, 1, 10, 7], 1)},
             starts=[_revision(4, "10:00", 0), _revision(8, "10:01", 1), _revision(5, "10:05", 5),
                     _revision(7, "10:06", 6), _revision(10, "10:07", 7), _revision(9, "10:10", 10),
                     _revision(2, "10:11", 11), _revision(1, "10:13", 13), _revision(3, "10:14", 14),
                     _revision(6, "10:15", 15)]),
    16: dict(host="quay.example", hourly_cap=3, peak_hourly=3, blocked=[], max_queue_minutes=6,
             worker_ready=dict(a="2026-06-01T10:00:00Z", b="2026-06-01T10:03:00Z", c="2026-06-01T10:06:00Z"),
             starts=[_revision(1, "10:00", 0), _revision(2, "10:03", 3), _revision(3, "10:06", 6)]),
    17: dict(host="quay.example", hourly_cap=1, peak_hourly=1, blocked=[], max_queue_minutes=60,
             starts=[dict(id="panel", channel="listing", due_at="2026-06-01T13:00:00Z",
                          start="2026-06-01T14:00:00Z", queue_minutes=60)]),
    18: dict(published=None, precision="unknown", first_visible="2026-06-01T11:00:00Z",
             publication_lag_minutes=None),
    19: dict(activity="idle", listing_health="current", minutes_since_valid=5, alert=None),
    20: dict(activity="unknown", listing_health="stalled", minutes_since_valid=46,
             alert=dict(source=dict(buyer="jetty", source_id="gazette", tenant="coast"),
                        interval_minutes=15, overdue_minutes=31, last_valid="2026-06-01T10:00:00Z",
                        reference="panel-3")),
    21: dict(queue_minutes=4, fetch_minutes=None),
    22: dict(queue_minutes=4, fetch_minutes=1),
    23: dict(interval_minutes=60, peak=55, capacity=60, headroom=5),
    24: dict(factor=2,
             baseline=dict(host="quay.example", hourly_cap=2, peak_hourly=2, blocked=[], max_queue_minutes=0,
                           starts=[_revision(1, "10:00", 0), _revision(2, "10:00", 0)]),
             scenario=dict(host="quay.example", hourly_cap=2, peak_hourly=2, blocked=[], max_queue_minutes=60,
                           starts=[_revision(1, "10:00", 0), dict(_revision(1, "10:00", 0), id="revision-001.2"),
                                   _revision(2, "11:00", 60), dict(_revision(2, "11:00", 60), id="revision-002.2")])),
    25: dict(history=[
        dict(revision="spring", previous=None, intervals=dict(listing=30, amendment=10)),
        dict(revision="summer", previous="spring", intervals=dict(listing=15, amendment=5)),
        dict(revision="return", previous="summer", restored_from="spring", intervals=dict(listing=30, amendment=10))],
        retrieved=dict(revision="spring", previous=None, intervals=dict(listing=30, amendment=10)),
        active="return", pending=[
            dict(id="revision-001", channel="amendment", priority=8, due_at="2026-06-01T10:00:00Z"),
            dict(id="revision-002", channel="amendment", priority=8, due_at="2026-06-01T10:00:00Z")]),
    26: dict(total=30, count=30, unknown=0, from_visible="2026-06-01T10:01:00Z",
             to_visible="2026-06-01T10:59:00Z", p50_minutes=15, p90_minutes=27),
}

# Delete only the asserted fact from an observed result, leaving its inputs intact.
OMIT = {3: "first_visible", 5: "weekday.peak_bands", 7: "month_end", 8: "bursts",
        9: "due.listing", 12: "due.archive", 13: "amendment_priority",
        14: "peak_hourly", 15: "offsets_minutes", 16: "worker_ready", 17: "starts",
        23: "headroom", 26: "count"}
CONTROLS = {
    1: "Measured processing intervals as publisher refresh intervals",
    2: "Evaluated the request limit on processing times",
    4: "Used publication as the first observation",
    6: "Pooled Saturday volume into the weekday sample",
    10: "Used the listing schedule for detail revisits",
    11: "Scheduled from the amendment processing clock",
    18: "Assigned zero lag to an undated publication",
    19: "Counted only listing reads with a simultaneous publication",
    20: "Submitted a freshness alert without its source and last valid read reference",
    21: "Measured queue wait until processing",
    22: "Measured fetch duration until processing",
    24: "Started due amendments before checking host eligibility",
    25: "Repeated the rollback read after detaching the prior plan",
}


def corrupt(n, panel, observed):
    bad = deepcopy(observed)
    if n in OMIT:
        *parents, field = OMIT[n].split(".")
        row = bad
        for key in parents:
            row = row[key]
        del row[field]
        return bad
    altered = deepcopy(panel)
    args = altered["inputs"]
    if n in (1, 2):
        rows, field = ("events", "refreshed_at") if n == 1 else ("polls", "due_at")
        for row in args[rows]:
            row[field] = row["processed_at"]
    elif n == 4:
        args["visible_at"] = [args["published"]]
    elif n == 6:
        weekday, weekend = args["hours"]
        weekday["arrivals"] += weekend["arrivals"]
        args["hours"] = [weekday]
    elif n == 10:
        args["channels"]["detail"] = args["channels"]["listing"]
    elif n == 11:
        amendment = args["channels"]["amendment"]
        amendment["last_checked"] = amendment["processed_at"]
    elif n == 18:
        bad["publication_lag_minutes"] = 0
        return bad
    elif n == 19:
        args["reads"] = [r for r in args["reads"] if r["at"] in args["publications"]]
    elif n == 20:
        del bad["alert"]["source"], bad["alert"]["reference"]
        return bad
    elif n in (21, 22):
        args["started_at" if n == 21 else "finished_at"] = args["processed_at"]
    elif n == 24:
        jobs = expand(args["workload"], args["factor"])
        bad["scenario"] = _schedule(jobs, lambda now, history, cap, windows: now)
        return bad
    elif n == 25:
        args["history"][-1]["previous"] = None
        try:
            simulate(altered)
        except BrokenHistory:
            return dict(rejected="broken_predecessor")
        raise AssertionError("Accepted detached history")
    else:
        raise AssertionError("No control for case")
    return simulate(altered)["result"]


def verify(n, observed):
    if encode(observed) != encode(FACTS[n]):
        raise AssertionError(f"Unexpected result for P012.{n:02}")


def prove(n):
    panel = fixture(n)
    raw = encode(panel)
    decision = simulate(panel)
    verify(n, decision["result"])
    if raw != encode(panel) or encode(decision) != encode(simulate(json.loads(raw))):
        raise AssertionError("Changed fixture or non-deterministic replay")
    mutant = corrupt(n, panel, decision["result"])
    try:
        verify(n, mutant)
    except AssertionError:
        reason = f"Removed {OMIT[n]}" if n in OMIT else CONTROLS[n]
    else:
        raise AssertionError("Undetected cadence mutation")
    report = dict(kind="synthetic", case=f"P012.{n:02}", pocket=f"C012.{n - (n > 15):02}",
                  fixture=panel, input_sha256=sha256(raw).hexdigest(), expected=deepcopy(FACTS[n]),
                  decision=decision, mutation_detected=reason, replay="pass", result="pass")
    if n == 26:
        report["phase_check"] = check_phase()
    return report
