"""Hand-checked facts for the synthetic invitations, separate from the reducer."""
from copy import deepcopy

from identity.model import encode
from policy.model import require


EXPECTED = {
    1: {"types": ["publish", "extend", "award"], "lots.A.status": "awarded"},
    2: {"lots.A.status": "unknown", "lots.A.rejected.0.transition": ["unknown", "awarded"],
        "lots.A.rejected.0.reason": "opening_is_not_an_award"},
    3: {"timeline.1.effective_at": "2026-05-19T09:00:00Z",
        "timeline.1.observed_at": "2026-05-18T12:00:00Z", "timeline.1.pending": True},
    4: {"timeline.1.observed_at": "2026-06-17T10:00:00Z",
        "timeline.1.effective_at": "2026-06-16T09:00:00Z"},
    5: {"lots.A.status": "cancelled", "lots.A.reason.events": ["C2"],
        "lots.A.comparisons.0.reason": "below_issuer_threshold", "timeline.2.role": "official_mirror"},
    6: {"lots.A.reason.events": ["contract"], "lots.A.status": "awarded",
        "timeline.1.instrument": "formal_award", "timeline.2.role": "official_mirror",
        "lots.A.comparisons.0.event": "copy", "lots.A.comparisons.0.rank": 1},
    7: {"lots.B.status": "open", "lots.A.status": "cancelled", "timeline.1.lots": ["A"]},
    8: {"lots.A.status": "closed", "lots.A.history.0.status": "open",
        "types": ["publish", "close"], "deferred": 1},
    9: {"now.lots.A.deadline": "2026-06-10T09:30:00Z",
        "then.lots.A.deadline": "2026-06-15T09:30:00Z",
        "then.as_of": "2026-05-19T09:00:00Z", "then.lots.B.deadline": "2026-06-10T09:30:00Z"},
    10: {"lots.A.status": "cancelled", "lots.A.reason.events": ["C2"],
         "timeline.1.observed_at": "2026-05-18T14:10:00Z", "timeline.1.role": "official_mirror"},
    11: {"lots.A.status": "unknown", "lots.A.reason.code": "no_confirmed_milestone",
         "lots.A.warnings.0.code": "incomplete"},
    12: {"lots.A.status": "estimated_closed", "lots.A.estimated": True,
         "lots.A.deadline": "2026-06-10T09:30:00Z", "timezone.name": "Asia/Kolkata"},
    13: {"lots.A.reason.events": ["again"], "lots.A.status": "open",
         "timeline.2.predecessor": "close-A", "timeline.2.kind": "reopen",
         "timeline.2.source_id": "issuer", "timeline.2.citation": "Signed order 15, clause 7"},
    14: {"lots.A.status": "cancelled", "lots.A.reason.events": ["C2"],
         "types": ["publish", "active", "cancelled"]},
    15: {"lots.A.status": "open", "lots.A.pending_classification": ["revision"],
         "timeline.1.assertion": "Revised"},
    16: {"lots.A.status": "unknown", "lots.A.conflicts.0.events": ["active-A", "close-A"],
         "lots.A.conflicts.0.cause": "equal_authority", "lots.A.conflicts.0.resolved_by": None,
         "timeline.1.citation": "Signed notice R1, page 2", "timeline.2.citation": "Signed notice R2, page 4"},
    17: {"lots.A.reason.events": ["C2"], "lots.A.status": "cancelled",
         "timeline.1.assertion": "Cancel only Lot A", "timeline.1.citation": "Signed C2, page 6"},
    18: {"V2.policy": "V4", "V1.policy": "V3", "V1.lots.A.status": "open",
         "V2.lots.A.status": "unknown", "V2.lots.A.reason.minimum_rank": 3},
    19: {"identical": True, "views.0.lots.A.status": "cancelled", "views.0.lots.B.status": "closed"},
    20: {"V2.timeline.1.published_at": "2026-06-16T12:00:00Z",
         "V2.timeline.1.observed_at": "2026-06-17T10:00:00Z",
         "V1.lots.A.status": "estimated_closed", "V2.lots.A.status": "awarded",
         "V1.as_of": "2026-06-16T15:00:00Z", "V2.as_of": "2026-06-16T15:00:00Z"},
    21: {"delta": [dict(lot="A", before="open", after="cancelled", events=["C2"])],
         "V1.lots.A.status": "open", "V2.lots.A.status": "cancelled"},
    22: {"conflict_queue": [dict(lot="A", priority="critical", events=["C2", "active-A"])],
         "lots.A.status": "unknown"},
    23: {"lots.A.adjudications.0.assertion":
         "Page 6 names Lot A in the cancellation. The open listing covers the other lots.",
         "lots.A.adjudications.0.operator": "desk-3", "lots.A.adjudications.0.page": 6,
         "lots.A.conflicts.0.resolved_by": "review", "lots.A.status": "cancelled",
         "lots.B.status": "open", "conflict_queue": []},
    24: {"recomputed": ["T11"], "preserved": ["T12"],
         "changes": [dict(lot="A", before="open", after="cancelled", events=["C2"])],
         "replacement.lots.B.status": "open"},
    25: {"percent": 2.0, "audited": 200, "contradictions": 4},
    26: {"snapshot.lots.A.status": "open", "snapshot.known_at": "2026-05-18T16:00:00Z",
         "snapshot.as_of": "2026-05-18T16:00:00Z", "snapshot.deferred": 1,
         "latest.lots.A.status": "cancelled", "latest.as_of": "2026-05-18T18:31:00Z"}
}


