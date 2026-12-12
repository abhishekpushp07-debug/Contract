"""Compare one approved scope across two generations without mutating either."""
from collections import defaultdict
from copy import deepcopy
from statistics import median

from validators.metadata import utc
from .schema import validate


def _current(review, now):
    return bool(review and review["start"] <= now < review["end"])


def _route(portal, now):
    review = portal.get("review")
    owned = bool(review and review["ownership"] == "publisher")
    current = owned and _current(review, now)
    rights = {key: bool(current and review[key]) for key in ("collect", "metadata", "link", "mirror")}
    retired = "retired_on" in portal and portal["retired_on"] <= now[:10]
    status = "retired" if retired else portal["status"]
    approved = rights["collect"] and rights["metadata"] and rights["link"]
    return dict(source=portal["source"], base=portal["base"], status=status,
                retired_on=portal.get("retired_on"), review=review, verified_owner=owned,
                rights=rights, approved=approved, available=approved and status == "up")


def predecessor(report):
    """Resolve the replacement's binding to the prior version of the route."""
    routes = report["routes"]
    old = routes["old"]
    if routes["new"].get("predecessor") == old["source"]:
        return old
    return None


def resolve(report, source, reference):
    """Find an exact historical observation, even when the current link has moved."""
    for item in report["opportunities"]:
        if item["reference"] == reference:
            return next((row for row in item["observations"] if row["source"] == source), None)
    return None


def _index(portal):
    observations = {}
    for row in portal["notices"]:
        amendments = sorted(row["amendments"])
        lag = (utc(row["seen_at"]) - utc(row["issued_at"])).total_seconds()
        observations[row["reference"]] = dict(row, source=portal["source"],
                                               amendments=amendments, lag_seconds=int(lag))
    return observations


def _compare(old, new, approved, gap):
    opportunities, queue, added = [], [], []
    old_lags, new_lags = [], []
    for ref in sorted(old.keys() | new.keys()):
        before, after = old.get(ref), new.get(ref)
        differences = []
        if before is None:
            status = "new_only"
            added.append(ref)
        elif after is None:
            status = "old_only"
            differences.append("missing_notice")
        else:
            for key in ("title", "issued_at", "amendments"):
                if before[key] != after[key]:
                    differences.append(key)
            if not approved:
                differences.append("pending_review")
            status = "unresolved" if differences else "verified"
            if status == "verified":
                old_lags.append(before["lag_seconds"])
                new_lags.append(after["lag_seconds"])
        if differences:
            missing = set(before["amendments"]) - set(after["amendments"] if after else [])
            queue.append(dict(reference=ref, reasons=differences, missing_amendments=sorted(missing)))
        opportunities.append(dict(reference=ref, status=status,
                                  observations=[row for row in (before, after) if row]))
    prior = median(old_lags) if old_lags else None
    later = median(new_lags) if new_lags else None
    delta = later - prior if old_lags else None
    latency = dict(pairs=len(old_lags), old_seconds=prior, new_seconds=later, delta_seconds=delta,
                   regression=delta > 0 if delta is not None else None)
    covered = bool(old) and not queue and not gap
    continuity = dict(old_count=len(old), new_count=len(new), verified=len(old_lags),
                      unresolved=len(queue), added=added, legacy_covered=covered,
                      parity=covered and not added)
    return dict(opportunities=opportunities, queue=queue, latency=latency, continuity=continuity)


def _inventory(panel, old):
    now = panel["as_of"]
    inventory = []
    for item in sorted(panel.get("archives", []), key=lambda row: row["url"]):
        grant = item.get("review")
        fresh = old["status"] != "retired" or item["checked_at"][:10] >= old["retired_on"]
        allowed = (fresh and old["rights"]["link"] and item["reachable"]
                   and _current(grant, now) and grant["link"])
        inventory.append(dict(item, source=old["source"], channel="archive", link_allowed=allowed))
    return inventory


def _plan(panel, routes, comparison):
    old, new = routes["old"], routes["new"]
    target = panel["new_percent"]
    holds = []
    if panel["mode"] != "switch":
        holds.append(panel["mode"])
    if not old["approved"] or not new["available"]:
        holds.append("review_or_availability")
    if target < 100 and not old["available"]:
        holds.append("prior_unavailable")
    if not comparison["continuity"]["legacy_covered"]:
        holds.append("incomplete_overlap")
    if comparison["latency"]["regression"]:
        holds.append("slower_detection")
    # An outage pauses recovery work without consuming its reservation.
    reserved = panel["legacy_slots"] if old["approved"] and old["status"] != "retired" else 0
    if old["status"] == "retired":
        holds.append("prior_retired")
    if not reserved:
        holds.append("no_recovery_budget")
    active = 0 if holds else target
    remaining = 100 - active if old["available"] else 0
    return dict(mode=panel["mode"], requested_percent=target, holds=holds,
                new_percent=active, old_percent=remaining, held_percent=100 - active - remaining,
                legacy_slots=reserved, usable_legacy_slots=reserved if old["available"] else 0,
                rollback_available=old["available"])


def _preview(old, new, routes, plan, inventory):
    """Preview public metadata separately from the private comparison."""
    files = defaultdict(list)
    for entry in inventory:
        if entry["link_allowed"]:
            files[entry["reference"]].append(entry["url"])
    current = new if plan["new_percent"] else {}
    historical = old if routes["old"]["rights"]["metadata"] else {}
    records = []
    for ref in sorted(historical.keys() | current.keys()):
        record = current.get(ref) or historical[ref]
        archived = historical.get(ref) if routes["old"]["rights"]["link"] else None
        official = record["url"] if ref in current or routes["old"]["available"] else None
        records.append(dict(reference=ref, title=record["title"], official_url=official,
                            historical_url=archived["url"] if archived else None,
                            archive_files=files[ref], amendments=record["amendments"]))
    return records


def reconcile(panel):
    """Build a deterministic, private receipt for a single offline comparison."""
    validate(panel)
    now = panel["as_of"]
    routes = {name: _route(panel[name], now) for name in ("old", "new")}
    old, new = routes["old"], routes["new"]
    new["predecessor"] = old["source"]
    crosswalk = [dict(source=panel[name]["source"], evidence=panel[name]["mapping"])
                 for name in ("old", "new")]
    watermark = {name: dict(panel[name]["snapshot"], source=routes[name]["source"])
                 for name in ("old", "new")}
    watermark["cutover_at"] = panel["cutover_at"]
    window = panel.get("maintenance")
    down = old["status"] == "down"
    suppressed = bool(down and window and window["start"] <= now < window["end"])
    maintenance = dict(window=window, suppressed=suppressed, alert=down and not suppressed)

    before, after = _index(panel["old"]), _index(panel["new"])
    comparison = _compare(before, after, old["approved"] and new["approved"], panel.get("gap"))
    plan = _plan(panel, routes, comparison)
    new["role"] = "active" if plan["new_percent"] else "candidate"
    backfill = None
    if "gap" in panel:
        backfill = dict(panel["gap"], source=old["source"], scheduled=plan["usable_legacy_slots"] > 0)
    inventory = _inventory(panel, old)
    public = _preview(before, after, routes, plan, inventory)
    return deepcopy(dict(as_of=now, release=panel.get("release"), maintenance=maintenance,
                         routes=routes, crosswalk=crosswalk, inventory=inventory, watermark=watermark,
                         traffic=plan, backfill=backfill, public=public, **comparison))
