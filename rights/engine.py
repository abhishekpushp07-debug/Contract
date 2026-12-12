"""Determine scoped permissions from dated evidence, without I/O or implicit grants."""

from copy import deepcopy
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from policy.model import require

from .schema import ACTIONS, AUTOMATED, validate


_PENDING = {"unsupported", "no_snapshot", "no_grant", "not_started", "conflict", "robots_unknown"}


def _current(history, at):
    return next((s for s in reversed(history) if s["observed_at"] <= at), None)


def _matches(rule, item, action):
    path = urlsplit(item["url"]).path or "/"
    scope = rule["path"]
    return (rule["action"] == action and rule["owner"] == item["owner"]
            and rule["class"] == item["class"]
            and (path.startswith(scope) if scope.endswith("/") else path == scope))


def _end(rule):
    return rule.get("withdrawn_at", rule["end"])


def _reason(snapshot, item, action, at, scoped, active, interval):
    if action not in ACTIONS:
        return "unsupported"
    if not snapshot:
        return "no_snapshot"
    if not scoped:
        return "no_grant"
    # Never fall back to a broader permission when a matching grant is withdrawn.
    if any(r.get("withdrawn_at") and r["withdrawn_at"] <= at for r in scoped):
        return "withdrawn"
    if not active:
        return "not_started" if all(r["start"] > at for r in scoped) else "expired"
    effects = {r["effect"] for r in active}
    if "allow" in effects and len(effects) > 1:
        return "conflict"
    if "deny" in effects:
        return "prohibited"
    if "bidder_only" in effects:
        return "bidder_only"
    if action in AUTOMATED:
        if "robots" not in snapshot:
            return "robots_unknown"
        path = urlsplit(item["url"]).path or "/"
        if any(path.startswith(p) for p in snapshot["robots"]["disallow"]):
            return "robots_disallow"
    if action == "listing" and interval < max(r["min_minutes"] for r in active):
        return "rate_limit"
    return "granted"


def _check(snapshot, item, action, at, interval=None):
    scoped = [r for r in snapshot["rules"] if _matches(r, item, action)] if snapshot else []
    active = [r for r in scoped if r["start"] <= at < _end(r)]
    return _reason(snapshot, item, action, at, scoped, active, interval), scoped, active


def _validate_copy(item, history):
    receipt = item["copy"]
    at = receipt["captured_at"]
    snapshot = _current(history, at)
    reason, _, active = _check(snapshot, item, "mirror", at)
    require(reason == "granted" and snapshot["id"] == receipt["snapshot"]
            and receipt["rule"] in {r["id"] for r in active},
            "Copy must cite a valid scoped mirror grant at capture")


def _deadline(item, history, action, capture, at, *, conditional=False):
    """Check continuity from capture. Later grants cannot resurrect a lapsed copy."""
    # An existing cap catches end dates and withdrawals. Also visit new snapshots
    # and rules coming into force, including temporary restrictions between reads.
    events = {capture}
    for snapshot in history:
        observed = snapshot["observed_at"]
        if observed > at:
            break
        if capture < observed:
            events.add(observed)
        for rule in snapshot["rules"]:
            if capture < rule["start"] <= at and _matches(rule, item, action):
                events.add(rule["start"])
    deadline = None
    for instant in sorted(events):
        if deadline and instant >= deadline:
            break
        reason, _, active = _check(_current(history, instant), item, action, instant)
        # An existing copy can have a separately attested origin. Once explicit
        # retention terms apply, a gap or veto permanently closes that copy.
        if conditional and deadline is None and reason in {"no_grant", "not_started"}:
            continue
        if reason != "granted":
            return instant
        end = min(_end(r) for r in active)
        if action == "retain":
            days = min(r["days"] for r in active)
            try:
                limit = datetime.fromisoformat(capture) + timedelta(days=days)
            except OverflowError as error:
                raise ValueError("Retention deadline outside supported calendar") from error
            end = min(end, limit.isoformat().replace("+00:00", "Z"))
        deadline = min(deadline, end) if deadline else end
    return deadline


def _copy_reason(item, history, at):
    capture = item["copy"]["captured_at"]
    if at >= _deadline(item, history, "mirror", capture, at):
        return "copy_expired"
    limit = _deadline(item, history, "retain", capture, at, conditional=True)
    if limit and at >= limit:
        current = _check(_current(history, at), item, "retain", at)[0]
        return "conflict" if current == "conflict" else "retention_blocked"
    return "granted"


def _display(item, action, active):
    field = "title" if action == "display_title" else "text"
    require(field in item, f"Missing authorized {field}")
    value = item[field]
    if action == "quote":
        value = value[:min(r["max_chars"] for r in active)]
    return dict(text=value, attribution=dict(owner=item["owner"], url=item["url"]))


def _manifest(snapshot, item, at, local):
    link = _check(snapshot, item, "link", at)[0]
    retrieval = _check(snapshot, item, "retrieve", at)[0]
    access = {"granted": "allowed", "bidder_only": "bidder_only"}.get(
        retrieval, "pending" if retrieval in _PENDING else "restricted")
    return dict(official_url=item["url"] if link == "granted" else None,
                local_url=local, retrieval=access)


def _decision(request, item, history):
    at, action = request["at"], request["action"]
    snapshot = _current(history, at)
    reason, scoped, active = _check(snapshot, item, action, at, request.get("interval_minutes"))
    local = purge = retain_until = display = None
    if action == "retain" and reason == "granted":
        retain_until = _deadline(item, history, action, item["captured_at"], at)
        if at >= retain_until:
            reason = "retention_elapsed"
    if action == "mirror" and "copy" in item:
        copy = item["copy"]
        if reason == "granted":
            reason = _copy_reason(item, history, at)
        if reason == "granted":
            local = "/copies/" + copy["id"]
        else:
            purge = dict(copy=copy["id"], snapshot=copy["snapshot"], rule=copy["rule"],
                         status="required")
    allowed = reason == "granted"
    if allowed and action in {"display_title", "display_text", "quote"}:
        display = _display(item, action, active)
    review = reason in _PENDING
    return dict(request, snapshot=snapshot["id"] if snapshot else None,
                rules=[r["id"] for r in scoped], active=[r["id"] for r in active],
                status="allow" if allowed else ("pending" if review else "deny"),
                reason=reason, review=review, manifest=_manifest(snapshot, item, at, local),
                schedule=allowed and action in AUTOMATED, retain_until=retain_until,
                display=display, purge=purge)


def evaluate(panel):
    """Return an offline decision report. Invalid panels raise ValueError as a unit."""
    resources = validate(panel)
    for item, history in resources.values():
        if "copy" in item:
            _validate_copy(item, history)
    decisions = [_decision(q, *resources[q["resource"]]) for q in panel["requests"]]
    snapshots = [{k: deepcopy(v) for k, v in s.items() if k != "rules"} for s in panel["snapshots"]]
    matrix = [dict(rule, snapshot=s["id"], origin=s["origin"])
              for s in panel["snapshots"] for rule in s["rules"]]
    catalog = [dict({k: deepcopy(v) for k, v in item.items() if k not in {"title", "text"}},
                    host=urlsplit(item["url"]).hostname) for item in panel["resources"]]
    return dict(snapshots=snapshots, matrix=matrix, resources=catalog, decisions=decisions,
                reviews=[d["id"] for d in decisions if d["review"]])
