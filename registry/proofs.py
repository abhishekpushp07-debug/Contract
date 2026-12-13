"""Independent expected facts, exact counterclaims, and replayable synthetic evidence."""
from copy import deepcopy
from hashlib import sha256
import json

from policy.model import require
from .examples import fixture
from .model import encode
from .scope import publish_scope as replay

M = "matrix.0.measurement."
OFFICES = ["Office 1", "Office 2", "Office 3", "Office 4", "Office 5", "Office 6"]
LICENSED = [dict(authority_id="br-" + str(i), buyer=label, state="Bihar", district=None,
                 publishers=[dict(source_id="Vendor", state="Bihar", district=None)])
            for i, label in enumerate(OFFICES, 1)]
JUNE = dict(start="2026-06-01", end="2026-06-30")

EXPECTED = {
    1: {"direct_routes": ["A", "B"], "matrix.0.family": "NIC template A",
        "matrix.1.family": "NIC template A", "matrix.0.route": "https://a.example/register",
        "matrix.1.route": "https://b.example/register", "population.national_rate": None},
    2: {"matrix.0.state": "Bihar", "matrix.0.level": "state",
        "matrix.0.buyers": ["Water Resources", "Road Construction"]},
    3: {"matrix.0.buyers": ["WRD", "Roads"]},
    4: {"matrix.1.level": "municipal", "matrix.1.status": "excluded", "direct_routes": ["A"],
        "regions.0.municipal_rate": None, "matrix.1.measurement": None},
    5: {"matrix.0.monitored_events": ["award", "notice"],
        "matrix.0.event_gaps": ["amendment", "cancellation"]},
    6: {"matrix.0.file_capabilities": {"NIT": "open", "CAD": "restricted"},
        M+"attachment_roles.NIT.captured": 1, M+"attachment_roles.CAD.restricted": 1},
    7: {"observation_window": JUNE, M+"window": JUNE, M+"source_days.checked.0": "2026-06-01",
        M+"source_days.checked.29": "2026-06-30", "live": False},
    8: {"matrix.1.status": "offline_only", "selected_routes": ["A"], "matrix.1.measurement": None},
    9: {"licensed_authorities": LICENSED, "licensed_authority_count": 6, "licensed_routes": ["Vendor"], "direct_routes": [],
        "matrix.0.channel": "licensed"},
    10: {"direct_routes": ["A", "B"], "licensed_authorities": LICENSED, "licensed_authority_count": 6, "licensed_routes": ["Vendor"]},
    11: {"matrix.0.status": "unverified", "matrix.0.verified_on": None, "monitored_routes": 0},
    12: {"overlaps.0.sources": ["A", "B"], "overlaps.0.notice_units": 1,
         M+"notice_units": 1, "matrix.1.measurement.notice_units": 1},
    13: {"source_day_totals": dict(selected=2, checked=0, missed=0, uncertain=2),
         M+"source_days.uncertain": ["2026-06-01", "2026-06-30"],
         "matrix.0.owned": False, "matrix.0.status": "unowned", "monitored_routes": 0,
         "publication_allowed": False},
    14: {M+"window": dict(start="2026-06-15", end="2026-06-30"),
         M+"source_days.checked.0": "2026-06-15", "matrix.0.since": "2026-06-15"},
    15: {M+"eligible.notice": 1, M+"excluded_types": {"memo": 1}, M+"included_types": {"works": 1},
         M+"notice_units": 1},
    16: {M+"eligible.amendment": 1, M+"included_types": {"deadline": 1},
         M+"excluded_types": {"footer": 1}},
    17: {M+"attachment_counts.accessible": 1, M+"attachment_counts.gated": 1,
         M+"attachment_roles.BOQ.capture_rate": None, M+"attachment_roles.NIT.capture_rate": 1.0},
    18: {"monitored_routes": 12, "population.national_sources": None, "population.national_rate": None,
         "warnings.0": "The sample excludes the unsampled long tail of publishers."},
    19: {M+"downtime.intervals": [dict(start="2026-06-04T11:00:00Z", end="2026-06-04T13:00:00Z")],
         M+"downtime.seconds": 7200, M+"downtime.excluded_seconds": 0,
         M+"source_days.selected.3": "2026-06-04"},
    20: {"definition.id": "v2", "definition.unit": "package", "definition_history.0.unit": "tender",
         "definition_history.0.id": "v1", "trend_rebased": False, M+"notice_units": 2},
    21: {"population.rural_sources": None, "population.rural_rate": None,
         "matrix.1.status": "unverified", "matrix.1.level": "rural"},
    22: {"regions.0.district": "D", "regions.0.excluded": ["City"],
         "regions.0.caveat": "Only the named routes and checked dates are measured. "
         "Other publishers are unmeasured. Excluded from monitored routes are City."},
    23: {M+"attachment_roles": {
        "NIT": dict(accessible=100, captured=95, capture_rate=0.95, gated=0, restricted=0, unknown=0),
        "BOQ": dict(accessible=100, captured=60, capture_rate=0.6, gated=0, restricted=0, unknown=0)}},
    24: {"monthly_review.2026-06.proposed": ["B", "C", "D"],
         "monthly_review.2026-07.verified_effective": ["B"], "monthly_review.2026-06.monitored": ["A"],
         "matrix.1.status": "unmeasured", "matrix.2.status": "unverified"},
    25: {"claims.0.supported": False, "claims.0.reasons": ["event_not_monitored", "broader_than_sample"],
         "claims.0.checked_days": []},
    26: {"effective_on": "2026-07-01", "observation_window": JUNE, M+"window": JUNE, "live": False}
}

