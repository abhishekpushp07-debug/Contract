"""Reconcile observed identities across windows in one cited source scope."""
from datetime import date

from policy.model import require
from .evidence import DAY, check_panel, digest
from .scan import SPLITTABLE, order_key, scan


def _days(segment):
    day = date.fromisoformat(segment["start"])
    end = date.fromisoformat(segment["end"])
    while day < end:
        yield day.isoformat()
        day += DAY


def _daily(segment):
    return [dict(start=day, end=(date.fromisoformat(day) + DAY).isoformat())
            for day in _days(segment)]


def _observed(segment):
    # A loop terminates admission. Preserve the rejected boundary in the evidence.
    pages = segment["pages"]
    for page in pages[:-1] if segment["stop"] else pages:
        yield from page["observations"]


def _index(segment):
    by_day = {day: set() for day in _days(segment)}
    for row in _observed(segment):
        by_day.setdefault(row["issued"][:10], set()).add(row["id"])
    return by_day


def _records(rows):
    return {row["id"]: (row["issued"], row["title"]) for row in rows}


def _history(previous, root, current, warnings):
    if not previous:
        return None
    latest = None
    prior = []
    for earlier in previous:
        require(all(earlier[k] == root[k] for k in ("start", "end", "order", "partition_by")),
                "Unrelated previous scan")
        if latest:
            require(earlier["pages"][0]["source"]["observed_at"] > latest, "Stale scan")
        latest = earlier["pages"][-1]["source"]["observed_at"]
        prior.append(_records(_observed(earlier)))
        if earlier["snapshot"] == root["snapshot"] and root["snapshot"] is not None:
            changed = any(current.get(key) != value for key, value in prior[-1].items())
            if earlier["total"] != root["total"] or changed or earlier["complete"] and prior[-1] != current:
                warnings.add("snapshot_conflict")
    require(root["pages"][0]["source"]["observed_at"] > latest, "Refresh must follow prior scans")
    known = set().union(*prior)
    missing = known - current.keys()
    if missing:
        warnings.add("disappeared_during_scan")
    # Only call a row recovered when an earlier read proves its presence,
    # the intervening scan missed it and the new scan observed it again.
    # An interrupted baseline has no demonstrated final row.
    original_last = next(reversed(prior[0]), None) if previous[0]["complete"] else None
    restored = (prior[0].keys() - prior[-1].keys()) & current.keys()
    return dict(missing=sorted(missing), added=sorted(current.keys() - known),
                recovered=sorted(restored), original_last=original_last,
                recovered_last=original_last if original_last in restored else None,
                overlap=sorted(prior[-1].keys() & current.keys()),
                evidence=[p["source"]["sha256"] for segment in [*previous, root]
                          for p in segment["pages"]])


def _gap(segment, reasons):
    return dict(start=segment["start"], end=segment["end"], reasons=sorted(reasons))


def _partitions(root, children, daily, warnings):
    """Verify children independently. Never add the capped parent's count."""
    require(root["partition_by"] == "issue_date" and daily, "Unsupported date subdivision")
    rows, covered, gaps, ranges = {}, {}, [], set()
    for child in children:
        require(root["start"] <= child["start"] < child["end"] <= root["end"]
                and (root["start"], root["end"]) != (child["start"], child["end"]),
                "Partition must be a proper subset")
        interval = child["start"], child["end"]
        issues = set(child["warnings"])
        if interval in ranges:
            issues.add("duplicate_partition")
        ranges.add(interval)
        for key in ("partition_by", "order", "snapshot", "cap"):
            if child[key] != root[key]:
                issues.add("partition_mismatch_" + key)
        if issues:
            gaps.append(_gap(child, issues))
            warnings.add("unverified_partition")
        for day, ids in _index(child).items():
            if covered.setdefault(day, ids) != ids:
                warnings.add("overlap_disagreement")
        for row in _observed(child):
            value = (row["issued"], row["title"])
            if rows.setdefault(row["id"], value) != value:
                warnings.add("conflicting_id")

    for window in daily:
        if window["start"] not in covered:
            gaps.append(_gap(window, ["missing_partition"]))
            warnings.add("missing_partition")
    for row in _observed(root):
        if row["id"] not in rows:
            warnings.add("missing_parent_id")
        elif rows[row["id"]] != (row["issued"], row["title"]):
            warnings.add("conflicting_id")
    return rows, gaps


def reconcile(panel):
    """Check one normalized, private, offline listing journal."""
    check_panel(panel)
    root = scan(panel, panel["window"], panel.get("checkpoint"))
    previous = [scan(panel, group) for group in panel.get("previous", [])]
    children = [scan(panel, group) for group in panel.get("partitions", [])]
    daily = _daily(root) if root["partition_by"] == "issue_date" else []
    can_split = len(daily) > 1
    split = root["capped"] and can_split
    plan = dict(field=root["partition_by"], split_required=root["capped"],
                scheduled=daily if split else [],
                independent_queries=len({(s["start"], s["end"]) for s in children}))
    warnings = set(root["warnings"])
    if children:
        require(can_split, "No supported split")
        current, gaps = _partitions(root, children, daily, warnings)
        # A capped parent's missing tail is expected only if children resolve it.
        if split:
            warnings -= SPLITTABLE
    else:
        current, gaps = _records(_observed(root)), []
    total = root["total"]["value"]
    shortfall = None if total is None else max(total - len(current), 0)
    if shortfall:
        warnings.add("short_count")
    if root["total"]["precision"] == "exact" and total < len(current):
        warnings.add("excess_count")
    changes = _history(previous, root, current, warnings)
    ids = sorted(current, key=lambda key: order_key(
        dict(id=key, issued=current[key][0]), root["order"]))
    if children:
        prefix = [row["id"] for row in _observed(root)]
        if ids[:len(prefix)] != prefix:
            warnings.add("partition_prefix_mismatch")
    limited = any(s["status_coverage"] == "limited" for s in [root, *children])
    if warnings and not gaps:
        gaps.append(_gap(root, warnings))
    proof = None
    if not warnings:
        proof = dict(input_sha256=digest(panel), ids_sha256=digest(ids),
                     boundaries=[s["receipt"] for s in children or [root]])
    return dict(scope=root["pages"][0]["source"]["source_key"], offline=True, fetch_allowed=False,
                window=root, previous=previous, partitions=children, plan=plan,
                status_coverage="limited" if limited else "all",
                changes=changes, cancellations=[], tie_break="native_id_ascending",
                canonical_ids=ids, distinct=len(ids), shortfall=shortfall, gaps=gaps,
                warnings=sorted(warnings), complete=not warnings, proof=proof)
