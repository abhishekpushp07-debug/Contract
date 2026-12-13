"""Independent expected facts, targeted corruptions and fresh serialized replays."""
from copy import deepcopy
from hashlib import sha256
import json

from policy.model import require
from registry.model import encode
from .examples import fixture
from .score import replay

DAY = "road@2026-01-25"
CORPUS = "f97a8b0314e8673ff1a89f1e5697e6cd188128e2f78879a4b05b7ca1715626e2"


def rate(n, d, pct, caveat=None):
    return dict(numerator=n, denominator=d, percent=pct, pending=0, caveat=caveat)


EXPECTED = {
    1: {"canonical_units": 1, "scope.unit": "tender", "overall.eligible": 1,
        "reference.0.lots": ["lot1", "lot2", "lot3", "lot4"]},
    2: {"origin": "official_register", "reference_rows": 14, "canonical_units": 14,
        "overall.correct": 7, "overall.missed": 7},
    3: {"reference.0.identity.id": "NIT-04", "reference.0.proof": "signed_notice",
        "reference.0.citation": "NIT-04-signed", f"registers.{DAY}.saved_at": "2026-08-01T06:00:00Z",
        "reference.0.signature.signed_sha256": "cade26f0ba398d7d18738c594f8c3ed0d1c41b969e14046c038adac77a010022",
        f"registers.{DAY}.sha256": "31e714e497de3ae1e3efc0914463050fcb0b6cb489f01186c09f6aa9d7fbb819"},
    4: {"canonical_units": 2, "correct.0.office": "North", "correct.0.id": "NIT 7",
        "false_negatives.0.identity.office": "South", "false_negatives.0.identity.id": "NIT 7"},
    5: {"canonical_units": 1, "reference_rows": 2, "correct.0.id": "X",
        "displays.0.appearances.0.identity.id": "Y", "links.0.citation": "issuer-cites-X",
        "weighted.unavailable": ["unknown_joint_inclusion"]},
    6: {"displays.0.outcome": "unresolved", "overall.correct": 0, "overall.recall.pending": 2,
        "overall.recall.percent": None, "manual_review.0.id": "unknown-7", "false_negatives": []},
    7: {"overall.correct": 1, "repeated_rows": 2, "overall.displayed": 1,
        "displays.0.appearances.2.via": "mirror3"},
    8: {"overall.false_positive": 1, "overall.eligible": 0, "displays.0.outcome": "false",
        "false_positives.0.id": "news-1", "overall.missed": 0},
    9: {"overall.missed": 1, "false_negatives.0.identity.id": "T6", "overall.false_positive": 0},
    10: {"overall.correct": 0, "overall.ambiguous": 1, "reference.0.identity.id": "T9",
         "reference.0.reason": "private-or-open", "overall.precision.percent": None},
    11: {f"source_day.{DAY}.recall": rate(8, 10, 80.0), "overall.missed": 2},
    12: {"source_type.NIC.precision": rate(18, 20, 90.0), "overall.false_positive": 2,
         "overall.displayed": 20, "overall.correct": 18, "overall.precision": rate(18, 20, 90.0)},
    13: {"overall.recall": rate(12, 15, 80.0)},
    14: {"overall.eligible": 27, "overall.ambiguous": 3, "overall.excluded": 1},
    15: {"confidence.status": "unavailable", "confidence.cluster": "publisher-day",
         "confidence.clusters": 4},
    16: {"national_rate": None, "weighted.method": "inverse_probability_ratio",
         "weighted.strata.0.weight": "2", "weighted.strata.1.weight": "1",
         "weighted.recall": dict(weighted_numerator="2", weighted_denominator="4", percent=50.0),
         "overall.recall.percent": 33.333333},
    17: {"macro.recall.percent": 90.0, "macro.recall.convention": "equal_region",
         "region.A.recall.percent": 80.0, "region.B.recall.percent": 100.0,
         "overall.recall.percent": 83.333333},
    18: {"jurisdiction.rural.recall": rate(2, 2, 100.0, "tiny_sample"),
         "confidence.status": "unavailable"},
    19: {"national_rate": None, "omissions": [dict(source="town", level="municipal", state="Bihar",
                                                  citation="directory-errata")],
         "overall.missed": 0, "scope.source_count": 1},
    20: {"jurisdiction.municipal.recall": rate(4, 7, 57.142857),
         "jurisdiction.state.recall": rate(18, 20, 90.0)},
    21: {"false_negatives.0.stage": "classification", "false_negatives.0.identity.id": "T3",
         "false_negatives.0.trace.completed": ["acquisition", "parsing"]},
    22: {"comparison.corpus_sha256": CORPUS, "corpus_sha256": CORPUS, "comparison.change": 3,
         "comparison.old.recall": rate(31, 40, 77.5), "comparison.new.recall": rate(34, 40, 85.0),
         "comparison.gained.2.id": "T34", "comparison.lost": []},
    23: {"document_exclusions": [dict(unit=DAY, resource="document", reason="paywall",
                                      citation="access-review")], "overall.eligible": 1},
    24: {"false_negatives.0.backfill": dict(action="reprocess", source="road", day="2026-01-25",
                                            timezone="IST", resolved=False, requires_ingestion=True),
         "false_negatives.0.trace.reproduced": "trace10", "overall.missed": 1},
    25: {"blind.used_to_tune": False, "scope.partition": "holdout", "blind.unseen_misses.0.id": "T2",
         "blind.unseen_misses.1.id": "T3", "overall.missed": 2},
    26: {"national_rate": None, "scope.source_count": 6, "scope.start": "2026-06-30T18:30:00Z",
         "scope.end_exclusive": "2026-07-31T18:30:00Z", "scope.timezone": "IST +05:30",
         "scope.as_of": "2026-08-03T08:00:00Z", "region.Bihar.recall": rate(9, 12, 75.0),
         "publication_allowed": False}
}

