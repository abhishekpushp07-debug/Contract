"""Fixed expectations and independent negative checks for the synthetic draws."""
from copy import deepcopy
from hashlib import sha256
import json

from policy.model import require
from registry.model import encode
from .examples import fixture
from .review import replay

UNIT = "road@2026-01-25"
DIRECTORY = "fc7494393a5c29afea2d195da9bf4ae5e46c7c78b73c875a273a77cc04d84bab"
FRAME = "81a344ff3456ca6a26e32aa3bdb8e2c1d7590ec5c403d313fd639be897e7e083"
OBS = "observations.0."
TWO = [UNIT, "road@2026-01-26"]
READINGS = [dict(reviewer="reader-a", count=8), dict(reviewer="reader-b", count=10)]
DISTRICTS = ["Gaya", "Araria", "Patna", "Jamui", "Kaimur"]
EXPECTED = {
    1: {"selected_ids": TWO, "unit": "publisher-day", "sampled": 2},
    2: {"selected_ids": ["cppp@2026-01-25", "gem@2026-01-26"], "strata.0.level": "central",
        "strata.1.level": "central", "strata.0.source": "cppp", "strata.1.source": "gem"},
    3: {"strata.0.family": "NIC", "strata.1.family": "State Gateway", "strata.0.state": "Bihar",
        "strata.1.state": "Kerala", "states.sampled_count": 2},
    4: {"selected_ids": [f"archive{i}@2026-01-25" for i in range(5)],
        **{f"strata.{i}.district": name for i, name in enumerate(DISTRICTS)},
        **{f"strata.{i}.level": "district" for i in range(5)},
        **{f"frame.directory.sources.{i}.archive": True for i in range(5)}},
    5: {"selected_ids": ["circle@2026-02-04"], "strata.0.volume": "low", "strata.0.eligible": 30,
        "frame.directory.sources.0.monthly": 1},
    6: {"strata.0.language": "hi", "strata.0.format": "scan", "selected_ids": ["office@2026-01-25"]},
    7: {"strata.0.category": "heavy", "strata.0.probability": 1.0, "strata.0.weight": 1.0,
        "strata.1.category": "ordinary", "strata.1.probability": 1/3, "strata.1.weight": 3.0,
        "selected_ids": ["road@2026-01-27", "road@2026-01-30", "road@2026-01-31", "road@2026-02-01"],
        "national_rate": None},
    8: {"selected_ids": TWO, "units.0.weekend": True, "units.1.holiday": True},
    9: {"units.0.archive": True, OBS+"closed_candidates": ["R-0"], OBS+"count": 1,
        OBS+"evidence.snapshot.pages.0.entries.0.closed_at": "2026-01-25T02:00:00Z"},
    10: {"timezone": "IST +05:30", "units.0.day": "2026-01-25", OBS+"count": 1,
         OBS+"evidence.snapshot.pages.0.entries.0.published_at": "2026-01-24T21:30:00Z",
         "frame.window.start": "2026-01-24T18:30:00Z", "frame.window.end": "2026-01-25T18:30:00Z"},
    11: {"directory_sha256": DIRECTORY, "frame.directory.edition": "D1", "frame_sha256": FRAME,
         "selected_ids": [UNIT]},
    12: {"seed": 181, "frame_sha256": "23fe31dee0ffb709c2c57341a2fce384aa95d9f3701f5dfc326691fc14dfe4ab",
         "selected_ids": ["road@2026-01-27", "road@2026-01-30", "road@2026-01-31"]},
    13: {"selected_ids": ["down@2026-01-25", "quiet@2026-01-25", UNIT], "source": "official_directory",
         "strata.0.prior_availability": "unavailable", "strata.1.volume": "quiet"},
    14: {"assignment": dict(reviewer="enumerator", tenant="demo", frame_sha256=FRAME, timezone="IST +05:30",
                            tasks=[dict(id=UNIT, source="road", day="2026-01-25",
                                        route="https://road.example/notices", buyers=["road office"],
                                        archive=False, scope_reference="scope-road")])},
    15: {OBS+"evidence.snapshot_sha256": "708eb0d68241bbefd1708e1f08619c2cf579b1fe69851f11a46b8a680c38c479",
         OBS+"evidence.snapshot.captured_at": "2026-01-26T02:00:00Z",
         OBS+"evidence.snapshot.pages.0.entries.0.id": "R-0", OBS+"status": "enumerated"},
    16: {OBS+"pages": [1], OBS+"missing_pages": [2, 3], OBS+"status": "partial", OBS+"count": None},
    17: {OBS+"status": "unavailable", OBS+"count": None, "sampled": 1, "selected_ids": [UNIT]},
    18: {OBS+"evidence.reviews": READINGS, OBS+"status": "disputed", OBS+"disputed": True, OBS+"count": None},
    19: {OBS+"evidence.reviews": READINGS, OBS+"status": "adjudicated", OBS+"rows": 10, OBS+"count": 8,
         OBS+"evidence.resolution": dict(by="reader-c", count=8, rationale="Two duplicate revisions of R-0 and R-1")},
    20: {"units.0.probability": 0.25, "units.0.weight": 4.0, "strata.0.eligible": 4},
    21: {OBS+"rows": 3, "cluster": "publisher-day", "independent_rows": False,
         "warnings.0": "Rows within a publisher-day are dependent. Account for repeated publishers too."},
    22: {"planning.source_days": 577, "planning.prevalence_bp": 5000, "planning.margin_bp": 500,
         "planning.effect_percent": 150, "planning.confidence": 95, "planning.guaranteed": False,
         "planning.method": "normal approximation, large population"},
    23: {"holdout.count": 10, "holdout.tuning_allowed": False, "sampled": 16,
         "holdout.sha256": "8dc759904ff330892d05eeb86f6469f875a5015b7b629b8ee0756130a84174bf",
         "selected_ids": ["road@2026-01-31", "road@2026-02-01", "road@2026-02-12",
                          "road@2026-02-15", "road@2026-02-20", "road@2026-02-21"]},
    24: {"proposal_status": "rejected", "rejection": "Duplicate source-day", "sampled": 1,
         "replacement": False, "selected_ids": [UNIT]},
    25: {"directory_sha256": "6cba037dc3cbdcdd7bbb5c4c49042b1aa56de8efb5bd87ab9ff0981cfc0d2cb0",
         "frame_sha256": "9f35180043f3e7e7f684a33e7e5ef5be422795ac8d8e188928a0bf0180666425",
         "frame.directory.edition": "D1", "seed": 181, "method": "sha256-rank-v1",
         "drawn_at": "2026-01-19T03:30:00Z", "frozen_at": "2026-01-18T08:00:00Z",
         "exclusions": [dict(source="restricted", reason="denied", reference="scope-restricted")]},
    26: {"states.sampled": ["Bihar", "Kerala", "Odisha"], "states.unsampled": ["Punjab", "Sikkim"],
         "states.sampled_count": 3, "states.unsampled_count": 2, "states.verified_count": None,
         "strata.3.status": "unsampled", "strata.4.status": "unsampled"}
}