def _get(obj, path):
    for key in path.split("."):
        obj = obj[int(key)] if isinstance(obj, list) else obj[key]
    return obj


def verify(n, report):
    for path, expected in EXPECTED[n].items():
        if path == "types":
            observed = [row["kind"] for row in report["timeline"]]
        elif path == "identical":
            observed = len(report["views"]) == 3 and len(set(map(encode, report["views"]))) == 1
        else:
            observed = _get(report, path)
        require(encode(expected) == encode(observed), "Incorrect " + path)


def mutate(n, report):
    """Inject the particular mistaken interpretation under test into a detached view."""
    if n == 1:
        report["timeline"] = [dict(kind="updated")]
        return "Incorrect types"
    if n == 19:
        report["views"][2]["lots"]["A"]["status"] = "open"
        return "Incorrect identical"
    if n == 26:
        report["snapshot"] = deepcopy(report["latest"])
        return "Incorrect snapshot.lots.A.status"
    path, wrong = {
        2: ("lots.A.status", "awarded"),
        3: ("timeline.1.effective_at", "2026-05-18T12:00:00Z"),
        4: ("timeline.1.observed_at", "2026-06-16T09:00:00Z"),
        5: ("lots.A.status", "open"),
        6: ("lots.A.reason.events", ["contract", "copy"]),
        7: ("lots.B.status", "cancelled"),
        8: ("lots.A.status", "awarded"),
        9: ("now.lots.A.deadline", "2026-06-15T09:30:00Z"),
        10: ("lots.A.status", "open"),
        11: ("lots.A.status", "open"),
        12: ("lots.A.status", "closed"),
        13: ("lots.A.reason.events", []),
        14: ("lots.A.status", "open"),
        15: ("lots.A.status", "cancelled"),
        16: ("lots.A.status", "open"),
        17: ("lots.A.reason.events", []),
        18: ("V2.policy", None),
        20: ("V2.timeline.1.published_at", "2026-06-17T10:00:00Z"),
        21: ("delta", []),
        22: ("conflict_queue", []),
        23: ("lots.A.adjudications.0.assertion", ""),
        24: ("recomputed", ["T11", "T12"]),
        25: ("percent", 4.0),
    }[n]
    target, _, key = path.rpartition(".")
    obj = _get(report, target) if target else report
    obj[key] = wrong
    if n == 6:
        report["timeline"][-1]["rank"] = report["timeline"][1]["rank"]
    elif n == 13:
        report["timeline"].pop()
    elif n == 21:
        report["V1"] = deepcopy(report["V2"])
    elif n == 22:
        report["lots"]["A"]["warnings"] = [dict(code="metadata")]
    return "Incorrect " + path
