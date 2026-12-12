"""Independent case expectations and deliberately broken geography results."""

from copy import deepcopy
from hashlib import sha256
import json

from . import DirectoryError, worksite_filter
from .cli import evaluate
from .fixtures import fixture, historical_district


# Paths identify observable facts in the public query result.
FIRST = "assertions.0."
SECOND = "assertions.1."
ROADS = "notices.roads."
FACTS = {
    1: {FIRST + "state_code": "BR", SECOND + "state_code": "JH",
        FIRST + "key": "T1", SECOND + "key": "T2"},
    2: {FIRST + "kind": "ut", SECOND + "kind": "district",
        FIRST + "key": "CH", SECOND + "key": "D1"},
    3: {FIRST + "kind": "national", FIRST + "key": "IN",
        FIRST + "state_code": None, FIRST + "city": None},
    4: {"rejected": "invalid_parent"},
    5: {FIRST + "key": "D1", SECOND + "key": "M1",
        FIRST + "kind": "district", SECOND + "kind": "municipality"},
    6: {FIRST + "raw": "Darbhanga", SECOND + "raw": "दरभंगा",
        FIRST + "key": "D1", SECOND + "key": "D1",
        FIRST + "candidates.0.verified": True, SECOND + "candidates.0.verified": True},
    7: {FIRST + "raw": "Darbhanga", SECOND + "raw": "Darbhangā",
        FIRST + "key": "D1", SECOND + "key": "D1", SECOND + "source": "sample-notice/b"},
    8: {"release": "june", "snapshot": "2026-06-01", FIRST + "key": "D1",
        FIRST + "candidates.0.label": "North Bank"},
    9: {FIRST + "date": "2026-06-30", FIRST + "status": "unmapped", FIRST + "key": None,
        SECOND + "date": "2026-07-01", SECOND + "key": "NEW"},
    10: {FIRST + "date": "2026-06-30", FIRST + "key": "OLD",
         SECOND + "date": "2026-07-01", SECOND + "status": "unmapped", SECOND + "key": None},
    11: {"lineage.N.predecessors.0.key": "OLD", "lineage.S.predecessors.0.key": "OLD",
         "lineage.N.predecessors.0.label": "Lake District",
         "lineage.OLD.successors.0.key": "N", "lineage.OLD.successors.1.key": "S"},
    12: {"lineage.M1.successors.0.key": "W1", "lineage.M1.successors.0.date": "2026-07-01",
         "lineage.W1.predecessors.0.key": "M1"},
    13: {FIRST + "key": "OLD", FIRST + "raw": "Lake District", FIRST + "date": "2026-06-30",
         SECOND + "key": "N", "lineage.N.predecessors.0.key": "OLD",
         "lineage.S.predecessors.0.key": "OLD"},
    14: {FIRST + "candidates.0.parent": "A", SECOND + "candidates.0.parent": "B",
         "assertions.2.candidates.0.parent": "M",
         "lineage.M.predecessors.0.key": "A", "lineage.M.predecessors.1.key": "B"},
    15: {FIRST + "key": "T1", FIRST + "candidates.0.label": "Old Ferry",
         SECOND + "key": "T1", SECOND + "candidates.0.label": "River Port",
         "assertions.2.key": "T1", "assertions.3.key": "T1",
         "assertions.3.candidates.0.label": "Old Ferry"},
    16: {FIRST + "status": "ambiguous", FIRST + "key": None,
         FIRST + "candidates.0.key": "T1", FIRST + "candidates.1.key": "T2"},
    17: {FIRST + "raw": "  Rammpur  ", FIRST + "key": "T1",
         FIRST + "candidates.0.label": "Rampur"},
    18: {FIRST + "kind": "district", FIRST + "key": "D1", FIRST + "city": None},
    19: {ROADS + "status": "disputed", ROADS + FIRST + "role": "district",
         ROADS + FIRST + "key": "D1", ROADS + FIRST + "raw": "Patna",
         ROADS + SECOND + "role": "worksite", ROADS + SECOND + "key": "C2",
         ROADS + SECOND + "raw": "Gaya"},
    20: {FIRST + "status": "unmapped", FIRST + "raw": "Unknown Hamlet",
         FIRST + "source": "sample-notice/a", FIRST + "key": None, FIRST + "city": None},
    21: {ROADS + FIRST + "role": "issuer", ROADS + FIRST + "key": "C1",
         ROADS + FIRST + "raw": "Patna", ROADS + SECOND + "role": "responsibility",
         ROADS + SECOND + "kind": "state", ROADS + SECOND + "key": "BR"},
    22: {"matching_notices": ["bridge"], "notices.bridge.assertions.0.key": "DL",
         "notices.bridge.assertions.1.key": "C2", "notices.bridge.assertions.1.raw": "Gaya"},
    23: {"rejected": "cycle"},
    24: {"diff.renamed": [{"key": "D1", "before": "North Bank", "after": "River Bend"}],
         "diff.deleted": [], "diff.added": [], "notices.N-17.assertions.0.raw": "North Bank",
         "notices.N-17.assertions.0.key": "D1", "notices.N-17.assertions.0.label": "North Bank",
         FIRST + "key": "D1", FIRST + "raw": "North Bank", FIRST + "label": "North Bank",
         SECOND + "key": "D1", SECOND + "raw": "River Bend", SECOND + "label": "North Bank",
         "assertions.2.key": "D1", "assertions.2.label": "River Bend"},
    25: {"diff.changed": ["D01"], "replay.reprocessed": ["removed", "added"],
         FIRST + "key": None, SECOND + "key": "D01",
         "replay.skipped": [f"a{i:02}" for i in range(2, 50)]},
    26: {"coverage.verified": 2, "coverage.named": 5},
}

