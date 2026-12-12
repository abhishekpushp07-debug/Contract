"""Independent facts, deliberate faults and serialized second runs."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .report import history_before, validate, verify

OLD = "f7b1f4d8665255e4761ffd82309d868dcadc478d248ae3cc0c0000faaa0349e8"
NEW = "37d5f3d1592837029da1a4270c52b74b6706101032e683c8781ab1effbcb8ec9"
LARGE = "92bea2cce2d66ee97b6d6adb929058776dcdbcb71844f067ee518d5d939de5fc"
ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
PROMOTION = ["grant_checked", "budget_checked", "budget_active", "read_saved_response", "staged",
             "stream_closed", "checksum_verified", "verified", "referenced"]

EXPECTED = {
    1: {"network_started": False, "attempts.0.reason": "grant_expired",
        "attempts.0.dispatched": False, "history": []},
    2: {"state": "deferred", "attempts.0.reason": "bytes_day", "attempts.0.dispatched": False,
        "attempts.0.advertised_bytes": 4000000, "pending.file.count": 1},
    3: {"attempts.0.staging_key": "stage-step-1-1", "attempts.0.events": PROMOTION,
        "history.0.sha256": OLD},
    4: {"attempts.0.streaming_sha256": LARGE, "attempts.0.chunks": 60,
        "history.0.bytes": 3000000, "history.0.sha256": LARGE},
    5: {"attempts.0.reason": "byte_limit", "attempts.0.disposition": "discarded",
        "attempts.0.read_bytes": 200, "objects": [], "history": []},
    6: {"attempts.0.disposition": "discarded", "attempts.0.reason": "total_deadline",
        "attempts.0.staged_bytes": 90, "history": []},
    7: {"attempts.0.expected_bytes": 100000, "history.0.bytes": 100000},
    8: {"attempts.0.streaming_sha256": ABC, "history.0.bytes": 3, "history.0.sha256": ABC},
    9: {"attempts.0.strong_validator": True, "attempts.0.resumable": True,
        "attempts.1.request_offset": 60, "attempts.1.strong_validator": True,
        "attempts.1.events": ["grant_checked", "resume_eligible", "budget_checked", "budget_active",
                              "read_saved_response", "range_verified", *PROMOTION[4:]],
        "history.0.sha256": OLD},
    10: {"attempts.0.plan": "clean_fetch", "attempts.0.range_supported": False, "resumable": False},
    11: {"attempts.1.range_start": 100, "attempts.1.request_offset": 100,
         "attempts.1.status": 206, "attempts.1.concatenated": True, "history.0.sha256": OLD},
    12: {"attempts.1.concatenated": False, "attempts.1.reason": "offset_mismatch",
         "attempts.1.range_start": 101, "attempts.1.request_offset": 100,
         "attempts.1.read_bytes": 0, "history": []},
    13: {"attempts.1.plan": "clean_fetch", "attempts.1.reason": "validator_changed",
         "attempts.1.read_bytes": 0, "attempts.2.request_offset": 0, "attempts.2.status": 200,
         "attempts.2.read_bytes": 200, "history.0.sha256": NEW},
    14: {"attempts.1.restarted": True, "attempts.1.status": 200, "attempts.1.request_offset": 100,
         "attempts.1.concatenated": False, "history.0.sha256": NEW, "history.0.bytes": 200},
    15: {"history": [], "objects": [], "attempts.0.reason": "empty", "attempts.0.status": 200},
    16: {"attempts.0.access": "restricted", "attempts.0.reason": "restricted",
         "attempts.0.plan": "stop", "manifest": [], "history": []},
    17: {"attempts.0.reason": "incomplete", "attempts.0.expected_bytes": 600,
         "attempts.0.read_bytes": 500, "history": []},
    18: {"attempts.0.download_allowed": False, "attempts.0.disposition": "private_partial",
         "state": "interrupted", "resumable": True, "manifest": [], "objects": []},
    19: {"attempts.1.invalid_partial_removed": True, "attempts.1.reason": "corrupt_partial",
         "attempts.1.dispatched": False, "resumable": False, "history": []},
    20: {"attempts.1.dispatched": False, "attempts.1.reason": "retry_after",
         "attempts.1.plan": "wait_for_budget", "attempts.0.cooling_until_us": 1775563206000000,
         "pending.file.count": 1, "state": "deferred"},
    21: {"attempts.0.events": PROMOTION, "attempts.0.chunks": 2, "history.0.sha256": OLD},
    22: {"manifest.0.sha256": "ba6bb6d997ebe0bac5cd06b3e5f81f3dd0e5450171998d8c4f859f81bafe66a8",
         "manifest.0.bytes": 433, "manifest.0.captured_at": "2026-04-07T12:00:00.025000Z"},
    23: {"objects": [dict(sha256=OLD, bytes=200)], "attempts.0.state": "verified",
         "attempts.1.state": "verified", "history.0.sha256": OLD},
    24: {"history.0.sha256": OLD, "attempts.1.reason": "invalid",
         "attempts.1.disposition": "discarded", "manifest.0.sha256": OLD},
    25: {"attempts.0.staged_bytes": 100, "attempts.0.expected_bytes": 200,
         "attempts.1.reason": "validator_changed", "attempts.1.concatenated": False,
         "attempts.2.request_offset": 0, "attempts.2.read_bytes": 200,
         "history.0.sha256": NEW, "objects": [dict(sha256=NEW, bytes=200)]},
    26: {"attempts.0.reason": "total_deadline", "attempts.0.end_ms": 41, "history": []},
}


def _get(data, path):
    for name in path:
        data = data[int(name)] if isinstance(data, list) else data[name]
    return data


def _assertions(n, report):
    for path, value in EXPECTED[n].items():
        require(encode(_get(report, path.split("."))) == encode(value), "Unexpected " + path)
    rows = report["attempts"]
    if n == 9:
        require(rows[0]["etag_sha256"] == rows[1]["if_range_sha256"] == rows[1]["etag_sha256"],
                "Unbound If-Range")
    if n in (13, 25):
        require(rows[0]["etag_sha256"] != rows[1]["etag_sha256"] == rows[2]["etag_sha256"]
                and len(report["history"]) == 1, "Mixed revisions")
    if n == 23:
        require(len(report["history"]) == 1 and rows[0]["reference"] == rows[1]["reference"]
                == report["history"][0]["reference"], "Concurrent reference conflict")
    if n == 24:
        require(len(report["history"]) == 1 and history_before(report, 2) == report["history"],
                "Prior version lost")


def _fault(n, bad):
    rows = bad["attempts"]
    if n in (2, 9, 20):
        i = 0 if n == 2 else 1
        events = rows[i]["events"]
        if "read_saved_response" in events:
            events.remove("read_saved_response")
        events.insert(0, "read_saved_response")
        rows[i]["dispatched"] = True
        return f"attempts.{i}." + ("events.0" if n == 9 else "dispatched")
    if n in (4, 8):
        rows[0]["streaming_sha256"] = sha256(b"abc!" if n == 8 else b"zyx" * 1000000).hexdigest()
        return "attempts.0.streaming_sha256"
    if n == 16:
        rows[0]["access"] = "public"
        return "attempts.0.access"
    if n == 21:
        rows[0]["events"].remove("verified")
        return "attempts.0.events"
    if n == 23:
        bad["objects"].append(dict(bad["objects"][0]))
        require(len(bad["objects"]) != len(EXPECTED[n]["objects"]), "Missing duplicate")
        return "objects"
    if n == 24:
        prior = history_before(bad, 2)
        rows[1]["predecessor"] = None
        require(prior and history_before(bad, 2) == [], "Predecessor still available")
        return "attempts.1.predecessor"
    field = {5: "attempts.0.disposition", 25: "history.0.sha256"}.get(n, next(iter(EXPECTED[n])))
    *path, name = field.split(".")
    del _get(bad, path)[name]
    return field


def prove(n):
    panel = fixture(n)
    raw = encode(panel).encode()
    report = verify(panel)
    _assertions(n, report)
    bad = deepcopy(report)
    field = _fault(n, bad)
    try:
        validate(panel, bad)
    except ValueError as error:
        diagnostic = str(error)
        require(diagnostic == "Incorrect report." + field, "Wrong rejection")
    else:
        raise AssertionError("Undetected transfer fault")
    saved = json.loads(raw)
    require(encode(verify(saved)) == encode(report), "Unstable replay")
    return dict(case=f"P044.{n:02}", pocket=f"C044.{n - int(n > 11):02}",
                fixture=saved, input_sha256=sha256(raw).hexdigest(), expected=EXPECTED[n],
                decision=report, mutation_detected=diagnostic, result="pass", replay="pass")
