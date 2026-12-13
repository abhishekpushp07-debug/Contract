"""Independent observations and exact wrong decisions to catch on replay."""
from copy import deepcopy
from hashlib import sha256
import json

from .console import handle, validate
from .fixtures import expand, fixture

FACTS = {
    1: {"classification": "parser", "health.events.1.status": 200, "public.affected_feeds": ["documents"]},
    2: {"status": "open", "owner": None, "escalate": True, "blockers.0": "unassigned_escalation"},
    3: {"public.first_known_failure": "2026-05-12T06:05:00Z", "alert_at": "2026-05-12T06:15:00Z"},
    4: {"public.affected_lots": [dict(notice="T1", lot="A", revision="R1"),
                                 dict(notice="T4", lot="A", revision="R1")], "public.unresolved_files": 2},
    5: {"public.coverage.listing.state": "observed", "public.coverage.documents.state": "degraded",
        "public.affected_feeds": ["documents"]},
    6: {"regression.snapshots.0.redacted_headers": {"cookie": "[redacted]"},
        "regression.snapshots.0.credentials_retained": False, "health.events.0.headers_removed": 1},
    7: {"public.coverage.listing.state": "degraded", "public.coverage.amendments.state": "observed",
        "public.gap_visible": True},
    8: {"public.coverage.listing.last_reliable_at": "2026-05-12T07:00:00Z",
        "public.first_known_failure": "2026-05-12T08:00:00Z"},
    9: {"classification": "policy_access_review", "fetch_allowed": False, "next_step": "source_owner_review",
        "file_checks.1.consent_gate_review": "new-consent-gate"},
    10: {"next_step": "source_owner_review", "fetch_allowed": False, "review.retrieval": "withdrawn"},
    11: {"projection.deleted": 0, "projection.writes_frozen": True, "projection.preserved": 30},
    12: {"regression.snapshots.1.columns": ["Tender ID", "Title", "Documents", "File role"],
         "regression.changed": True, "regression.snapshots.0.role_column": 3,
         "regression.snapshots.1.role_column": 4, "fetch_allowed": False},
    13: {"regression.snapshots.0.passed": True, "regression.snapshots.1.passed": True,
         "regression.regression_passed": True, "regression.reader": "flat-register-2"},
    14: {"canary.observed": 5, "canary.limit": 5, "canary.notices": ["W1", "W2", "W3", "W4", "W5"],
         "canary.dispatched": 0},
    15: {"replay.historical_dispatch": False, "replay.start": "2026-05-12T07:00:00Z",
         "replay.end": "2026-05-12T08:00:00Z", "replay.feeds": ["amendments"], "replay.accepted": True},
    16: {"file_gaps.0.rechecked_at": "2026-05-12T08:05:00Z", "file_gaps.0.document": "prices",
         "manifests.0.published": ["annex-1", "annex-2", "annex-3", "annex-4", "prices"],
         "manifests.0.held": ["annex-1", "annex-2", "annex-3", "annex-4"],
         "manifests.0.missing": ["prices"], "public.unresolved_files": 0},
    17: {"amendments.0.amendment": "C9", "amendments.0.during_outage": True,
         "amendments.0.published_at": "2026-05-12T07:30:00Z", "amendments.0.observed_at": "2026-05-12T08:02:00Z"},
    18: {"alerts.0.disposition": "suppress_historical", "alerts.1.disposition": "suppress_historical",
         "alerts.0.urgent": False, "alerts.1.urgent": False},
    19: {"correction.recipients": ["a", "b", "c"], "correction.prior_notice": "notice-11",
         "correction.action": "draft_for_review", "correction.sent": False},
    20: {"status": "open", "trends.listing.successes": 1, "trends.listing.stable": False,
         "trends.listing.window_minutes": 90, "public.recovered_at": None,
         "public.first_known_failure": "2026-05-05T00:00:00Z"},
    21: {"root_cause.code": "file_role_label_changed", "root_cause.old_selector": "File role",
         "root_cause.new_selector": "Document type", "root_cause.impact": "attachment_roles_unreadable"},
    22: {"exposure.extrapolation": None, "exposure.missed": 8, "exposure.evaluated": 50,
         "exposure.unknown": 0, "exposure.unit": "sampled_lots"},
    23: {"recurrence.actions": ["review_official_link_refresh", "monitor_expiry"], "recurrence.occurrences": 3},
    24: {"status": "open", "public.unresolved_files": 2, "public.gap_visible": True,
         "repair.verified_at": "2026-05-12T10:20:00Z", "blockers": ["unresolved_files"]},
    25: {"repair.seconds_to_verified": 3300, "repair.triaged_at": "2026-05-12T10:05:00Z",
         "repair.verified_at": "2026-05-12T11:00:00Z"},
    26: {"recurrence.occurrences": 3, "recurrence.previous": ["episode-1", "episode-2"],
         "recurrence.owner": "files-team", "recurrence.period": "opening_quarter_IST",
         "recurrence.cause": "file_role_label_changed"},
}

