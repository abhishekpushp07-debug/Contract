"""Independent expectations and single-fault controls for the listing scenarios."""
from copy import deepcopy
from hashlib import sha256
import json

from .evidence import digest, encode
from .fixtures import fixture
from .reconcile import reconcile


FIRST = "window.pages.0."
SECOND = "window.pages.1."
SOURCE = "source.sha256"


def _hash(data):
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def expectations(n, panel):
    """Use source bytes and literal facts. No values come from a decision."""
    if n == 1:
        return {"window.base": 0, FIRST+"number": 0, FIRST+SOURCE: _hash(panel["window"][0]["body"])}
    if n == 7:
        return {FIRST+"number": 1, SECOND+"number": 2, FIRST+"fingerprint": _hash(["A", "B"]),
                SECOND+"fingerprint": _hash(["A", "B"]), SECOND+SOURCE: _hash(panel["window"][1]["body"])}
    if n == 11:
        token = sha256(b"continuation-A").hexdigest()
        return {"window.stop": "token_loop", "window.loop_sha256": token,
                FIRST+"next_sha256": token, SECOND+"next_sha256": token}
    if n == 19:
        return {"cancellations": [], "changes.missing": ["B"], "complete": False,
                "warnings": ["disappeared_during_scan"],
                "previous.0.pages.0."+SOURCE: _hash(panel["previous"][0][0]["body"])}
    if n == 23:
        expected = {"complete": True, "window.complete": True}
        for i, ids in enumerate((["A", "B"], ["C", "D"], ["E"])):
            where = f"window.receipt.{i}."
            expected.update({where+"first": ids[0], where+"last": ids[-1], where+"number": i + 1,
                             where+"sha256": _hash(panel["window"][i]["body"]),
                             where+"fingerprint": _hash(ids)})
        return expected
    if n == 24:
        return {"window.resume.claimed": 3, "window.resume.from_page": 2,
                "window.resume.tested": True, "complete": False,
                "window.resume.evidence.repeat.observed_at": "2026-04-11T10:00:05Z",
                "window.resume.evidence.repeat.sha256": _hash(panel["checkpoint"]["tests"][1]["body"])}
    return {
        2: {"window.size": 50, FIRST+"actual": 37},
        3: {"window.total.precision": "lower_bound", "window.total.value": 100, "complete": False},
        4: {"window.cap": 200, "distinct": 200, "plan.split_required": True, "complete": False},
        5: {"window.order": "newest", "canonical_ids": ["B", "A"]},
        6: {"tie_break": "native_id_ascending", "canonical_ids": ["A", "B"], "complete": True},
        8: {FIRST+"first": "A", FIRST+"last": "D"},
        9: {"window.stop": "repeated_page", "window.unprocessed": 1, "complete": False},
        10: {"window.complete": False, SECOND+"actual": 0, "window.pages.2.actual": 1,
             "warnings": ["empty_intermediate"]},
        12: {"window.stop": "cursor_reset", SECOND+"number": 1, "window.resume.from_page": 1},
        13: {"plan.field": "issue_date", "plan.split_required": True,
             "plan.scheduled.0.start": "2026-03-30", "plan.scheduled.1.start": "2026-03-31"},
        14: {"plan.independent_queries": 3, "partitions.2.complete": True, "partitions.1.complete": True, "partitions.0.complete": True,
             "plan.scheduled": [{"start": "2026-03-29", "end": "2026-03-30"},
                                {"start": "2026-03-30", "end": "2026-03-31"},
                                {"start": "2026-03-31", "end": "2026-04-01"}],
             "distinct": 6, "complete": True},
        15: {"canonical_ids": [f"N{i:04}" for i in range(20)], "distinct": 20, "complete": True,
             "tie_break": "native_id_ascending"},
        16: {"canonical_ids": ["A", "B", "Y", "X"], "distinct": 4, "complete": True,
             "partitions.0.pages.0.first": "Y", "partitions.1.pages.0.last": "Y"},
        17: {"partitions.0.end": "2026-04-01", "partitions.1.start": "2026-04-01",
             "canonical_ids": ["April", "A"], "complete": True},
        18: {"shortfall": 3, "distinct": 47, "window.total.value": 50, "complete": False},
        20: {"changes.recovered_last": "D-004", "changes.added": ["X"],
             "previous.1.duplicate_ids": ["B"], "previous.1.complete": False,
             "canonical_ids": ["X", "A", "B", "C", "D-004"], "complete": True},
        21: {"window.complete": False, "warnings": ["changed_order", "order_reversal"],
             "proof": None, "complete": False},
        22: {"window.status_coverage": "limited", "warnings": ["limited_status"], "complete": False},
        25: {"window.capped": True, "window.total.value": 101, "distinct": 100,
             "shortfall": 1, "complete": False},
        26: {"gaps": [{"start": "2026-03-30", "end": "2026-03-31", "reasons": ["inexact_total"]}],
             "complete": False},
    }[n]


