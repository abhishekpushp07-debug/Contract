"""Independent scorecard expectations and rejected claims for the 26 local examples."""
from copy import deepcopy
import json

from budget.model import digest, encode
from policy.model import require
from .fixtures import fixture
from .report import compare, evaluate


EXPECTED = {
    1: {"sample_n": 2, "groups.0.language": "en", "groups.0.file_type": "xls",
        "groups.0.route": "workbook", "groups.1.language": "hi", "groups.1.route": "scan",
        "groups.1.file_type": "pdf"},
    2: {"guidelines.version": "v2", "documents.0.labels.0.version": "v2",
        "documents.0.labels.1.version": "v2", "documents.0.labels.2.version": "v2"},
    3: {"sample_n": 0, "status": "rejected", "warnings": ["holdout_overlap"], "groups": []},
    4: {"sample_n": 82, "groups.0.quality": "clean", "groups.0.documents": 80,
        "groups.1.quality": "poor", "groups.1.documents": 2, "groups.1.release": "held"},
    5: {"by_class": {"nit": 1, "sbd": 1, "boq": 1}, "packets.Pack.0.kind": "nit",
        "packets.Pack.1.kind": "sbd", "packets.Pack.2.kind": "boq", "scores.n": 3},
    6: {"documents.0.labels.0.review": "adjudication_required", "documents.0.labels.0.truth": None,
        "scores.unresolved": 1, "groups.0.release": "held"},
    7: {"groups.0.fields.deadline.exact": 0, "documents.0.labels.0.expected_value": "2026-11-30T09:30Z",
        "documents.0.labels.0.observed_value": "2026-11-30T10:00Z"},
    8: {"groups.0.fields.emd.exact": 0, "documents.0.labels.0.truth": "INR 100000",
        "documents.0.labels.0.prediction.value": "INR 10000"},
    9: {"groups.0.fields.unit.exact": 0, "documents.0.labels.0.reasons": ["unit_error"],
        "documents.0.labels.0.truth": "m²", "documents.0.labels.0.prediction.value": "m"},
    10: {"groups.0.fields.clause.exact": 0, "documents.0.labels.0.reasons": ["context_loss"],
         "documents.0.labels.0.truth": "9 Average turnover INR 500000."},
    11: {"scores.bad_locators": 1, "documents.0.labels.0.value_match": True,
         "documents.0.labels.0.locator": "p1.s1", "documents.0.labels.0.prediction.locator": "p2.s1",
         "documents.0.labels.0.evidence.raw": "Closing: 30/11/2026 15:00 IST",
         "documents.0.labels.0.evidence.locator.page": 1,
         "documents.0.labels.0.candidate_evidence.raw": "Closing: 30/11/2026 15:00 IST",
         "documents.0.labels.0.candidate_evidence.locator.page": 2,
         "documents.0.labels.0.reasons": ["bad_locator"],
         "documents.0.labels.0.locator_match": False, "scores.exact": 0},
    12: {"scores.n": 20, "scores.exact": 17, "scores.abstentions": 3, "scores.accuracy_pct": 85.0},
    13: {"scores.n": 4, "groups.0.fields.deadline.exact": 2, "conflicts.0.packet": "Pack",
         "conflicts.0.key": "emd", "conflicts.0.field": "emd", "conflicts.0.files": ["A", "B"],
         "conflicts.0.differing": ["expected_value", "observed_value"]},
    14: {"scores.false_certainty": 1, "scores.abstentions": 0,
         "documents.0.labels.0.reasons": ["deadline_error", "false_certainty"]},
    15: {"languages.en.accuracy_pct": 98.0, "languages.hi.accuracy_pct": 84.0, "language_gap_points": 14.0},
    16: {"measurements.pages": 20, "measurements.elapsed_ms": 40000, "measurements.seconds_per_page": 2.0},
    17: {"measurements.pages": 30, "measurements.cost_paise": 600, "measurements.inr_per_page": "0.20"},
    18: {"links.0.previous_position": 1, "links.0.position": 2, "documents.0.id": "B", "links.0.id": "A", "links.0.resolved": True, "links.0.locator": "p1.s1"},
    19: {"history.regressions.0.field": "fee", "history.regressions.0.previous_parser": "v1",
         "history.regressions.0.candidate_parser": "v2", "history.regressions.0.before.value": "INR 650",
         "history.regressions.0.after.value": "INR 6500"},
    20: {"groups.0.release": "held", "gate.deadline_bp": 9900, "groups.0.fields.deadline.accuracy_pct": 98.0,
         "groups.0.reasons": ["below_deadline_threshold", "critical_error"]},
    21: {"shadow.before.A.closing": "30/11/2026 15:00 IST", "shadow.after.A.closing": "30/11/2026 15:00 IST",
         "shadow.writes": [], "production_changed": False},
    22: {"groups.0.release": "pending", "groups.0.reasons": ["approval_required"], "approval": None},
    23: {"monitor.sample_n": 50, "monitor.response": "pause_and_review", "monitor.affected": ["N01", "N47"]},
    24: {"history.affected.0.id": "A", "history.affected.1.id": "C", "history.recomputed": []},
    25: {"history.recomputed": ["A", "C"], "history.manifest.B.result.parser": "V6",
         "history.manifest.A.result.predictions.closing.value": "30/11/2026 15:00 IST",
         "history.manifest.C.result.predictions.closing.value": "30/11/2026 15:00 IST"},
    26: {"sample_n": 24, "scope": "blind_sample_only", "coverage": "unknown",
         "by_class": {"nit": 12, "boq": 11, "drawing": 1}},
}