DEFECTS = {
    1: ("countrywide_upstream_outage", {"classification": "countrywide_upstream_outage"}),
    2: ("unowned_closure", {"status": "closed", "escalate": False}),
    3: ("alert_time_as_onset", {"public.first_known_failure": "2026-05-12T06:15:00Z"}),
    4: ("source_wide_impact", {"public.affected_lots": "all_source_users"}),
    5: ("all_tenders_missing", {"public.coverage.listing.state": "missing"}),
    6: ("saved_cookie", {"regression.snapshots.0.redacted_headers": {"cookie": "session=fictional-test-cookie"},
                         "regression.snapshots.0.credentials_retained": True}),
    7: ("fresh_badge", {"public.coverage.listing.state": "fresh"}),
    8: ("failure_as_success", {"public.coverage.listing.last_reliable_at": "2026-05-12T08:00:00Z"}),
    9: ("retry_consent_gate", {"classification": "parser", "next_step": "retry_parser", "fetch_allowed": True}),
    10: ("withdrawn_route_automated", {"next_step": "automate_old_route", "fetch_allowed": True}),
    11: ("removed_prior_records", {"projection.deleted": 30, "projection.preserved": 0}),
    12: ("live_only_regression", {"regression.snapshots.1.columns": None, "fetch_allowed": True}),
    13: ("historical_parser_broken", {"regression.snapshots.0.passed": False, "regression.regression_passed": False}),
    14: ("full_site_crawl", {"canary.observed": 10000, "canary.limit": None, "canary.dispatched": 10000}),
    15: ("unbounded_alert_replay", {"replay.historical_dispatch": True, "replay.start": None}),
    16: ("page_as_file", {"file_gaps.0.rechecked_at": "2026-05-12T08:02:00Z"}),
    17: ("amendment_discarded", {"amendments": []}),
    18: ("historical_urgency", {"alerts.0.disposition": "urgent", "alerts.1.disposition": "urgent",
                               "alerts.0.urgent": True, "alerts.1.urgent": True}),
    19: ("mass_broadcast", {"correction.recipients": ["all"], "correction.sent": True}),
    20: ("instant_recovery", {"status": "closed", "trends.listing.stable": True}),
    21: ("unspecific_network_cause", {"root_cause.code": "internet_problem"}),
    22: ("national_extrapolation", {"exposure.extrapolation": {"national_percent": 16}}),
    23: ("restart_only", {"recurrence.actions": ["manual_restart"]}),
    24: ("unresolved_files_closed", {"status": "closed", "public.gap_visible": False}),
    25: ("edit_as_verification", {"repair.seconds_to_verified": 360, "repair.verified_at": "2026-05-12T10:11:00Z"}),
    26: ("unrelated_tickets", {"recurrence.occurrences": 1, "recurrence.previous": []}),
}


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True).encode()


def _location(obj, path):
    keys = [int(key) if key.isdigit() else key for key in path.split(".")]
    for key in keys[:-1]:
        obj = obj[key]
    return obj, keys[-1]


def check(decision, expected):
    for path, value in expected.items():
        try:
            node, key = _location(decision, path)
            actual = node[key]
        except (IndexError, KeyError, TypeError):
            raise AssertionError(path) from None
        if _encoded(actual) != _encoded(value):
            raise AssertionError(path)


def replay(data):
    return handle(expand(data))


def prove(n):
    data = fixture(n)
    encoded = _encoded(data)
    expected = deepcopy(FACTS[n])
    decision = replay(data)
    check(decision, expected)
    repeated = replay(json.loads(encoded))
    check(repeated, expected)
    if _encoded(decision) != _encoded(repeated):
        raise AssertionError("Unstable decision")
    label, patches = DEFECTS[n]
    altered = deepcopy(decision)
    for path, value in patches.items():
        node, key = _location(altered, path)
        node[key] = value
    try:
        check(altered, expected)
    except AssertionError as error:
        if str(error) != next(iter(expected)):
            raise
    else:
        raise AssertionError("Missed targeted defect")
    try:
        validate(expand(data), altered)
    except ValueError as error:
        if str(error) != "Incident decision mismatch":
            raise
    else:
        raise AssertionError("Accepted altered report")
    return dict(case=f"P088.{n:02}", pocket=f"C088.{n-int(n>7):02}", input_sha256=sha256(encoded).hexdigest(),
                fixture=data, expected=expected, decision=decision, mutation_detected=label, replay="pass", result="pass")
