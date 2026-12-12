"""Independent facts and deliberate, case-specific counterexamples."""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json

from . import explain
from .fixtures import fixture


_BOARD = "https://water.gov.example/notices/46"
_MIRROR = "https://gazette.gov.example/water/46"
_FIRST = "7e6d01582023a29fb734af0bc61abc6f928111aabc22705be8035ca0e2bd194a"
_NEXT = "d9cb6bbe4f49bc69570a4137b1891eabc0934600cf450cdb3f99b1189c9fed10"
_PDF = "779cd37011114c32c154d37ea4bbc58a7272fb17433cbf18d3bbe61ecc90a249"
_TABLE = "b79ddd3bb9848090c639a8ecde1fa6fccffb06da5ca4b45ef82fbe0559d11414"
_LISTING = "605ec0267801acf01002fdb1dda44c320f71250b73c9f2b2fb0d8ab53a180ca9"
_OBSERVED = "2026-03-04T11:06:00Z"
_FETCHED = "2026-03-04T11:07:00Z"
_PROCESSED = "2026-03-04T11:09:00Z"
_DEADLINE = "2026-03-31T11:30:00Z"
_A = "fields.deadline.observations.0."
_B = "fields.deadline.observations.1."
_T = _A + "source_time."
_EXPECTED = {
    1: {"fields.opening.observations.0.raw": "09:30",
        "fields.opening.observations.0.source_time.raw": "09:30",
        "fields.opening.observations.0.source_time.time": "09:30",
        "fields.opening.observations.0.source_time.utc": None},
    2: {"fields.issued.observations.0.raw": "02/03/26",
        "fields.issued.observations.0.source_time.raw": "02/03/26",
        "fields.issued.observations.0.source_time.date": None},
    3: {_T+"zone_text": "IST", _T+"timezone": "Asia/Kolkata", _T+"zone_origin": "explicit",
        _T+"utc": _DEADLINE},
    4: {_T+"timezone": "UTC", _T+"zone_origin": "source_default",
        _T+"zone_evidence": dict(kind="official", source="Water board time convention, section 2",
                                 observed_at="2026-02-20T08:00:00Z"),
        _T+"utc": "2026-03-19T16:45:00Z", _A+"evidence.source_key": "water"},
    5: {_T+"reason": "ambiguous_date", _T+"raw": "04/05/2026", _T+"date": None, _T+"utc": None},
    6: {_T+"raw": "31 March", _T+"month_day": "03-31", _T+"precision": "day",
        _T+"date": None, _T+"time": None, _T+"utc": None},
    7: {_T+"raw": "", _T+"utc": None, _T+"time": None, _T+"reason": "missing_time"},
    8: {"fields.deadline.first_seen": "2026-03-04T10:04:00Z",
        _A+"observed_at": "2026-03-04T10:04:00Z", _B+"observed_at": "2026-03-04T10:10:00Z"},
    9: {"fields.title.observations.0.fetched_at": _FETCHED,
        "fields.title.observations.0.processed_at": _PROCESSED},
    10: {_A+"processed_at": _PROCESSED, _A+"fetched_at": _FETCHED,
         _B+"processed_at": "2026-03-04T11:16:00Z"},
    11: {"fields.deadline.first_seen": _OBSERVED, "fields.deadline.last_seen": "2026-03-11T11:06:00Z",
         _B+"observed_at": "2026-03-11T11:06:00Z"},
    12: {_A+"skew_seconds": 90, _A+"server_at": "2026-03-04T11:08:30Z",
         _A+"fetched_at": _FETCHED, _A+"processed_at": _PROCESSED},
    13: {_A+"valid_from": "2026-03-05T08:00:00Z", _A+"observed_at": _OBSERVED,
         _A+"processed_at": _PROCESSED, "effective_order.0.valid_from": "2026-03-05T08:00:00Z"},
    14: {_A+"sequence": 7, _B+"sequence": 12, _A+"observed_at": _OBSERVED, _B+"observed_at": _OBSERVED},
    15: {_A+"parser_version": "reader-A", _B+"parser_version": "reader-B",
         _A+"evidence.sha256": _FIRST, _B+"evidence.sha256": _FIRST},
    16: {"fields.amount.observations.0.normalization_version": "money-3",
         "fields.amount.observations.1.normalization_version": "money-4",
         "fields.amount.observations.1.raw": "₹2,50,000"},
    17: {_A+"evidence": dict(source_key="water", url=_BOARD, sha256=_FIRST),
         _B+"evidence": dict(source_key="gazette", url=_MIRROR, sha256=_FIRST)},
    18: {_A+"evidence": dict(source_key="water", url=_BOARD, sha256=_FIRST),
         _B+"evidence": dict(source_key="water", url=_BOARD, sha256=_NEXT),
         _A+"raw": "2026-03-31 17:00 IST", _B+"raw": "2026-04-01 15:00 IST"},
    19: {_A+"evidence": dict(source_key="water", url=_BOARD+".pdf", sha256=_PDF, page=4),
         _A+"raw": "2026-03-31 17:00 IST"},
    20: {_A+"evidence": dict(source_key="water", url=_BOARD+".csv", sha256=_TABLE,
                             cell=dict(table="schedule", row=3, column=2)),
         _A+"raw": "2026-03-31 17:00 IST"},
    21: {"fields.status.observations.0.raw": "open", _T+"utc": _DEADLINE,
         "inferences": [dict(name="status", value="closed", origin="inferred", rule="elapsed_deadline",
                             as_of="2026-03-31T12:00:00Z", deadline_field="deadline", sequence=1)]},
    22: {_A+"raw": "2026-03-26", _B+"raw": "2026-03-28", _A+"evidence.url": _BOARD,
         _B+"evidence.url": _MIRROR, "fields.deadline.conflicts": [dict(event_id=None, sequences=[1, 2])]},
    23: {"effective_order": [
        dict(id="extension", valid_from="2026-03-06T08:00:00Z", sequences=[9]),
        dict(id="correction", valid_from="2026-03-06T08:00:00Z", sequences=[14])]},
    24: {"effective_order": [
        dict(id="initial", valid_from="2026-03-04T08:00:00Z", sequences=[1, 3]),
        dict(id="revised", valid_from="2026-03-05T08:00:00Z", sequences=[2])],
         "fields.deadline.observations.2.observed_at": "2026-03-12T11:06:00Z",
         "fields.deadline.observations.2.valid_from": "2026-03-04T08:00:00Z"},
    25: {_T+"zone_text": "UTC+05:30", _T+"time": "17:00", _T+"utc": _DEADLINE},
    26: {"record_id": "water-46", "fields.deadline.first_seen": _OBSERVED,
         "fields.deadline.conflicts": [],
         "fields.deadline.last_seen": "2026-03-05T11:06:00Z",
         _A+"raw": "2026-03-31", _T+"precision": "day", _T+"utc": None,
         _A+"evidence": dict(source_key="water", url=_BOARD, sha256=_LISTING),
         _A+"observed_at": _OBSERVED, _A+"fetched_at": _FETCHED, _A+"processed_at": _PROCESSED,
         _A+"parser_version": "reader-A", _A+"normalization_version": "mapping-1",
         _B+"evidence": dict(source_key="water", url=_BOARD+".pdf", sha256=_PDF, page=4),
         _B+"raw": "2026-03-31 17:00 IST", _B+"source_time.utc": _DEADLINE,
         _B+"observed_at": "2026-03-05T11:06:00Z", _B+"fetched_at": "2026-03-05T11:07:00Z",
         _B+"processed_at": "2026-03-05T11:09:00Z", _B+"parser_version": "reader-B",
         _B+"normalization_version": "mapping-2"},
}


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _parent(report, path):
    *keys, last = path.split(".")
    for part in keys:
        report = report[int(part)] if part.isdigit() else report[part]
    return report, last


