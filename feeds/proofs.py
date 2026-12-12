"""Case expectations are independent of the reader, history and fixture generators."""
from copy import deepcopy
from hashlib import sha256
import json

from policy.model import require
from validators.metadata import utc

from .examples import example
from .ledger import read_delivery, read_history
from .pipeline import import_batches

_D = "deliveries.0."
_R = "records.0."
_FIRST = _R + "versions.0."
_SECOND = _R + "versions.1."
_ID = "W/001/2026-27"
_KEY = "src-c4a2eaf78e6988552db31b349ea76995362ff8642d80b472fc99aa0b0efd9969"
_DEADLINE = "2026-06-15T17:00:00Z"
_PREVIOUS = "4bbd7a3f2e4cc1af5f7e26ad25b45f7d5c4c16b06b693539c913cf320f55e1c4"
_NEW = "331a3605ee53877895066164e686f806c81824d92ce974612037b8ae434aaf74"
_FACTS = {
    1: {"scope.coverage": "civil works", "scope.product": "civil"},
    2: {"redistribution": False, _D+"access.permitted": True,
        _D+"access.checks.derivative.reason": "prohibited"},
    3: {"scope.expected_interval_days": 1, "scope.cadence": "nightly"},
    4: {"scope.clock": "source_visibility", _FIRST+"lag_seconds": 10800},
    5: {"operator_history": [None, _PREVIOUS], _R+"supplier_id": "S001",
        _FIRST+"evidence.reference": _PREVIOUS, _SECOND+"evidence.reference": _NEW},
    6: {_R+"official_id": _ID, _R+"official_source": "WaterBoard"},
    7: {_FIRST+"original_url": None, _D+"warnings.0.code": "missing_original"},
    8: {_D+"compression": "gzip", _D+"filename": "works.csv", _FIRST+"title": "Drain repairs"},
    9: {_FIRST+"title": "पुल की मरम्मत", _D+"encoding": "utf-8"},
    10: {_D+"status": "quarantined", _D+"missing": ["official_source"],
         _D+"code": "header_mismatch", "records": []},
    11: {"operator_status": "rejected", _D+"row": 1, _D+"field": "amount",
         _D+"code": "invalid_field", _D+"expected": "INR decimal or null", "records": []},
    12: {_D+"status": "held", _D+"code": "checksum", "next_sequence": 12, "records": []},
    13: {"deliveries.1.missing": {"first": 13, "last": 13}, "deliveries.1.sequence": 14,
         "deliveries.1.code": "sequence_gap", "next_sequence": 13},
    14: {_D+"status": "incomplete", _D+"count": 100, _D+"received_count": 98, "records": []},
    15: {"effective_imports": 1, "deliveries.1.status": "duplicate", "deliveries.1.changes": [],
         "version_counts": [1, 1]},
    16: {"sibling_withdrawn": False, _SECOND+"withdrawn": True, _R+"lot": "01",
         "records.1.lot": "02", "version_counts": [2, 1]},
    17: {"version_counts": [2, 1], _FIRST+"deadline": "2026-06-12T17:00:00Z",
         _SECOND+"deadline": _DEADLINE, _FIRST+"evidence.reference": _PREVIOUS,
         _SECOND+"previous": _PREVIOUS, _SECOND+"evidence.reference": _NEW,
         _FIRST+"evidence.sequence": 12, _SECOND+"evidence.sequence": 13,
         "deliveries.1.status": "duplicate", "deliveries.1.changes": [],
         "deliveries.2.changes": [dict(kind="corrected", supplier_id="S001",
                                       official_id=_ID, lot="01", reference=_NEW)]},
    18: {_FIRST+"emd": None},
    19: {"warnings.0.supplier_id": "S001", "warnings.0.code": "stale_supplier_record",
         "warnings.0.lot": "01", _FIRST+"withdrawn": False},
    20: {"quality.missing_ids": ["W/020/2026-27"], "quality.intersection": 19,
         "quality.reference_count": 20},
    21: {"quality.union": 80, "quality.intersection": 50},
    22: {"quality.missing_files": [dict(official_id=_ID, lot="01", role="BOQ")],
         "quality.missing_file_count": 1},
    23: {_SECOND+"lag_seconds": 10800, _SECOND+"visible_at": "2026-06-02T06:00:00Z",
         _SECOND+"evidence.received_at": "2026-06-02T09:00:00Z", _SECOND+"deadline": _DEADLINE},
    24: {_D+"mapping": "v2", _FIRST+"zone": "East", _D+"header.13": "zone"},
    25: {_D+"status": "paused", _D+"code": "schema_review", _D+"missing": ["official_id"],
         "records": []},
    26: {"quality.missing_file_count": 5, "quality.scope.coverage": "civil works",
         "quality.scope.source_key": _KEY, "quality.scope.issuer_tenant": "district7",
         "quality.window": dict(start="2026-06-01T00:00:00Z", end="2026-06-05T00:00:00Z",
                                basis="visible_at")},
}


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