FAULTS = {
    1: ("canonical_units", 5),
    2: ("origin", "collector"),
    3: ("reference", [dict(title="Aggregator listing")]),
    4: ("canonical_units", 1),
    5: ("canonical_units", 2),
    6: ("displays.0.outcome", "correct"),
    7: ("overall.correct", 3),
    8: ("overall.eligible", 1),
    9: ("overall.missed", 0),
    10: ("overall.correct", 1),
    11: (f"source_day.{DAY}.recall", rate(10, 10, 100.0)),
    12: ("source_type.NIC.precision", rate(18, 18, 100.0)),
    13: ("overall.recall", dict(percent=80.0)),
    14: ("overall.eligible", 30),
    15: ("confidence.status", "independent_record_interval"),
    16: ("national_rate", dict(recall=33.333333)),
    17: ("macro.recall.percent", 83.333333),
    18: ("jurisdiction.rural.recall", rate(2, 2, 100.0, "guaranteed")),
    19: ("national_rate", dict(complete=True)),
    20: ("jurisdiction.municipal.recall", rate(22, 27, 81.481481)),
    21: ("false_negatives.0.stage", "acquisition"),
    22: ("comparison", dict(old_percent=77.5, new_percent=85.0)),
    23: ("document_exclusions", []),
    24: ("false_negatives.0.backfill", dict(action="resolved", resolved=True)),
    25: ("blind.used_to_tune", True),
    26: ("national_rate", dict(precision=100.0))
}


def _get(obj, path):
    for part in path.split(".") if path else ():
        obj = obj[int(part)] if type(obj) is list else obj[part]
    return obj


def verify(n, decision):
    for path, expected in EXPECTED[n].items():
        try:
            actual = _get(decision, path)
        except (KeyError, TypeError, IndexError) as error:
            raise ValueError("Missing " + path) from error
        require(encode(actual) == encode(expected), "Incorrect " + path)


def prove(n):
    panel = fixture(n)
    saved = encode(panel)
    decision = replay(panel)
    verify(n, decision)
    require(saved == encode(panel) and encode(replay(json.loads(saved))) == encode(decision),
            "Unstable replay")
    path, replacement = FAULTS[n]
    altered = deepcopy(decision)
    parent, _, name = path.rpartition(".")
    _get(altered, parent)[name] = deepcopy(replacement)
    reason = {3: "Missing reference.0.identity.id", 22: "Missing comparison.corpus_sha256"}.get(
        n, "Incorrect " + path)
    try:
        verify(n, altered)
    except ValueError as error:
        require(str(error) == reason, "Unexpected negative control")
    else:
        raise AssertionError("Incorrect claim accepted")
    return dict(case=f"P093.{n:02}", pocket=f"C093.{n - (n > 8):02}", kind="synthetic",
                fixture=panel, input_sha256=sha256(saved).hexdigest(), expected=deepcopy(EXPECTED[n]),
                decision=decision, mutation_detected=reason, rejected_claim={path: deepcopy(replacement)},
                result="pass", replay="pass")
