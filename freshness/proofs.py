"""Independent observations, expectations and specific counterexamples for offline replay."""
from copy import deepcopy
import json

from policy.model import require
from registry.model import encode
from sampling.design import digest
from .examples import fixture
from .model import replay

EVENT = "events.0."
V = EVENT + "visibility."
M = EVENT + "channels.email."
Q = "summary.visibility_to_publication."
P = Q + "exact."
A = "summary.channels.email."
S = "summary.slo."
AT = "2026-06-01T"
BOUND = dict(minimum_seconds=300, maximum_seconds=1200, maximum_exclusive=True)

# Check each targeted claim directly, alongside the facts that establish its scope.
EXPECTED = {
    1: {V+"basis": "interval", V+"publisher_at": AT+"09:50:00Z", V+"first_seen_at": AT+"10:15:00Z",
        EVENT+"visibility_to_publication": BOUND},
    2: {V+"last_absent_at": AT+"10:00:00Z", V+"first_seen_at": AT+"10:15:00Z"},
    3: {V+"first_seen_at": AT+"10:15:00Z", V+"exact_visible_at": None},
    4: {V+"publisher_at": AT+"09:50:00Z", V+"publisher_basis": "issuer_record", V+"first_seen_at": AT+"10:15:00Z"},
    5: {EVENT+"worker.worker_offset_seconds": -90, EVENT+"warnings": ["worker_clock_skew"],
        EVENT+"visibility_to_publication": None, Q+"missing": 1},
    6: {V+"uncertainty_seconds": 900, Q+"interval": 1, P+"n": 0},
    7: {M+"visibility_to_acceptance.minimum_seconds": 300, M+"accepted_at": AT+"10:20:00Z",
        EVENT+"visibility_to_publication": BOUND},
    8: {M+"visibility_to_acceptance.maximum_seconds": 1200, M+"visibility_to_acceptance.maximum_exclusive": True,
        EVENT+"visibility_to_publication": BOUND},
    9: {EVENT+"fetched_at": AT+"10:08:00Z", EVENT+"indexed_at": AT+"10:11:00Z", EVENT+"fetch_to_index_seconds": 180},
    10: {M+"index_to_acceptance_seconds": 180, M+"delivery": "unknown", M+"delivered_at": None},
    11: {M+"accepted_at": AT+"10:14:00Z", M+"delivered_at": None, M+"acceptance_to_delivery_seconds": None,
         A+"accepted": 1, A+"confirmed": 0, A+"delivery_unknown": 1},
    12: {P+"n": 3, P+"p50.rank": 2, P+"p50.seconds": 300},
    13: {P+"n": 20, P+"method": "nearest_rank", P+"p95.rank": 19, P+"p95.seconds": 1140},
    14: {P+"n": 4, P+"p99.supported": False, P+"p99.seconds": None, "scope.national_rate": None},
    15: {V+"basis": "missing", V+"publisher.date": "2026-06-01", V+"publisher_at": None,
         EVENT+"visibility_to_publication": None, Q+"missing": 1, P+"n": 0},
    16: {EVENT+"published_ist": "2026-06-01T23:55:00+05:30", M+"accepted_ist": "2026-06-02T00:05:00+05:30",
         M+"publication_to_acceptance_seconds": 600},
    17: {"summary.by_day_type.weekend.exact.n": 3, "summary.by_day_type.weekend.exact.p50.seconds": 720,
         "summary.by_day_type.weekday.exact.p50.seconds": 120},
    18: {"summary.by_kind.amendment.exact.n": 3, "summary.by_kind.notice.exact.n": 4,
         "summary.by_kind.amendment.exact.p50.seconds": 720, "summary.by_kind.notice.exact.p50.seconds": 180,
         "summary.by_priority.critical.exact.p50.seconds": 720},
    19: {V+"source_display_gap.attribution": "publisher_to_display",
         V+"source_display_gap.minimum_seconds": 3600, V+"source_display_gap.maximum_seconds": 4500,
         EVENT+"visibility_to_publication": BOUND},
    20: {EVENT+"health.overlaps.0.start": AT+"12:00:00Z", EVENT+"health.overlaps.0.recovered_at": AT+"13:00:00Z",
         EVENT+"health.overlaps.0.seconds": 3600, V+"uncertainty_seconds": 3720,
         EVENT+"visibility_to_publication.minimum_seconds": 300, EVENT+"visibility_to_publication.maximum_seconds": 4020},
    21: {EVENT+"fetched_at": AT+"09:30:00Z", EVENT+"indexed_at": AT+"09:30:00Z", EVENT+"fetch_to_index_seconds": 0},
    22: {"summary.by_priority.critical.exact.n": 3, "summary.by_priority.ordinary.exact.n": 4,
         "summary.by_priority.critical.exact.p50.seconds": 720, "summary.by_priority.ordinary.exact.p50.seconds": 180,
         "summary.by_source.canal.total": 7},
    23: {A+"logical_events": 1, A+"additional_attempts": 1, A+"attempts": 2,
         A+"confirmed": 1, A+"visibility_to_delivery.total": 1, M+"acceptance_to_delivery_seconds": 60},
    24: {"refresh.canal.stated_seconds": 900, "refresh.canal.observed_min_seconds": 480,
         "refresh.canal.observed_max_seconds": 1080, "refresh.canal.exceeded": 1,
         "refresh.canal.delivery_guarantee": False},
    25: {S+"breaches": 2, S+"n": 100, S+"breach_percent": 2.0, S+"budget_used_percent": 200.0,
         S+"scope": "observed_exact_only", S+"platform_compliance": None},
    26: {"scope.sources.0.id": "canal", "scope.sources.1.id": "port", "scope.sources.2.id": "water",
         "scope.local_days": "IST +05:30", "scope.start_inclusive": "2026-05-31T18:30:00Z",
         "scope.end_exclusive": "2026-06-30T18:30:00Z", "scope.n": 6, "scope.national_rate": None,
         "scope.basis": "independent public display to product publication", "scope.instant_updates_guaranteed": False,
         "summary.by_source.canal.exact.n": 2, "summary.by_source.port.exact.n": 2, "summary.by_source.water.exact.n": 2},
}