def _parent(report, path):
    *names, last = path.split(".")
    for name in names:
        report = report[int(name)] if name.isdigit() else report[name]
    return report, last


def _read(report, path):
    if path == "operator_history":
        return [v["previous"] for v in read_history(report, _KEY, "S001", "01")]
    if path == "operator_status":
        return read_delivery(report, 12)[0]["status"]
    if path == "sibling_withdrawn":
        return read_history(report, _KEY, "S001", "02")[-1]["withdrawn"]
    if path == "effective_imports":
        return sum(d["status"] == "applied" for d in report["deliveries"])
    if path == "version_counts":
        return [len(r["versions"]) for r in report["records"]]
    parent, name = _parent(report, path)
    return parent[int(name)] if name.isdigit() else parent[name]


def verify(number, report):
    for path, expected in _FACTS[number].items():
        try:
            observed = _read(report, path)
        except (KeyError, IndexError):
            raise ValueError("Missing " + path) from None
        require(_encode(observed) == _encode(expected), "Incorrect " + path)
    expected_status = "review" if number in (10, 11, 12, 13, 14, 25) else "complete"
    require(report["status"] == expected_status, "Unexpected import status")


def _corrupt(n, report):
    if n == 5:
        del report["records"][0]["versions"][1]["previous"]
        return "Broken predecessor"
    if n == 11:
        report["deliveries"][0]["status"] = "applied"
        return "Rejected field marked applied"
    if n == 15:
        report["deliveries"].append(deepcopy(report["deliveries"][0]))
    elif n == 16:
        # Misroute the sibling read by looking up only the shared supplier ID.
        first = next(r for r in report["records"] if r["supplier_id"] == "S001")
        report["records"][1]["versions"] = deepcopy(first["versions"])
    elif n == 17:
        versions = report["records"][0]["versions"]
        versions[:] = [{**versions[0], **versions[1]}]
    elif n == 23:
        new = report["records"][0]["versions"][1]
        new["lag_seconds"] = int((utc(report["as_of"]) - utc(new["visible_at"])).total_seconds())
    else:
        replacement = {4: "processing", 7: "https://water.example/", 9: "",
                       13: {"first": 14, "last": 14}, 18: 0, 20: ["W/001/2026-27"],
                       22: [dict(official_id=_ID, lot="01", role="SBD")]}
        path = next(iter(_FACTS[n]))
        parent, name = _parent(report, path)
        if n in replacement:
            parent[name] = replacement[n]
        else:
            del parent[name]
            return "Missing " + path
    return "Incorrect " + next(iter(_FACTS[n]))


def prove(number):
    fixture = example(number)
    decision = import_batches(deepcopy(fixture))
    verify(number, decision)
    mutated = deepcopy(decision)
    expected_reason = _corrupt(number, mutated)
    try:
        verify(number, mutated)
    except ValueError as error:
        require(str(error) == expected_reason, "Unrelated mutation failure")
    else:
        raise AssertionError("Missed mutation")
    second = import_batches(deepcopy(fixture))
    verify(number, second)
    require(_encode(decision) == _encode(second), "Non-repeatable delivery")
    return dict(case=f"P027.{number:02}", pocket=f"C027.{number - (number > 5):02}",
                fixture=fixture, input_sha256=sha256(_encode(fixture)).hexdigest(),
                expected=_FACTS[number], decision=decision, mutation_detected=expected_reason,
                result="pass", replay="pass")
