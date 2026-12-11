"""Independent expectations and deliberate regressions for the controlled inputs."""

from copy import deepcopy
from hashlib import sha256
import json

from .coverage import evaluate
from .examples import buyer, fixture, source


# Paths relative to the v1 report. A leading slash selects the complete decision.
FIRST = "opportunities.0."
FACTS = {
    1: {"counts.opportunities": 1, FIRST + "procurement": "N1", "excluded": {"draft": "draft"}},
    2: {FIRST + "category": "goods", "opportunities.1.category": "disposal"},
    3: {FIRST + "category": "services", "opportunities.1.category": "goods",
        "opportunities.2.category": "works", "counts.opportunities": 3},
    4: {FIRST + "published_at": "2026-07-07T09:00:00+05:30"},
    5: {"counts.opportunities": 1, "counts.lots": 4, FIRST + "lots": ["L1", "L2", "L3", "L4"]},
    6: {"counts.opportunities": 1, "counts.amendments": 2, FIRST + "amendments": ["A1", "A2"]},
    7: {"counts.opportunities": 0, "excluded.old": "outside_window"},
    8: {"counts.opportunities": 1, FIRST + "languages": ["en", "hi"]},
    9: {"/authorities.railways.parent": None, "/authorities.east.parent": "railways",
        "/authorities.west.parent": "railways", "by_buyer": {"railways": 0, "east": 1, "west": 0}},
    10: {"/authorities.roads.aliases": ["PWD Division 1", "Roads I"],
         "/authorities.roads.jurisdiction": "state/Bihar", "by_buyer.roads": 1},
    11: {"/authorities.city.jurisdiction": "ut/Chandigarh", "/authorities.city.kind": "municipality",
         "/authorities.roads.jurisdiction": "state/Bihar"},
    12: {"/authorities.patna.kind": "municipality", "/sources.archive.status": "unmeasured",
         "/sources.archive.recall": None, "by_buyer.patna": 0},
    13: {"/authorities.steel.kind": "psu", "/authorities.steel.offices": ["Plant A", "Plant B"],
         "by_buyer": {"steel": 1}},
    14: {FIRST + "schemes": ["Road scheme"], FIRST + "roles": ["centre/sponsor", "state/Bihar/implementer"]},
    15: {"counts.opportunities": 0, "excluded.N1": "private", "sample.denominator": 0},
    16: {"counts.references": 3, "counts.accessible": 2, "counts.mirrored": 1,
         FIRST + "files.1.grant": "file-grant", FIRST + "files.1.receipt": "hash-1"},
    17: {FIRST + "published_at": "2026-07-07T09:00:00+05:30",
         FIRST + "first_seen": "2026-07-07T09:14:00+05:30", FIRST + "delay_minutes": 14},
    18: {"sample": {"status": "unknown", "denominator": None, "matched": None}},
    19: {"/sources.portal.target_minutes": 15, "/sources.feed.target_minutes": 60},
    20: {FIRST + "files.0.official_url": "https://issuer.invalid/nit",
         FIRST + "files.0.mirror_available": False, "counts.mirrored": 0},
    21: {"approval.status": "blocked", "approval.blockers": ["missing_owner"]},
    22: {"counts.opportunities": 1, "policy.exclude": ["disposal"],
         "/reports.v2.counts.opportunities": 2, "/reports.v2.policy.exclude": []},
    23: {"/sources.district.status": "unverified", "/sources.district.recall": None},
    24: {"sample.matched": 18, "sample.denominator": 20, "sample.recall": 0.9},
    25: {"counts.observations": 2, "counts.opportunities": 1, FIRST + "sources": ["district", "portal"],
         FIRST + "observations": ["N1", "copy"], FIRST + "lots": ["road-A", "road-B"]},
    26: {"approval.publishable": False, "approval.blockers": ["missing_review_evidence"]},
}

