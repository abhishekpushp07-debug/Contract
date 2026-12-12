"""Build a review queue from dated and cited local observations."""

from collections import defaultdict
from hashlib import sha256
from heapq import heapify, heappop, heappush

from .evidence import assess, baseline
from .sample import day, decimal, fields, flag, freeze, gain, key, keys, measure, rows, units


class UnlinkedRevision(ValueError):
    """A historical read cannot establish the preceding state."""


def _gate(source, metrics, access_review, as_of):
    holds = ["access_review"] if access_review else []
    dependencies = sorted(keys(source.get("dependencies", [])))
    if dependencies:
        holds.append("dependency")
    pilot = source.get("pilot")
    gate = None
    national = flag(source.get("national", False))
    if pilot is not None:
        fields(pilot, ["validated", "target_percent"])
        threshold = units(pilot["target_percent"])
        if threshold > 100:
            raise ValueError("Invalid BOQ target")
        size = metrics["sample_size"]
        passed = bool(size) and 100 * metrics["boq_count"] >= threshold * size
        if not flag(pilot["validated"]):
            holds.append("pilot_validation")
        if not passed:
            holds.append("boq_target")
        gate = dict(pilot, target_met=passed)
    deferred = source.get("defer")
    due = False
    if deferred is not None:
        fields(deferred, ["reason", "review_on"])
        key(deferred["reason"])
        due = day(deferred["review_on"]) <= as_of
        holds.append("deferred")
        deferred = dict(deferred)

    if pilot is not None:
        tier = "pilot"
    elif national and metrics["buyer_reach"] >= 10:
        tier = "national_anchor"
    elif metrics["sample_size"] < 10:
        tier = "long_tail"
    else:
        tier = "regional"
    return dict(tier=tier, dependencies=dependencies, pilot=gate, holds=holds,
                deferred=deferred, review_due=due)


def _candidate(source, as_of, known, prior_events):
    fields(source, ["id", "citation", "region", "cost", "cadence_days", "notices"],
           ["rights", "maintenance", "archive", "requests", "dependencies", "pilot", "national", "defer"])
    ids, amendments, metrics = measure(source["notices"])
    evidence, multiplier = assess(source, metrics, as_of)
    gate = _gate(source, metrics, evidence["access_review"], as_of)
    new = gain(ids, amendments, known, prior_events)
    row = dict(source=key(source["id"]), citation=key(source["citation"]), region=key(source["region"]),
               **metrics, **evidence, **gate, **new)
    return row, multiplier


def _order(pending, previous):
    # Keep hypothetical marginal credit separate from the observed baseline.
    credited, credited_events = set(), set()
    queue = []
    for name, (row, factor) in pending.items():
        potential = factor * (2 * row["new_count"] + row["amendment_count"]) / 2
        row["potential_score"] = decimal(potential)
        queue.append((bool(row["holds"]), -potential, name))
    heapify(queue)
    ordered = []
    while queue:
        held, _, name = heappop(queue)
        winner, factor = pending[name]
        if held:
            # Held entries keep their research priority but claim no yield.
            ids, events, score = set(), set(), 0
        else:
            ids = set(winner["new_ids"]) - credited
            events = {(e["invitation"], e["id"]) for e in winner["new_amendments"]} - credited_events
            score = factor * (2 * len(ids) + len(events)) / 2
            # Stale scores can only decrease. Select once the exact key beats
            # every remaining upper bound, including the source ID tie-break.
            current = (held, -score, name)
            if queue and current > queue[0]:
                heappush(queue, current)
                continue
            credited.update(ids)
            credited_events.update(events)
        winner.update(rank=len(ordered) + 1, previous_rank=previous.get(name), score=decimal(score),
                      credited_ids=sorted(ids), credited_amendments=[list(pair) for pair in sorted(events)])
        ordered.append(winner)
    return ordered


def _revision(revision, as_of, previous):
    known, prior_events, citations, gaps = baseline(revision["baseline"], revision.get("targets", []))
    pending, groups = {}, defaultdict(list)
    observed_kinds = {}
    for source in rows(revision["candidates"]):
        row, factor = _candidate(source, as_of, known, prior_events)
        name = row["source"]
        if name in pending or name in citations or row["citation"] in citations.values():
            raise ValueError("Expected distinct candidates independent of the baseline")
        pending[name] = (row, factor)
        for event in row["new_amendments"]:
            pair = (event["invitation"], event["id"])
            if observed_kinds.setdefault(pair, event["kind"]) != event["kind"]:
                raise ValueError("Conflicting amendment evidence")
        for dependency in row["dependencies"]:
            groups[dependency].append(name)
    if not pending:
        raise ValueError("No candidates")
    ranked = _order(pending, previous)
    regions = {item["region"] for item in ranked}
    if "regions" in revision:
        scope = keys(revision["regions"])
        if not regions <= scope:
            raise ValueError("Region outside review scope")
        regions = scope
    leading = {item["region"] for item in ranked[:3] if item["credited_ids"] or item["credited_amendments"]}
    return dict(baseline=citations, buyer_gaps=gaps, omitted_regions=sorted(regions - leading),
                dependency_groups={k: sorted(v) for k, v in sorted(groups.items())}, priorities=ranked)


def _digest(value):
    return sha256(freeze(value).encode()).hexdigest()


def rank(panel):
    """Validate the entire chain even when the caller reads an earlier revision."""
    fields(panel, ["revisions"], ["read"])
    history, seen = [], set()
    previous, parent, parent_hash, last_day = {}, None, None, None
    for revision in rows(panel["revisions"]):
        fields(revision, ["id", "as_of", "baseline", "candidates"], ["targets", "regions", "predecessor"])
        name = key(revision["id"])
        as_of = day(revision["as_of"])
        if "predecessor" not in revision or revision["predecessor"] != parent:
            raise UnlinkedRevision("Missing or incorrect predecessor")
        if name in seen or (last_day and as_of < last_day):
            raise ValueError("Repeated or out-of-order revision")
        snapshot = dict(id=name, as_of=revision["as_of"], predecessor=parent, predecessor_sha256=parent_hash,
                        input_sha256=_digest(revision), **_revision(revision, as_of, previous))
        parent_hash = _digest(snapshot)
        history.append(dict(snapshot, sha256=parent_hash))
        previous = {row["source"]: row["rank"] for row in snapshot["priorities"]}
        parent, last_day = name, as_of
        seen.add(name)
    if not history:
        raise ValueError("Empty revision history")
    selected = key(panel.get("read", parent))
    if selected not in seen:
        raise ValueError("Unknown revision")
    return dict(current=parent, read=selected, history=history, coverage="unknown", activation_allowed=False)
