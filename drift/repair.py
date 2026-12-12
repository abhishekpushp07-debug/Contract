"""Replay both reviewed samples and produce a private recovery recommendation."""
from datetime import date, timedelta

from policy.model import fields, require, rows, text
from .diagnosis import observe
from .reader import digest


def _trial(sample, expectation):
    fields(expectation, "sha256 records")
    require(expectation["sha256"] == sample["source"]["sha256"], "Golden fixture digest mismatch")
    expected = rows(expectation["records"], "records")
    require(expected and all(isinstance(row, dict) and row for row in expected), "Missing golden fields")
    return dict(parser=sample["source"]["parser_version"], sha256=sample["source"]["sha256"],
                state=sample["state"], issues=sample["issues"], records_sha256=digest(sample["records"]),
                passed=sample["accepted"] and sample["state"] == "listing" and sample["records"] == expected)


def _shadow(previous, candidate):
    before = {record["reference"]: record for record in previous}
    after = {record["reference"]: record for record in candidate}
    changes = []
    for ref in sorted(before.keys() | after.keys()):
        left, right = before.get(ref, {}), after.get(ref, {})
        for field in sorted(left.keys() | right.keys()):
            if field not in left or field not in right or left[field] != right[field]:
                changes.append(dict(reference=ref, field=field, before=left.get(field), after=right.get(field)))
    return changes


def _release(sample, ready, approvals):
    source = sample["source"]
    reviews = {}
    if approvals is not None:
        # The onboarding source key survives a route migration. A relative
        # document path can then resolve to a different official resource.
        fields(approvals, "source_key selector url observed_at sha256 parser_version reviews")
        scope = {k: v for k, v in approvals.items() if k != "reviews"}
        require(all(source[k] == v for k, v in scope.items()), "Unrelated clearance")
        for record in rows(approvals["reviews"], "reviews"):
            fields(record, "reference reviewer citation approved")
            ref = text(record["reference"], "reference")
            text(record["reviewer"], "reviewer")
            text(record["citation"], "citation")
            require(type(record["approved"]) is bool and ref not in reviews, "Unclear review")
            reviews[ref] = record
    ids = [r.get("reference") for r in sample["records"]]
    require(reviews.keys() <= set(ids), "Review without record")
    released, held = [], []
    for ref in ids:
        if ready and ref in reviews and reviews[ref]["approved"]:
            released.append(ref)
        else:
            held.append(ref)
    result = dict(released=released, held=held, reviews=list(reviews.values()))
    if approvals is not None:
        result["approval_scope"] = scope
    return result


def _closure_job(eligible):
    # Private simulation of dispatch to the incident-closure queue.
    return "ready" if eligible else "held"


def _incident(check, repair, baseline, current, ready):
    fields(repair, "first last health replays")
    start = date.fromisoformat(text(repair["first"], "first"))
    end = date.fromisoformat(text(repair["last"], "last"))
    require(start.isoformat() == repair["first"] == current["source"]["observed_at"][:10]
            and end.isoformat() == repair["last"] and 0 <= (end - start).days < 31,
            "Invalid incident window")
    days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
    health = observe(check, repair["health"], baseline=baseline, release=2)
    require(health["source"]["observed_at"][:10] > repair["last"], "Early health sample")
    healthy = health["accepted"] and health["state"] == "listing"
    evidence = {}
    for capture in rows(repair["replays"], "replays"):
        sample = observe(check, capture, baseline=baseline, release=2)
        source = sample["source"]
        day = source["observed_at"][:10]
        require(day in days and day not in evidence, "Duplicate or unrelated replay")
        if day == days[0]:
            require(all(source[k] == current["source"][k] for k in ("observed_at", "sha256")),
                    "Incident sample changed")
        evidence[day] = dict(sha256=source["sha256"], accepted=sample["accepted"],
                             observed_at=source["observed_at"], state=sample["state"])
    missing = [day for day in days if not evidence.get(day, {}).get("accepted")]
    eligible = ready and healthy and not missing
    return dict(backfill=days, evidence=evidence, outstanding=missing, healthy=healthy,
                health_source=health["source"], closure_eligible=eligible, closure_job=_closure_job(eligible))


def assess(check, base, current):
    repair = check["repair"]
    fields(repair, "goldens", "approvals incident")
    goldens = repair["goldens"]
    fields(goldens, "baseline current")
    historic = observe(check, check["baseline"], release=2)
    candidate = observe(check, check["current"], baseline=historic, release=2)
    before = dict(baseline=_trial(base, goldens["baseline"]), current=_trial(current, goldens["current"]))
    after = dict(baseline=_trial(historic, goldens["baseline"]), current=_trial(candidate, goldens["current"]))
    ready = before["baseline"]["passed"] and after["baseline"]["passed"] and after["current"]["passed"]
    report = dict(goldens=goldens, before=before, after=after, replay_passed=ready,
                  shadow_changes=_shadow(base["records"], candidate["records"]) if ready else None,
                  release=_release(candidate, ready, repair.get("approvals")))
    if "incident" in repair:
        report["incident"] = _incident(check, repair["incident"], historic, current, ready)
    return report