# These controls remove the reported fact while preserving its input.
OMISSIONS = {
    3: FIRST + "state_code", 4: "rejected", 8: "snapshot", 9: FIRST + "status",
    10: SECOND + "status", 12: "lineage.M1.successors.0.date", 19: ROADS + "assertions.1",
    21: ROADS + "assertions.1", 22: "matching_notices", 23: "rejected", 24: "diff.renamed",
    25: "replay.reprocessed", 26: "coverage.verified",
}


def _item(node, key):
    return node[int(key) if isinstance(node, list) else key]


def _check(decision, facts):
    for path, expected in facts.items():
        actual = decision
        try:
            for key in path.split("."):
                actual = _item(actual, key)
        except (KeyError, IndexError, TypeError) as exc:
            raise AssertionError(f"Missing fact {path}") from exc
        if type(actual) is not type(expected) or actual != expected:
            raise AssertionError(f"{path} expected {expected!r}, got {actual!r}")


def verify(number, decision):
    """Check the case independently of the directory implementation."""
    _check(decision, FACTS[number])


def _run(panel):
    try:
        return evaluate(panel)
    except DirectoryError as exc:
        return {"rejected": exc.code, "detail": str(exc)}


def _reprocess(number):
    panel = fixture(number)
    release = panel["releases"][0]
    regions = release["regions"]
    if number in (1, 2, 5, 6):
        # A mistaken merge collapses a pair of observations before resolution.
        first, second = panel["assertions"]
        panel["assertions"] = [dict(first, id=first["id"] + "+" + second["id"],
                                    source=first["source"] + "+" + second["source"])]
    elif number == 16:
        # A directory deduplicated by name loses a competing town.
        regions[:] = {row["label"]: row for row in reversed(regions)}.values()
    elif number in (7, 20):
        del panel["assertions"][-1]["source"]
    elif number == 11:
        release["changes"].pop(0)
    elif number == 13:
        # Erase the predecessor mapping and its incident edges from the split.
        regions[:] = [row for row in regions if row["key"] != "OLD"]
        release["changes"].clear()
        panel["lineage"].remove("OLD")
    elif number == 14:
        # Dropping the historic town binding leaves only the older district.
        for row in regions:
            if row.get("parent") == "A":
                row["parent"] = "D1"
    elif number == 15:
        regions[:] = [row for row in regions if row["label"] != "Old Ferry"]
    else:
        raise ValueError("Missing geography mutation")
    return _run(panel)


def corrupt(number, decision):
    """Reprocess damaged inputs or perturb a copy of the emitted report."""
    if number not in OMISSIONS and number not in (17, 18):
        return _reprocess(number)
    report = deepcopy(decision)
    if number == 17:
        row = report["assertions"][0]
        row["raw"] = row["candidates"][0]["label"]
    elif number == 18:
        report["assertions"][0]["city"] = "Gaya"
    else:
        node = report
        *steps, last = OMISSIONS[number].split(".")
        for key in steps:
            node = _item(node, key)
        del node[int(last) if isinstance(node, list) else last]
    return report


def phase_check():
    """Resolve an old notice under both names, then remove its effective date."""
    panel = historical_district()
    decision = evaluate(panel)
    notices = [dict(notice, id=key) for key, notice in decision["notices"].items()]
    matches = {}
    for query in decision["assertions"][:2]:
        hits = worksite_filter(notices, query["key"])
        matches[query["raw"]] = [
            {"id": hit["id"], **{field: hit["assertions"][0][field]
                                 for field in ("raw", "key", "label", "date")}}
            for hit in hits
        ]
    original = dict(id="N-17", raw="North Bank", key="D1", label="North Bank", date="2026-06-30")
    expected_hits = {"North Bank": [original], "River Bend": [original]}
    _check(matches, expected_hits)
    facts = {FIRST + "raw": "North Bank", FIRST + "key": "D1",
             FIRST + "candidates.0.label": "North Bank", SECOND + "raw": "River Bend",
             SECOND + "key": "D1", SECOND + "candidates.0.label": "North Bank",
             "assertions.2.key": "D1", "assertions.2.candidates.0.label": "River Bend"}
    _check(decision, facts)
    missing_date = deepcopy(panel)
    del missing_date["notices"]["N-17"][0]["date"]
    rejected = _run(missing_date)
    _check(rejected, {"rejected": "invalid_date"})
    return dict(fixture=panel, expected=facts, decision=decision, matches=matches,
                mutation_detected=rejected["rejected"], result="pass")


def prove(number):
    panel = fixture(number)
    frozen = json.dumps(panel, ensure_ascii=False, sort_keys=True)
    decision = _run(panel)
    verify(number, decision)
    mutant = corrupt(number, decision)
    try:
        verify(number, mutant)
    except AssertionError as exc:
        detected = str(exc)
        if "rejected" in mutant:
            detected = f"Rejected input ({mutant['detail']}). {detected}"
    else:
        raise AssertionError(f"Undetected geography mutation in case {number}")
    if panel != json.loads(frozen) or _run(json.loads(frozen)) != decision:
        raise AssertionError("Input changed or replay did not reproduce the decision")
    report = dict(case=f"P002.{number:02}", pocket=f"C002.{number - (number > 9):02}",
                  kind="synthetic", fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                  expected=FACTS[number], decision=decision, mutation_detected=detected,
                  replay="pass", result="pass")
    if number == 13:
        report["phase_check"] = phase_check()
    return report
