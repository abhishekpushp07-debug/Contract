"""Independent expected measurements and specific bad decisions for each example."""
from copy import deepcopy
from hashlib import sha256
import json

from .collector import observe_source_run
from .fixtures import expand, fixture

LABELS = {"source": "A", "adapter": "R2"}
TRACE = "00000000000000000000000000000011"
ALERT = dict(feed="listing", severity="critical", reason="feed_silent", as_of="2026-03-14T12:00:00Z")

EXPECTED = {
    1: {"events.0.outcome": "rate_limited", "events.1.outcome": "exception",
        "incidents.0.kind": "refresh", "incidents.1.kind": "parser"},
    2: {"feeds.listing.parse_success": dict(count=9, total=10, percent=90.0)},
    3: {"operations.row_drift": dict(current=1, baseline=30, flagged=True), "warnings": ["row_drift"]},
    4: {"feeds.listing.empty_streak": 4, "feeds.listing.latest_rows": None},
    5: {"operations.activity.day_of_week": "sat", "operations.activity.expected": 0,
        "operations.activity.below_baseline": False, "incidents": []},
    6: {"feeds.listing.age_seconds": 2880, "last_successful_listing_at": "2026-03-14T11:12:00Z"},
    7: {"events.0.acquisition_to_index_seconds": 180},
    8: {"events.0.amendment_lag": dict(seconds=720, basis="visible_to_delivered",
                                     visible_at="2026-03-14T10:04:00Z", delivered_at="2026-03-14T10:16:00Z")},
    9: {"operations.documents": dict(referenced=5, missing=3, gated=2, missing_boq=3,
                                    failed=0, present=0, unknown=0)},
    10: {"denial_rate": dict(count=4, total=20, percent=20.0), "dimensions.source": "A"},
    11: {"feeds.listing.repeated_login": True, "feeds.listing.login_streak": 2,
         "feeds.listing.parse_success": dict(count=0, total=2, percent=0.0), "last_successful_listing_at": None},
    12: {"feeds.amendments.latest_rows": None, "incidents.0.kind": "parser",
         "incidents.0.reason": "template_changed", "incidents.0.feed": "amendments"},
    13: {"dimensions": LABELS, "incidents.0.kind": "parser"},
    14: {"dimensions": LABELS, "fetch_log_count": 100_000},
    15: {"events.0.redacted_headers": {"cookie": "[redacted]", "authorization": "[redacted]"},
         "events.0.headers_removed": 2},
    16: {"trace_policy": dict(percent=1, retain_critical=True, bodies_retained=False),
         "events.0.sample": "omitted", "events.60.sample": "sampled", "events.100.sample": "critical"},
    17: {"events.0.stages": [dict(stage=step, trace_id=TRACE) for step in ("acquisition", "parser", "index")]},
    18: {"feeds.listing.transport_outages": [dict(start="2026-03-14T03:15:00Z",
                                                recovered_at="2026-03-14T03:45:00Z", seconds=1800)]},
    19: {"operations.route.breached": True, "operations.route.silence_seconds": 10800,
         "operations.route.local_mailbox": {"notices-primary": [ALERT]}},
    20: {"operations.route.muted": True, "operations.route.maintenance": dict(
             start="2026-03-14T01:00:00Z", end="2026-03-14T02:00:00Z", approved=True, reference="change-103"),
         "operations.route.local_mailbox": {}, "operations.route.breached": True},
    21: {"operations.heartbeat.missing": True, "operations.heartbeat.tasks_unchanged": True,
         "incidents": [dict(kind="worker", reason="missing_heartbeat")]},
    22: {"operations.activity.basis": "holiday", "operations.activity.expected": 0,
         "operations.activity.day_of_week": "mon", "operations.activity.below_baseline": False,
         "incidents": []},
    23: {"last_successful_listing_at": "2026-03-14T11:00:00Z",
         "feeds.listing.latest_attempt": "2026-03-14T11:30:00Z", "incidents.0.kind": "parser"},
    24: {"operations.cards": dict(unit="visible_card", total=500, stale=60, unknown=0),
         "scope.tenant": "west", "dimensions.source": "A"},
    25: {"operations.eligible_rows": dict(known=False, count=None)},
    26: {"operations.incident": dict(state="unacknowledged", elapsed_seconds=3120,
                                     threshold_seconds=900, escalate=True)},
}


