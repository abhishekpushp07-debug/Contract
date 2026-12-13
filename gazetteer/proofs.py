"""Independent observations and deliberate errors for the public examples."""

from copy import deepcopy
from hashlib import sha256
import json

from .examples import fixture
from .release import apply_reference_release


# Paths refer to observable facts. A star reads a field across the entire list.
A, B, C = "results.0.", "results.1.", "results.2."
R, S = "state:11/district:R", "state:11/district:S"
V, W = "state:11/village:20", "state:11/village:21"
EXPECTED = {
    1: {"directory.*.key": ["state:11", "ut:12"], "directory.*.kind": ["state", "ut"],
        "directory.*.short": ["NL", "NL"], "directory.*.code": ["11", "12"]},
    2: {A + "key": "state:11/district:101", "release": "A",
        A + "candidates.0.ancestors.0.name": "Northland", A + "candidates.0.code": "101",
        B + "key": "state:22/district:101", B + "candidates.0.ancestors.0.name": "Eastland"},
    3: {A + "candidates.0.parent": R, A + "precision": "subdistrict", A + "district": R},
    4: {A + "key": V, B + "key": "state:11/city:20", A + "precision": "village",
        A + "city": None, B + "precision": "city"},
    5: {"results.*.key": ["state:11/municipality:1", "state:11/municipality:2"],
        "results.*.candidates.0.parent": ["state:11/agglomeration:H"] * 2},
    6: {"published": "2025-07-01", "downloaded": "2025-07-14",
        "archive.0.published": "2025-07-01"},
    7: {A + "district": R, B + "district": S, "directory.3.end": "2025-03-31",
        "directory.4.start": "2025-04-01", "directory.3.parent": R, "directory.4.parent": S},
    8: {"directory.*.name": ["Northland", "D_old", "D_new"], "directory.1.end": "2025-03-31",
        "directory.2.start": "2025-04-01", "results.*.key": [R, R],
        "results.*.candidates.0.name": ["D_old", "D_new"]},
    9: {A + "key": V, B + "key": V, A + "candidates.0.matches": [
            {"form": "historical", "text": "Nawapur", "evidence": "map-1909"}]},
    10: {"directory.1.names.0.text": "फ़रीद", A + "assertion.raw": "फ़रीद",
         A + "key": R, A + "candidates.0.matches.0.form": "hi"},
    11: {"directory.*.key": ["state:11", R], "directory.1.names.*.text":
         ["Darbhanga", "Darbhanga", "Darbhāngā"], "directory.1.names.*.evidence":
         ["table-latin-1", "table-latin-2", "table-latin-3"], A + "candidates.*.key": [R]},
    12: {B + "key": "state:11/village:9", A + "key": "state:11/village:7",
         "directory.2.end": "2025-03-31", "directory.2.successors": ["state:11/village:9"],
         "directory.3.start": "2025-04-01"},
    13: {A + "key": None, A + "status": "ambiguous",
         A + "candidates.*.key": [V, W, "state:11/village:22"],
         A + "candidates.*.parent": [R, S, "state:11/district:T"]},
    14: {B + "city": None, A + "candidates.*.kind": ["block", "municipality"],
         A + "status": "ambiguous", B + "precision": "block", C + "city": "state:11/municipality:M"},
    15: {A + "point": None, A + "city": None, A + "precision": "district", A + "key": R},
    16: {"directory.2.mapping": "quarantined", A + "withheld.0.reason": "quarantined",
         A + "key": None, A + "district": None, "directory.*.key": ["state:11", R, V]},
    17: {A + "district": None, A + "status": "incomplete", A + "key": None,
         "directory.2.mapping": "incomplete", A + "assertion.raw": "Islet"},
    18: {"warnings": [], "directory.*.key": ["state:11", "state:11/block:11", R, "state:11/town:11"],
         "results.*.precision": ["block", "town"], "results.*.status": ["resolved", "resolved"]},
    19: {"diffs.*.added": [["state:11/subdivision:E", "state:11/subdivision:W"]],
         "diffs.0.removed": [], "diffs.0.previous": "A", "diffs.0.release": "B"},
    20: {B + "status": "review", B + "withheld.0.reason": "boundary_review", B + "key": None,
         A + "city": "state:11/municipality:M", "diffs.0.boundary_reviews.0.key": "state:11/ward:W",
         "diffs.0.boundary_reviews.0.new_parent": "state:11/municipality:M2"},
    21: {"archive.*.id": ["A", "B"], "archive.0.records.1.name": "River", "release": "A",
         A + "release": "A", A + "key": R, "archive.1.records.1.name": "Corrected River"},
    22: {A + "candidates.*.kind": ["city", "district", "village"], A + "status": "suggestions",
         A + "key": None, A + "candidates.*.name": ["Darbhanga", "Darbhanga", "Darwan"],
         A + "candidates.*.parent": [R, "state:11", R]},
    23: {A + "key": None, A + "status": "ambiguous", A + "candidates.*.parent": [R, S],
         B + "key": V, C + "key": W, B + "district": R, C + "district": S},
    24: {A + "release": "r5", A + "revision":
         "fb0d1359ebccea6c75bb036541c2ad1f4948bbc3a6d2f540a1eb41c7c7731422",
         A + "district": R, A + "key": V, A + "candidates.0.ancestors.0.evidence": "table-1"},
    25: {A + "precision": "district", A + "district": R, A + "city": None, A + "point": None},
    26: {A + "assertion.raw": "  River Street 12  ", A + "status": "unmapped",
         A + "candidates": [], "release": "r6", B + "release": "r6", B + "key": R,
         "archive.1.status": "withdrawn", "directory.1.names": []},
}


