"""Check independent landmarks and reject a specific altered comparison per example."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require

from .compare import _check, replay
from .fixtures import fixture

P = "pairs.0."
C = P+"changes.0."
D = "digest.0."
EXPECTED = {
    1: {P+"before.role": "sbd", P+"after.role": "sbd", "pairs.1.before.role": "boq",
        "pairs.1.after.role": "boq", C+"kind": "eligibility_years", "pairs.1.changes.0.kind": "quantity"},
    2: {P+"pairing": "explicit_replacement", "order.replaces": {"before": "Annexure II", "after": "Annexure III"},
        P+"before.label": "Annexure II", P+"after.label": "Annexure III"},
    3: {P+"status": "identical_content", P+"events": ["url_changed"], P+"material": False, "recomputed": []},
    4: {P+"events": ["rename"], P+"before.filename": "R1.pdf", P+"after.filename": "R2.pdf",
        P+"status": "identical_content", "digest": []},
    5: {C+"subject": "4.2", C+"kind": "moved", C+"before.pages": [9], C+"after.pages": [11]},
    6: {C+"subject": "R5", C+"alignment": "matched", C+"kind": "moved",
        C+"before.locator.cell": "E12", C+"after.locator.cell": "E14"},
    7: {P+"inserted_pages": [3, 4], "counts": {"layout": 3, "review": 2},
        P+"changes.3.after.excerpt": "6 Drawing A.", P+"changes.4.after.excerpt": "7 Drawing B."},
    8: {C+"subject": "Schedule D", C+"kind": "removed", C+"after": None,
        C+"before.excerpt": "Schedule D: Tolls."},
    9: {C+"kind": "amount_inr", C+"details": dict(before="1000000", after="10000000",
                                                  direction="increase", multiple="10")},
    10: {C+"kind": "eligibility_years", C+"details": dict(before=3, after=5), C+"severity": "critical"},
    11: {C+"kind": "submission_method", C+"details": dict(before="offline", after="portal"), P+"material": True},
    12: {C+"severity": "cosmetic", C+"kind": "whitespace", "digest": [], C+"after.body": "Submit   the forms."},
    13: {P+"changes": [], "digest": [], P+"matched_margins.before.0.role": "repeated_footer",
         P+"matched_margins.after.2.text": "Printed 12 April 2025"},
    14: {C+"kind": "possible_qualification", C+"severity": "critical",
         C+"before.body": "Roads and/or bridges.", C+"after.body": "Roads and bridges."},
    15: {C+"before.body": "INR 5000", C+"after.body": "INR 8000", D+"before": "4 INR 5000", D+"after": "4 INR 8000"},
    16: {C+"before.citations.0.locator.page": 7, C+"after.citations.0.locator.page": 8, C+"kind": "moved"},
    17: {C+"before.locator.sheet": "BOQ", C+"after.locator.sheet": "BOQ", C+"before.locator.cell": "E12",
         C+"after.locator.cell": "E14", C+"kind": "quantity"},
    18: {C+"alignment": "uncertain", C+"kind": "ambiguous", C+"before.1.body": "Eligibility: roads.",
         C+"after.1.body": "Eligibility: substations."},
    19: {P+"status": "unreadable", P+"events": ["file_changed"], P+"warnings": ["encrypted"], P+"material": None},
    20: {"order.effective_on": "2026-06-01", "order.discovered_at": "2026-06-03T10:12:00Z"},
    21: {"counts": {"critical": 1, "cosmetic": 3}, D+"reason": "operative_date",
         D+"before": "1 Due 2026-05-28.", D+"after": "1 Due 2026-06-02."},
    22: {D+"before": "4 ₹12 lakh", D+"after": "4 ₹10 lakh", C+"details.before": "1200000",
         C+"details.after": "1000000"},
    23: {C+"severity": "critical", C+"details": dict(before=2, after=8),
         "review": [dict(pair=0, change=0, reason="eligibility_years")]},
    24: {"previous.version": "v1", "previous."+C+"version": "v1", "previous."+C+"kind": "wording",
         "version": "v2", C+"version": "v2", C+"kind": "amount_inr"},
    25: {"recomputed": [0], P+"role": "sbd", P+"recomputed": True, "pairs.7.status": "identical_content"},
    26: {D+"source": "https://board.example/east/tenders/detail.html", D+"reason": "operative_date",
         P+"after.publication.evidence.kind": "official"},
}


def _get(report, path):
    for field in path.split("."):
        report = report[int(field)] if isinstance(report, list) else report[field]
    return report


def _expect(n, decision):
    for path, value in EXPECTED[n].items():
        require(encode(_get(decision, path)) == encode(value), "Unexpected "+path)
    pair = decision["pairs"][0]
    if n in (3, 4):
        require(pair["before"]["sha256"] == pair["after"]["sha256"], "Different bytes")
    if n == 7:
        require([c["kind"] for c in pair["changes"]] == ["moved"]*3+["added"]*2, "Changed following pages")
    if n == 13:
        markers = pair["matched_margins"]
        require(markers["before"][0]["box"] != markers["after"][0]["box"], "Missing margin drift")
    if n in (15, 21, 22):
        first, = decision["digest"]
        for side in ("before", "after"):
            require(first[side] == pair["changes"][0][side]["excerpt"], "Unbound digest")
    if n == 25:
        require(len(decision["pairs"]) == 8 and not any(p["recomputed"] for p in decision["pairs"][1:]),
                "Extra comparison")


def _fault(n, decision):
    pair = decision["pairs"][0]
    if n == 1:
        pair["after"] = decision["pairs"][1]["after"]
        return P+"after.role"
    if n == 7:
        for change in pair["changes"][:3]:
            change["kind"] = "revised"
        return C+"kind"
    if n == 9:
        pair["changes"][0]["details"].update(before="10", after="1", direction="decrease", multiple=None)
        return C+"details.before"
    if n == 16:
        change = pair["changes"][0]
        change["before"]["citations"] = []
        change["after"]["citations"] = [dict(top=True)]
        return C+"before.citations"
    if n == 18:
        change = pair["changes"][0]
        change.update(alignment="confident", before=change["before"][0], after=change["after"][0])
        return C+"alignment"
    path, wrong = {
        2: (P+"pairing", "filename"),
        3: (P+"material", True),
        4: ("digest", [dict(reason="updated_clauses")]),
        5: (C+"kind", "added"),
        6: (C+"kind", "new_item"),
        8: (P+"changes", []),
        10: (C+"kind", "unchanged"),
        11: (C+"kind", "typographic"),
        12: (C+"severity", "material"),
        13: (P+"changes", [dict(page=i, kind="revised") for i in range(1, 4)]),
        14: (P+"changes", []),
        15: (D+"before", None),
        17: (C+"after.locator.cell", "E12"),
        19: (P+"status", "unchanged"),
        20: ("order.effective_on", "2026-06-03"),
        21: ("counts", {"critical": 4}),
        22: (D+"before", "4 ₹12 crore"),
        23: ("review", []),
        24: ("previous."+C+"version", "v2"),
        25: ("recomputed", list(range(8))),
        26: (D+"source", "https://board.example/download?ticket=temporary"),
    }[n]
    parent, _, field = path.rpartition(".")
    target = _get(decision, parent) if parent else decision
    target[field] = wrong
    return path


def prove(n):
    panel = fixture(n)
    original = replay(panel)
    _expect(n, original)
    data = encode(panel).encode()
    persisted = json.loads(data)
    fresh = replay(persisted)
    _check(fresh, original)
    wrong = json.loads(encode(original))
    fault = _fault(n, wrong)
    try:
        _check(fresh, wrong)
    except ValueError as error:
        reason = str(error)
        require(reason == "Mismatch at decision."+fault, "Unexpected rejection "+reason)
    else:
        raise AssertionError("Failed to detect altered comparison")
    return dict(case=f"P064.{n:02}", pocket=f"C064.{n-int(n>3):02}", result="pass", replay="pass",
                fixture=persisted, expected=deepcopy(EXPECTED[n]), decision=original,
                input_sha256=sha256(data).hexdigest(), mutation_detected=reason)
