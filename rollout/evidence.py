"""Assess workload, evidence of access and gaps in the independent baseline."""

from collections import defaultdict
from fractions import Fraction

from .sample import day, decimal, fields, flag, fraction, key, keys, measure, rows, units


def baseline(sources, targets):
    known, events, buyers = set(), {}, set()
    citations = {}
    for source in rows(sources):
        fields(source, ["id", "citation", "notices", "buyers"])
        name = key(source["id"])
        if name in citations:
            raise ValueError("Duplicate baseline source")
        citations[name] = key(source["citation"])
        ids, changes, _ = measure(source["notices"])
        known.update(ids)
        for scope, kind in changes.items():
            if events.setdefault(scope, kind) != kind:
                raise ValueError("Contradictory baseline amendment")
        buyers.update(keys(source["buyers"]))
    if not citations:
        raise ValueError("A cited baseline is required")
    requested = {}
    for target in rows(targets):
        fields(target, ["id", "state", "kind"])
        key(target["state"])
        if target["kind"] not in ("state", "urban") or key(target["id"]) in requested:
            raise ValueError("Invalid or repeated buyer target")
        requested[target["id"]] = dict(target)
    gaps = [requested[name] for name in sorted(requested.keys() - buyers)]
    return known, events, citations, gaps


def workload(maintenance, as_of):
    if maintenance is None:
        return {}, Fraction(0), Fraction(1)
    fields(maintenance, ["since", "repairs", "changes"])
    start = day(maintenance["since"])
    days = (as_of - start).days + 1
    if days <= 0:
        raise ValueError("Maintenance starts after assessment")

    def incidents(items):
        dates = {}
        for item in rows(items):
            fields(item, ["id", "date"])
            when = day(item["date"])
            if not start <= when <= as_of or dates.setdefault(key(item["id"]), when) != when:
                raise ValueError("Invalid incident date")
        return len(dates)

    repairs = incidents(maintenance["repairs"])
    changes = incidents(maintenance["changes"])
    monthly = Fraction(30 * repairs, days)
    stability = Fraction(days, days + 7 * changes)
    return dict(repair_frequency=fraction(repairs, days), changes=fraction(changes, days),
                repairs_per_month=decimal(monthly), stability=decimal(stability)), monthly, stability


def demand(requests):
    by_id, verticals = {}, defaultdict(list)
    for item in rows(requests):
        fields(item, ["id", "vertical", "citation"])
        identity = key(item["id"])
        key(item["vertical"])
        key(item["citation"])
        if by_id.setdefault(identity, item) != item:
            raise ValueError("Conflicting request")
    for name, request in sorted(by_id.items()):
        verticals[request["vertical"]].append(dict(id=name, citation=request["citation"]))
    return {name: dict(count=len(group), requests=group) for name, group in sorted(verticals.items())}


def assess(source, metrics, as_of):
    """Return observable evidence plus the exact per-unit score multiplier."""
    cost = units(source["cost"])
    cadence = units(source["cadence_days"])
    language_cost = len(metrics["languages"])
    profile, repairs, stability = workload(source.get("maintenance"), as_of)
    effort = cost + repairs + language_cost
    window = source.get("archive")
    if window is not None:
        fields(window, ["start", "end", "citation"])
        key(window["citation"])
        if not day(window["start"]) <= day(window["end"]) <= as_of:
            raise ValueError("Invalid archive window")
        window = dict(window)

    rights = source.get("rights")
    if rights is not None:
        fields(rights, ["collect", "mirror", "citation"])
        key(rights["citation"])
        for name in ("collect", "mirror"):
            flag(rights[name])
        rights = dict(rights)
    authorized = bool(rights and rights["collect"] and rights["mirror"])
    evidence = dict(cost=cost, language_cost=language_cost, maintenance=profile or None,
                    effort=decimal(effort), cadence_days=cadence, archive=window,
                    rights=rights, access_review=not authorized, demand=demand(source.get("requests", [])))
    return evidence, stability / (effort * cadence)