def verify(n, report):
    for path, expected in _EXPECTED[n].items():
        try:
            parent, key = _parent(report, path)
            actual = parent[key]
        except (KeyError, TypeError, IndexError) as error:
            raise AssertionError(f"Missing {path}") from error
        if _encode(actual) != _encode(expected):
            raise AssertionError(f"Unexpected {path}")
    return deepcopy(_EXPECTED[n])


_REMOVE = {
    3: _T+"timezone", 4: _T+"zone_evidence", 5: _T+"date", 6: _T+"precision",
    8: "fields.deadline.first_seen", 11: "fields.deadline.last_seen",
    14: _A+"sequence", 15: _A+"parser_version", 16: "fields.amount.observations.1.normalization_version",
    17: _B+"evidence.url", 19: _A+"evidence.page", 20: _A+"evidence.cell",
    23: "effective_order", 25: _T+"utc",
}


def corrupt(n, panel, report):
    """Break only the historical claim under test. Keep the positive replay intact."""
    damaged = deepcopy(report)
    if n in _REMOVE:
        path = _REMOVE[n]
        parent, key = _parent(damaged, path)
        del parent[key]
        return damaged, f"Removed {path} and submitted the remaining assertion for verification"
    if n in (1, 2):
        key = "opening" if n == 1 else "issued"
        fact = damaged["fields"][key]["observations"][0]
        fact["raw"] = fact["source_time"]["raw"] = "09:30:00" if n == 1 else ""
        return damaged, f"Replaced the original {key} wording with {fact['raw']!r}"
    if n == 9:
        title = damaged["fields"]["title"]["observations"][0]
        title["fetched_at"] = title["processed_at"]
        return damaged, "Used processing time for the response fetch"
    facts = damaged["fields"]["deadline"]["observations"]
    first = facts[0]
    if n == 7:
        first["source_time"].update(time="00:00", reason=None, utc="2026-03-04T00:00:00Z")
        return damaged, "Supplied a midnight deadline for a blank field"
    if n == 10:
        first["processed_at"] = facts[1]["processed_at"]
        return damaged, "Assigned the second extraction's processing clock to the first"
    if n == 12:
        first["fetched_at"] = first["processed_at"]
        delta = datetime.fromisoformat(first["server_at"]) - datetime.fromisoformat(first["fetched_at"])
        first["skew_seconds"] = int(delta.total_seconds())
        return damaged, "Computed skew against the processing clock instead of the fetch"
    if n == 13:
        first["valid_from"] = damaged["effective_order"][0]["valid_from"] = first["processed_at"]
        return damaged, "Dated the extension by processing time"
    if n == 18:
        facts[1]["evidence"]["sha256"] = first["evidence"]["sha256"]
        return damaged, "Linked the new extraction to the digest of the earlier bytes"
    if n == 21:
        merged = deepcopy(panel)
        # Misread the inferred status as the declaration before building the history.
        merged.pop("elapsed_status")
        merged["observations"][0]["fields"][1]["raw"] = report["inferences"][0]["value"]
        return explain(merged), "Combined the inferred and declared status before export"
    if n == 22:
        facts.pop()
        return damaged, "Removed the second issuer assertion from the field history"
    if n == 24:
        damaged["effective_order"] = []
        return damaged, "Emptied the preserved amendment sequence after republication"
    if n == 26:
        facts[1]["observed_at"] = facts[1]["processed_at"]
        return damaged, "Copied processing time into the observation in the deadline chain"
    raise AssertionError("Missing evidence control")


def prove(n):
    panel = fixture(n)
    frozen = _encode(panel)
    report = explain(panel)
    expected = verify(n, report)
    replay = json.loads(frozen)
    if _encode(panel) != frozen or _encode(explain(replay)) != _encode(report):
        raise AssertionError("Changed input or unstable replay")
    replay["observations"].reverse()
    if _encode(explain(replay)) != _encode(report):
        raise AssertionError("Input order changed the history")
    mutant, description = corrupt(n, panel, report)
    try:
        verify(n, mutant)
    except AssertionError:
        return dict(kind="synthetic", case=f"P019.{n:02}", pocket=f"C019.{n-(n > 17):02}",
                    fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(), expected=expected,
                    decision=report, replay="pass", mutation_detected=description, result="pass")
    raise AssertionError("Missed a field history mutation")