FAULTS = {
    1: ("selected_ids", ["road@2026-01-25..26"]),
    2: ("selected_ids", ["cppp@2026-01-25"]),
    3: ("strata.1.family", "Generic state portal"),
    4: ("selected_ids", ["off-frame@2026-01-25"]),
    5: ("strata.0.eligible", 0),
    6: ("strata.0.language", "en"),
    7: ("national_rate", 0.75),
    8: ("selected_ids", []),
    9: (OBS+"closed_candidates", []),
    10: ("units.0.day", "2026-01-24"),
    11: ("selected_ids", [UNIT, "late@2026-01-25"]),
    12: ("selected_ids", [UNIT, "road@2026-01-28", "road@2026-01-31"]),
    13: ("selected_ids", [UNIT]),
    14: ("assignment", dict(EXPECTED[14]["assignment"], product_list=["R-0"])),
    15: (OBS+"evidence", dict(route="https://road.example/notices")),
    16: (OBS+"status", "enumerated"),
    17: (OBS+"count", 0),
    18: (OBS+"count", 9),
    19: (OBS+"count", 10),
    20: ("units.0.weight", 0.25),
    21: ("independent_rows", True),
    22: ("planning.guaranteed", True),
    23: ("holdout.tuning_allowed", True),
    24: ("sampled", 2),
    25: ("", dict(seed=181)),
    26: ("states.verified_count", 5)
}


def _get(obj, path):
    for part in path.split(".") if path else ():
        obj = obj[int(part)] if type(obj) is list else obj[part]
    return obj


def verify(n, decision):
    for path, fact in EXPECTED[n].items():
        try:
            actual = _get(decision, path)
        except (KeyError, IndexError, TypeError) as error:
            raise ValueError("Missing " + path) from error
        require(encode(actual) == encode(fact), "Incorrect " + path)


def prove(n):
    request = fixture(n)
    data = encode(request)
    decision = replay(request)
    verify(n, decision)
    require(encode(replay(json.loads(data))) == encode(decision) and data == encode(request),
            "Unstable replay")
    altered = deepcopy(decision)
    path, value = FAULTS[n]
    if path:
        parent, _, name = path.rpartition(".")
        _get(altered, parent)[name] = deepcopy(value)
    else:
        altered = deepcopy(value)
    expected_error = {15: "Missing " + OBS + "evidence.snapshot_sha256",
                      25: "Missing directory_sha256"}.get(n, "Incorrect " + path)
    try:
        verify(n, altered)
    except ValueError as error:
        require(str(error) == expected_error, "Wrong failure")
    else:
        raise AssertionError("Incorrect claim accepted")
    return dict(case=f"P092.{n:02}", pocket=f"C092.{n - (n > 18):02}", kind="synthetic",
                fixture=request, input_sha256=sha256(data).hexdigest(), decision=decision,
                expected=deepcopy(EXPECTED[n]), mutation_detected=expected_error,
                rejected_value=deepcopy(value), result="pass", replay="pass")