def _defect(n, data):
    # Each patch changes the decision at the level of the original measurement.
    if n == 14:
        return "tender_ids_as_labels", {"dimensions": dict(LABELS, tender=expand(data)["fetch_log"])}
    if n == 15:
        return "private_values_retained", {"events.0.redacted_headers": expand(data)["jobs"][0]["headers"]}
    return {
        1: ("undifferentiated_failure", {"events.0.outcome": "failure", "events.1.outcome": "failure"}),
        2: ("network_ratio", {"feeds.listing.parse_success": dict(count=10, total=10, percent=100.0)}),
        3: ("http_only", {"operations.row_drift": dict(current=1, baseline=30, flagged=False), "warnings": []}),
        4: ("overwritten_streak", {"feeds.listing.empty_streak": 1}),
        5: ("weekend_outage", {"incidents": [dict(reason="outage")]}),
        6: ("age_from_attempt", {"feeds.listing.age_seconds": 420}),
        7: ("portal_lag", {"events.0.acquisition_to_index_seconds": 480}),
        8: ("fetch_as_delivery", {"events.0.amendment_lag": dict(seconds=300, basis="visible_to_fetch",
                                                   visible_at="2026-03-14T10:04:00Z",
                                                   delivered_at="2026-03-14T10:09:00Z")}),
        9: ("blocked_as_missing", {"operations.documents": dict(referenced=5, missing=5, gated=0,
                                         missing_boq=3, failed=0, present=0, unknown=0)}),
        10: ("global_numerator", {"denial_rate": {"count": 4}, "dimensions.source": "all"}),
        11: ("login_as_listing", {"feeds.listing.repeated_login": False, "feeds.listing.login_streak": 0,
                                  "feeds.listing.parse_success": dict(count=2, total=2, percent=100.0)}),
        12: ("zero_amendments", {"feeds.amendments.latest_rows": 0}),
        13: ("unscoped_error", {"dimensions": {}}),
        16: ("permanent_body_log", {"trace_policy": dict(percent=100, retain_critical=True,
                                                        bodies_retained=True)}),
        17: ("split_trace", {"events.0.stages": [dict(stage=step, trace_id=f"{i:032x}") for i, step in
                                                 enumerate(("acquisition", "parser", "index"), 1)]}),
        18: ("erased_outage", {"feeds.listing.transport_outages": []}),
        19: ("unowned_log", {"operations.route.local_mailbox": {"log": [ALERT]}}),
        20: ("permanent_mute", {"operations.route.maintenance": dict(start="2026-03-14T01:00:00Z",
                                                    end=None, approved=True, reference="change-103")}),
        21: ("ignored_heartbeat", {"operations.heartbeat.missing": False, "incidents": []}),
        22: ("assumed_missed_procurement", {"incidents": [dict(reason="missed_procurement")]}),
        23: ("failure_as_verified", {"last_successful_listing_at": "2026-03-14T11:30:00Z"}),
        24: ("sources_for_cards", {"operations.cards": dict(unit="source", total=1, stale=1, unknown=0)}),
        25: ("unknown_as_zero", {"operations.eligible_rows": dict(known=True, count=0)}),
        26: ("sent_as_closed", {"operations.incident": dict(state="closed", elapsed_seconds=3120,
                                                           threshold_seconds=900, escalate=False)}),
    }[n]


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


def _location(decision, path):
    keys = path.split(".")
    node = decision
    for part in keys[:-1]:
        node = node[int(part) if part.isdigit() else part]
    return node, keys[-1]


def check(decision, expected):
    for path, value in expected.items():
        node, key = _location(decision, path)
        if _encoded(node[key]) != _encoded(value):
            raise AssertionError(path)


def replay(data):
    return observe_source_run(expand(data))


def prove(n):
    data = fixture(n)
    expected = deepcopy(EXPECTED[n])
    encoded = _encoded(data)
    decision = replay(data)
    check(decision, expected)
    repeated = replay(json.loads(encoded))
    check(repeated, expected)
    if _encoded(decision) != _encoded(repeated):
        raise AssertionError("Unstable decision")
    label, patch = _defect(n, data)
    altered = deepcopy(decision)
    for path, value in patch.items():
        node, key = _location(altered, path)
        node[key] = value
    try:
        check(altered, expected)
    except AssertionError as error:
        if str(error) != next(iter(patch)):
            raise
    else:
        raise AssertionError("Missed deliberate error")
    return dict(case=f"P084.{n:02}", pocket=f"C084.{n - int(n > 3):02}", fixture=data,
                input_sha256=sha256(encoded).hexdigest(), expected=expected,
                decision=decision, result="pass", replay="pass", mutation_detected=label)