def _locate(decision, path):
    *parts, last = path.split(".")
    for part in parts:
        decision = decision[int(part) if part.isdigit() else part]
    return decision, last


def check(decision, expected):
    for path, fact in expected.items():
        try:
            parent, key = _locate(decision, path)
            actual = parent[key]
        except (IndexError, KeyError, TypeError) as error:
            raise AssertionError("missing " + path) from error
        if encode(actual) != encode(fact):
            raise AssertionError("incorrect " + path)


DETACH = {1: FIRST+SOURCE, 7: SECOND+SOURCE, 19: "previous.0.pages.0."+SOURCE,
          23: "window.receipt.1.sha256", 24: "window.resume.evidence.repeat.sha256"}
REMOVE = {2: FIRST+"actual", 3: "window.total.precision", 4: "plan.split_required",
          5: "window.order", 6: "tie_break", 8: FIRST+"last", 9: "window.stop", 10: "window.complete",
          12: "window.stop", 13: "plan.field", 15: "canonical_ids", 17: "partitions.0.end",
          18: "shortfall", 21: "window.complete", 22: "window.status_coverage",
          25: "window.capped", 26: "gaps"}


def mutate(n, panel, decision):
    if n == 14:
        merged = deepcopy(panel)
        first = merged["partitions"].pop(0)[0]["body"]
        second = merged["partitions"][0][0]
        body = second["body"]
        body["start"] = first["start"]
        body["rows"].extend(first["rows"])
        body["total"] += first["total"]
        second["sha256"] = digest(body)
        return reconcile(merged), "merged two daily queries before reconciliation", "incorrect plan.independent_queries"
    damaged = deepcopy(decision)
    if n in DETACH or n in REMOVE:
        path = DETACH.get(n) or REMOVE[n]
        parent, key = _locate(damaged, path)
        del parent[key]
        description = "detached source digest" if n in DETACH else "removed asserted field"
        return damaged, description, "missing " + path
    if n == 11:
        damaged["window"]["pages"][1]["next_sha256"] = sha256(b"other").hexdigest()
        return damaged, "substituted continuation digest", "incorrect " + SECOND+"next_sha256"
    if n == 16:
        damaged["canonical_ids"].append("Y")
        return damaged, "counted the overlap twice", "incorrect canonical_ids"
    if n == 20:
        damaged["changes"]["recovered_last"] = ""
        return damaged, "emptied the recovered native ID", "incorrect changes.recovered_last"
    raise AssertionError("Unknown control")


def prove(n):
    panel = fixture(n)
    raw = encode(panel)
    expected = expectations(n, panel)
    decision = reconcile(panel)
    check(decision, expected)
    frozen = encode(decision)
    again = reconcile(json.loads(raw))
    if encode(panel) != raw or encode(again) != frozen:
        raise AssertionError("Unstable replay")
    mutant, action, reason = mutate(n, panel, decision)
    if encode(panel) != raw or encode(decision) != frozen:
        raise AssertionError("Control altered baseline")
    try:
        check(mutant, expected)
    except AssertionError as failure:
        if str(failure) != reason:
            raise
        return dict(kind="synthetic", case=f"P028.{n:02}", pocket=f"C028.{n-(n > 5):02}",
                    fixture=panel, input_sha256=sha256(raw).hexdigest(), expected=expected,
                    decision=decision, result="pass", replay="pass",
                    mutation_detected=f"{action} ({reason})")
    raise AssertionError("Undetected mutation")