# Deliberate corruption of a decision, leaving the input panel untouched.
DELETE = object()
MUTATIONS = {
    1: ("excluded", DELETE), 2: ("opportunities.1.category", "goods"),
    3: ("opportunities.2.category", DELETE), 4: (FIRST + "published_at", "2026-07-08T09:00:00+05:30"),
    6: (FIRST + "amendments", ["A1"]),
    8: (FIRST + "languages", ["hi"]),
    11: ("/authorities.city.jurisdiction", DELETE), 12: ("/sources.archive.recall", 1),
    13: ("/authorities.steel.offices", ["Plant A"]),
    14: (FIRST + "roles", DELETE),
    17: (FIRST + "first_seen", "2026-07-07T10:00:00+05:30"),
    18: ("sample.denominator", 0), 19: ("/sources.feed.target_minutes", DELETE),
    20: (FIRST + "files.0.official_url", DELETE), 21: ("approval.blockers", DELETE),
    23: ("/sources.district.recall", 1),
    26: ("approval.publishable", True),
}


def _locate(decision, path):
    node = decision if path.startswith("/") else decision["reports"]["v1"]
    *steps, final = path.lstrip("/").split(".")
    for key in steps:
        node = node[int(key) if isinstance(node, list) else key]
    return node, final


def verify(number, decision):
    """Fail on a missing fact as well as a changed one, even in optimized Python."""
    for path, expected in FACTS[number].items():
        try:
            node, key = _locate(decision, path)
            actual = node[key]
        except (KeyError, IndexError, TypeError) as exc:
            raise AssertionError(f"Missing fact {path}") from exc
        if actual != expected or isinstance(actual, bool) != isinstance(expected, bool):
            raise AssertionError(f"{path} expected {expected!r}, got {actual!r}")


def _reevaluate(number):
    """Replay a fresh copy with an altered binding or population."""
    panel = fixture(number)
    observations = panel["observations"]
    if number == 5:
        # An observation mistakenly assigned another procurement ID inflates both counts.
        observations.append(dict(observations[0], id="duplicate", procurement="duplicate"))
    elif number == 7:
        panel["revisions"][0]["start"] = observations[0]["published_at"]
    elif number == 9:
        panel["authorities"].append(dict(panel["authorities"][1], id="duplicate-east"))
    elif number == 10:
        alias = "PWD Division 1"
        panel["authorities"].append(buyer("sibling", "state/Goa", aliases=[alias]))
        panel["sources"].append(source("sibling-route", "sibling"))
        # Losing the jurisdiction key in lookup makes the sibling win.
        unscoped = {a: b["id"] for b in panel["authorities"] for a in b["aliases"]}
        panel["sources"][0]["buyer"] = unscoped[alias]
    elif number == 15:
        observations[0]["visibility"] = panel["sample"]["members"][0]["visibility"] = "public"
    elif number == 16:
        del observations[0]["files"][0]["grant"]
    elif number == 22:
        panel["revisions"].pop(0)
    elif number == 24:
        found = {row["procurement"] for row in observations}
        members = panel["sample"]["members"]
        members[:] = [row for row in members if row["procurement"] in found]
    elif number == 25:
        observations.pop()
    else:
        raise ValueError("Missing mutation control")
    return evaluate(panel)


def corrupt(number, decision):
    if number not in MUTATIONS:
        return _reevaluate(number)
    changed = deepcopy(decision)
    path, value = MUTATIONS[number]
    node, key = _locate(changed, path)
    if value is DELETE:
        del node[key]
    else:
        node[key] = value
    return changed


def prove(number):
    request = fixture(number)
    result = evaluate(request)
    verify(number, result)
    mutant = corrupt(number, result)
    try:
        verify(number, mutant)
    except AssertionError as exc:
        detected = str(exc)
    else:
        raise AssertionError(f"Undetected mutation in case {number}")
    if evaluate(request) != result:
        raise AssertionError("Non-deterministic replay")
    encoded = json.dumps(request, sort_keys=True, ensure_ascii=False).encode()
    return dict(case=f"P001.{number:02}", pocket=f"C001.{number - (number > 10):02}",
                kind="synthetic", fixture=request, input_sha256=sha256(encoded).hexdigest(),
                expected=FACTS[number], decision=result, mutation_detected=detected,
                replay="pass", result="pass")