def exact(seconds):
    return dict(minimum_seconds=seconds, maximum_seconds=seconds, maximum_exclusive=False)


ERRORS = {
    1: ("Publisher upload substituted for public visibility",
        {V+"basis": "upload", EVENT+"visibility_to_publication": exact(1800)}),
    2: ("Absence marked as first sighting", {V+"first_seen_at": AT+"10:00:00Z"}),
    3: ("First positive reported as exact display", {V+"exact_visible_at": AT+"10:15:00Z"}),
    4: ("Issuer timestamp also labelled public visibility", {V+"publisher_basis": "visible"}),
    5: ("Negative delay admitted despite skew", {EVENT+"visibility_to_publication": exact(-30)}),
    6: ("Poll uncertainty lost", {V+"uncertainty_seconds": 0}),
    7: ("Minimum replaced by 20 minutes", {M+"visibility_to_acceptance.minimum_seconds": 1200}),
    8: ("Maximum replaced by five minutes", {M+"visibility_to_acceptance.maximum_seconds": 300}),
    9: ("Eleven-minute window substituted for acquisition delay", {EVENT+"fetch_to_index_seconds": 660}),
    10: ("Index-to-acknowledgement misrepresented as delivery", {M+"delivery": "confirmed"}),
    11: ("Acknowledgement copied into delivery time", {M+"delivered_at": AT+"10:14:00Z"}),
    12: ("Mean substituted for median", {P+"p50.seconds": 320}),
    13: ("Maximum labelled P95", {P+"p95.rank": 20, P+"p95.seconds": 1200}),
    14: ("Universal P99 with only four observations",
         {P+"p99.supported": True, P+"p99.seconds": 480, "scope.national_rate": "universal P99 of 480s"}),
    15: ("Exact lag invented from a date", {EVENT+"visibility_to_publication": exact(57000)}),
    16: ("Date rollover ignored", {M+"publication_to_acceptance_seconds": -85800}),
    17: ("Weekday median applied to weekend", {"summary.by_day_type.weekend.exact.p50.seconds": 120}),
    18: ("Pooled median labelled critical amendment", {"summary.by_kind.amendment.exact.p50.seconds": 300,
         "summary.by_priority.critical.exact.p50.seconds": 300}),
    19: ("Source display gap assigned to collector", {V+"source_display_gap.attribution": "collector"}),
    20: ("Outage assigned zero lag", {EVENT+"visibility_to_publication": exact(0)}),
    21: ("UTC offset counted as processing time", {EVENT+"fetch_to_index_seconds": 19800}),
    22: ("Routine mean substituted for both groups", {"summary.by_priority.critical.exact.p50.seconds": 210,
         "summary.by_priority.ordinary.exact.p50.seconds": 210}),
    23: ("Two faster samples inferred from retries", {A+"logical_events": 2, A+"visibility_to_delivery.total": 2,
         A+"visibility_to_delivery.exact.n": 2, A+"visibility_to_delivery.exact.p50.seconds": 60}),
    24: ("Refresh cadence converted to guaranteed delivery", {"refresh.canal.delivery_guarantee": True}),
    25: ("Observed breaches converted to timeless platform compliance", {S+"platform_compliance": "always"}),
    26: ("Named sample expanded to nationwide instant updates", {"scope.national_rate": "instant",
         "scope.instant_updates_guaranteed": True}),
}


def _slot(result, path):
    *parents, last = path.split(".")
    for part in parents:
        result = result[int(part)] if isinstance(result, list) else result[part]
    return result, last


def validate(n, result):
    for path, value in EXPECTED[n].items():
        parent, name = _slot(result, path)
        require(encode(parent[name]) == encode(value), ERRORS[n][0])


def mutate(n, result):
    for path, value in ERRORS[n][1].items():
        parent, name = _slot(result, path)
        parent[name] = deepcopy(value)


def reverse_keys(value):
    if isinstance(value, dict):
        return {k: reverse_keys(v) for k, v in reversed(value.items())}
    if isinstance(value, list):
        return [reverse_keys(v) for v in value]
    return value


def prove(n):
    panel = fixture(n)
    saved = json.loads(encode(panel))
    decision = replay(panel)
    validate(n, decision)
    for restored in (saved, reverse_keys(saved)):
        require(encode(replay(restored)) == encode(decision), "Unstable replay")
    changed = deepcopy(decision)
    mutate(n, changed)
    reason, mutation = ERRORS[n]
    try:
        validate(n, changed)
    except ValueError as exc:
        require(str(exc) == reason, "Unexpected rejection")
    else:
        raise AssertionError("Incorrect result escaped validation")
    return dict(case=f"P095.{n:02}", pocket=f"C095.{n - (n > 7):02}", result="pass", replay="pass",
                fixture=saved, input_sha256=digest(saved), expected=EXPECTED[n], decision=decision,
                mutation=mutation, mutation_detected=reason)