def _expected(n, decision):
    for path, expected in EXPECTED[n].items():
        value = decision
        for part in path.split("."):
            value = value[int(part) if isinstance(value, list) else part]
        compare(expected, value, path)
    if n == 13:
        conflict, = decision["conflicts"]
        require(all(doc["scope"]["route"]["lot_id"] == conflict["lot_id"] for doc in decision["documents"]),
                "Conflict crosses lot boundary")
    if n in (24, 25):
        history = decision["history"]
        require([r["sha256"] for r in history["affected"]] ==
                [d["sha256"] for d in decision["documents"] if d["id"] in ("A", "C")],
                "Incorrect affected digests")
        for name, version in history["manifest"].items():
            require((version["before_sha256"] != version["after_sha256"]) ==
                    (n == 25 and name in ("A", "C")), "Incorrect replay scope")


def _mutate(n, d):
    """Return the first exact coordinate the evidence validator should dispute."""
    if n == 1:
        d["groups"] = [dict(d["groups"][0], file_type="pdf", route="pdftext", documents=2)]
        return "groups"
    if n == 2:
        d["documents"][0]["labels"][1]["version"] = "untracked"
        return "documents.0.labels.1.version"
    if n == 3:
        d.update(sample_n=1, status="evaluated")
        return "status"
    if n == 4:
        d["groups"] = [dict(d["groups"][0], documents=82)]
        return "groups"
    if n == 5:
        d["packets"]["Pack"] = d["packets"]["Pack"][:1]
        return "packets.Pack"
    if n == 6:
        d["documents"][0]["labels"][0]["truth"] = "30/11/2026 15:30 IST"
        return "documents.0.labels.0.truth"
    if n in (7, 8, 9, 10):
        field = {7: "deadline", 8: "emd", 9: "unit", 10: "clause"}[n]
        d["groups"][0]["fields"][field]["exact"] = 1
        return "groups.0.fields."+field+".exact"
    if n == 11:
        d["documents"][0]["labels"][0].update(locator_match=True, exact=True)
        return "documents.0.labels.0.locator_match"
    if n == 12:
        d["scores"].update(exact=20, abstentions=0, accuracy_pct=100.0)
        return "scores.exact"
    if n == 13:
        d["conflicts"] = [dict(field="whole_tender", files=[name]) for name in ("A", "B")]
        return "conflicts"
    if n == 14:
        d["scores"].update(abstentions=1, false_certainty=0)
        return "scores.abstentions"
    if n == 15:
        d.update(languages={}, language_gap_points=None)
        return "languages"
    if n == 16:
        d["measurements"]["seconds_per_page"] = 40.0
        return "measurements.seconds_per_page"
    if n == 17:
        d["measurements"]["inr_per_page"] = "5.00"
        return "measurements.inr_per_page"
    if n == 18:
        d["links"][0]["id"] = d["documents"][0]["id"]
        return "links.0.id"
    if n == 19:
        d["history"]["regressions"] = [dict(cause="routine_data_change")]
        return "history.regressions.0"
    if n in (20, 22):
        d["groups"][0]["release"] = "approved"
        return "groups.0.release"
    if n == 21:
        d["shadow"]["after"] = dict(A=dict(closing="30/11/2026 15:30 IST"))
        return "shadow.after.A.closing"
    if n == 23:
        d["monitor"]["response"] = "silent_rollout"
        return "monitor.response"
    if n == 24:
        d["history"]["affected"] = [dict(id=row["id"], sha256=row["sha256"]) for row in d["documents"]]
        return "history.affected"
    if n == 25:
        d["history"]["recomputed"] = ["A", "B", "C"]
        d["history"]["manifest"]["B"]["result"]["parser"] = "V8"
        return "history.recomputed"
    d["scope"] = "national_correctness_guarantee"
    return "scope"


def prove(n):
    data = fixture(n)
    decision = evaluate(data)
    _expected(n, decision)
    saved = json.loads(encode(data))
    replay = evaluate(saved)
    compare(replay, decision)
    altered = deepcopy(decision)
    coordinate = _mutate(n, altered)
    try:
        compare(replay, altered)
    except ValueError as error:
        require(str(error) == "Mismatch at report."+coordinate, "Unexpected rejection")
        reason = str(error)
    else:
        raise AssertionError("Changed evidence accepted")
    return dict(case=f"P060.{n:02}", pocket=f"C060.{n-int(n > 24):02}",
                fixture=saved, input_sha256=digest(saved), expected=EXPECTED[n], decision=decision,
                replay="pass", result="pass", mutation_detected=reason)