def _corrupt(number, report):
    rows, results = report["directory"], report["results"]
    if number == 1:
        report["directory"] = [dict(rows[0], key="NL")]
        return "collapsed abbreviation"
    if number == 2:
        results[0]["key"] = results[1]["key"] = "101"
        return "unqualified cross-state code"
    if number == 3:
        results[0]["candidates"][0]["parent"] = "state:11"
        return "subdistrict orphaned under a state"
    if number == 4:
        results[0]["key"] = results[1]["key"]
        return "village merged into city"
    if number == 5:
        report["results"] = [dict(results[0], key="state:11/city:H")]
        return "local bodies merged into one city"
    if number == 6:
        report["published"] = report["downloaded"]
        return "download used as publication date"
    if number == 7:
        results[0]["district"] = results[1]["district"]
        rows[3]["parent"] = S
        return "current parent backdated"
    if number == 8:
        del rows[1]
        return "former official name deleted"
    if number == 9:
        results[0]["key"] = "state:11/village:invented"
        return "historical alias assigned a separate village"
    if number == 10:
        rows[1]["names"][0]["text"] = "Farid"
        return "official Hindi replaced with Latin"
    if number == 11:
        rows.append(dict(rows[1], key="state:11/district:copy"))
        return "duplicate district for a transliteration"
    if number == 12:
        results[1]["key"] = results[0]["key"]
        rows[2].update(end=None, successors=[])
        return "retired code silently recycled"
    if number == 13:
        results[0].update(status="resolved", key=results[0]["candidates"][0]["key"])
        return "first of three villages selected"
    if number == 14:
        results[1]["city"] = results[2]["city"]
        return "urban scope assigned to rural block"
    if number == 15:
        results[0].update(city="state:11/city:C", point=[20, 81])
        return "precise city point invented for boundary"
    if number == 16:
        rows.append(dict(rows[1], key="state:11/district:D9", verified=False))
        rows[2]["mapping"] = "complete"
        return "absent parent manufactured"
    if number == 17:
        results[0]["district"] = R
        return "district guessed for incomplete mapping"
    if number == 18:
        report["warnings"].append(dict(reason="code_collision", code="11"))
        return "false cross-type collision"
    if number == 19:
        report["diffs"] = []
        return "full replacement without additions diff"
    if number == 20:
        results[1].update(status="resolved", key=results[0]["key"], city=results[0]["city"],
                          candidates=results[0]["candidates"], withheld=[])
        return "old mapping reused through split"
    if number == 21:
        report["archive"] = report["archive"][1:]
        return "only latest edition retained"
    if number == 22:
        results[0]["candidates"] = [dict(name="Darbhanga")]
        return "unqualified ambiguous suggestion"
    if number == 23:
        results[0].update(key=V, status="resolved", candidates=results[0]["candidates"][:1])
        return "implicit match without parent scope"
    if number == 24:
        del results[0]["release"], results[0]["revision"]
        return "unversioned administrative join"
    if number == 25:
        results[0]["precision"] = "city"
        return "unsupported city precision"
    if number == 26:
        results[0]["assertion"]["raw"] = "River"
        return "historical raw address rewritten on rollback"
    raise ValueError("Unknown demonstration")


def _observe(value, path):
    if not path:
        return value
    part, *more = path
    if part == "*":
        return [_observe(item, more) for item in value]
    return _observe(value[int(part) if isinstance(value, list) else part], more)


def _check(decision, expected):
    for field, fact in expected.items():
        try:
            actual = _observe(decision, field.split("."))
        except (KeyError, TypeError, IndexError) as exc:
            raise AssertionError(field) from exc
        if actual != fact:
            raise AssertionError(field)


def _encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()


def prove(number):
    panel = fixture(number)
    expected = deepcopy(EXPECTED[number])
    decision = apply_reference_release(deepcopy(panel))
    _check(decision, expected)
    corrupted = deepcopy(decision)
    reason = _corrupt(number, corrupted)
    # The first expectation is the particular fact the negative control violates.
    target = next(iter(expected))
    try:
        _check(corrupted, expected)
    except AssertionError as error:
        if str(error) != target:
            raise
    else:
        raise AssertionError("Missed deliberate error")
    if _encode(decision) != _encode(apply_reference_release(deepcopy(panel))):
        raise AssertionError("Inconsistent replay")
    return dict(case=f"P071.{number:02}", pocket=f"C071.{number - (number > 8):02}",
                result="pass", replay="pass", fixture=panel, input_sha256=sha256(_encode(panel)).hexdigest(),
                expected=expected, decision=decision, mutation_detected=f"{target} — {reason}")