# Each altered statement independently contradicts one required fact.
FAULTS = {
    1: ("direct_routes", ["One nationwide source"]),
    2: ("matrix.0.buyers", ["All Bihar issuers"]),
    3: ("matrix.0.buyers", ["All government buyers"]),
    4: ("matrix.1.status", "monitored"),
    5: ("matrix.0.monitored_events", ["amendment", "award", "cancellation", "notice"]),
    6: ("matrix.0.file_capabilities", {"NIT": "open", "CAD": "open"}),
    7: ("observation_window", "all time"),
    8: ("selected_routes", ["A", "Board"]),
    9: ("direct_routes", ["Vendor"]),
    10: ("direct_routes", OFFICES),
    11: ("matrix.0.status", "monitored"),
    12: ("overlaps.0.notice_units", 2),
    13: ("publication_allowed", True),
    14: (M+"window", JUNE),
    15: (M+"included_types", {"works": 1, "memo": 1}),
    16: (M+"included_types", {"deadline": 1, "footer": 1}),
    17: (M+"attachment_counts.accessible", 2),
    18: ("population.national_sources", 12),
    19: (M+"downtime.intervals", []),
    20: ("definition_history.0.unit", "package"),
    21: ("population.rural_rate", 1.0),
    22: ("regions.0.caveat", "All D sources covered."),
    23: (M+"attachment_roles", {"all documents": {"capture_rate": 0.95}}),
    24: ("monthly_review.2026-06.monitored", ["A", "B", "C", "D"]),
    25: ("claims.0.supported", True),
    26: ("effective_on", "complete for all time"),
}


def _get(obj, path):
    for part in path.split("."):
        obj = obj[int(part)] if type(obj) is list else obj[part]
    return obj


def verify(n, decision):
    for path, expected in EXPECTED[n].items():
        try:
            fact = _get(decision, path)
        except (KeyError, IndexError, TypeError) as error:
            raise ValueError("Missing " + path) from error
        require(encode(fact) == encode(expected), "Incorrect " + path)


def prove(n):
    version = fixture(n)
    payload = encode(version)
    decision = replay(version)
    verify(n, decision)
    second = replay(json.loads(payload))
    require(encode(second) == encode(decision) and encode(version) == payload, "Replay changed")
    bad = deepcopy(decision)
    path, changed = FAULTS[n]
    parent, _, field = path.rpartition(".")
    (_get(bad, parent) if parent else bad)[field] = changed
    try:
        verify(n, bad)
    except ValueError as exc:
        require(str(exc) == "Incorrect " + path, "Unexpected mutation failure")
    else:
        raise AssertionError("Accepted unsupported claim")
    return dict(case=f"P091.{n:02}", pocket=f"C091.{n-(n>9):02}", fixture=version, kind="synthetic",
                input_sha256=sha256(payload).hexdigest(), decision=decision, expected=deepcopy(EXPECTED[n]),
                replay="pass", result="pass", mutation_detected="Incorrect " + path,
                rejected_value=deepcopy(changed))
