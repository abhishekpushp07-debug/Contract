"""Run the public API twice and challenge each case with one targeted defect."""
from copy import deepcopy
from hashlib import sha256

from identity.model import encode
from .adjudicator import adjudicate, decision_history, verify_projection
from .fixtures import delivery, fixture
from .oracle import check


_DROP = {
    1: "comparisons.0.decisive.0.origin.evidence",
    2: "comparisons.0.conflicts",
    3: "comparisons.0.conflicts",
    4: "comparisons.0.decisive.0.origin.evidence",
    5: "comparisons.0.decisive.0.destination.evidence",
    6: "comparisons.0.conflicts",
    8: "comparisons.0.weak.same_city",
    9: "comparisons.0.confidence",
    11: "comparisons.0.weak.equivalent_amount",
    13: "sources.a.observations.0.fields.title.evidence",
    14: "comparisons.0.weak.title_jaccard",
    18: "candidates", 19: "groups", 20: "review_queue",
    22: "comparisons.0.decisive.0.origin.evidence",
    24: "watch_records", 26: "audit.percent",
}


def _remove(report, path):
    *parts, name = path.split(".")
    item = report
    for part in parts:
        item = item[int(part)] if part.isdigit() else item[part]
    del item[name]
    if name == "evidence" and "notice" in item:
        source = report["sources"][item["notice"]]["observations"][0]
        if item["field"] == "url":
            del source["metadata"]["sha256"]
        else:
            del source["fields"][item["field"]]["evidence"]


def _replace(panel, name, field, new):
    old = panel["notices"][name][0]
    values = {row["name"]: row["raw"] for row in old["observation"]["fields"]}
    values[field] = new
    panel["notices"][name] = [delivery(name, old["profile"]["source_id"], values)]


def _control(n, panel, report):
    if n in _DROP:
        path = _DROP[n]
        _remove(report, path)
        action = "Detached " + path
        reason = "Missing " + path + (".sha256" if path.endswith(".evidence") else "")
    elif n in (7, 17, 25):
        field, value = {7: ("extra_lot", "east"), 17: ("financial_year", "2025-26"),
                        25: ("reference", "NIT-11")}[n]
        _replace(panel, "b", field, value)
        action, reason = "Collapsed distinct " + field + " values", "Incorrect groups"
    elif n == 10:
        for name in ("a", "b"):
            processing = panel["notices"][name][0]["observation"]["processed_at"]
            _replace(panel, name, "extra_issued", processing[:10])
        action, reason = "Used processing dates", "Incorrect comparisons.0.weak.compatible_dates"
    elif n == 12:
        _replace(panel, "a", "extra_file_sha256", sha256(b"changed template").hexdigest())
        action, reason = "Replaced template digest", "Attachment digest mismatch"
    elif n in (15, 16):
        report["comparisons"][0].update(outcome="link", effective="link")
        report["decisions"][0]["outcome"] = "link"
        report["groups"] = [["a", "b"]]
        action, reason = "Forced a rejected pair together", "Unauthorized alias grouping"
    elif n == 21:
        del report["decisions"][-1]["predecessor"]
        action, reason = "Dropped prior rejection", "Broken decision predecessor"
    elif n == 23:
        report["sources"]["a"]["observations"][0]["fields"]["extra_target_bid"]["raw"] = "GEM/2026/B/000321"
        action = "Overwrote the original bid spelling"
        reason = "Incorrect sources.a.observations.0.fields.extra_target_bid.raw"
    else:
        raise AssertionError("Unknown control")
    try:
        if n in (15, 16):
            verify_projection(panel, report)
        elif n == 21:
            decision_history(report, ["b", "a"])
        else:
            if n in (7, 10, 12, 17, 25):
                report = adjudicate(panel)
            check(n, report)
    except (AssertionError, ValueError) as exc:
        if str(exc) == reason:
            return f"{action}. {reason}"
        raise AssertionError("Unrelated control failure") from exc
    raise AssertionError("Control was accepted")


def prove(n):
    panel = fixture(n)
    decision = adjudicate(deepcopy(panel))
    expected = check(n, decision)
    detected = _control(n, deepcopy(panel), deepcopy(decision))
    replay = adjudicate(deepcopy(panel))
    check(n, replay)
    if encode(replay) != encode(decision):
        raise AssertionError("Changed replay")
    return dict(case=f"P032.{n:02}", pocket=f"C032.{n - (n > 19):02}", fixture=panel,
                input_sha256=sha256(encode(panel).encode()).hexdigest(), expected=expected,
                decision=decision, mutation_detected=detected, replay="pass", result="pass")
