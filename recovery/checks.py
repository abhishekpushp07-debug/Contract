"""Check the drill clock, hold unsafe worker restarts and record the operator trail."""
from datetime import timedelta
import re

from budget.model import fields, code, number
from dispatch.evidence import instant
from identity.model import encode
from policy.model import require
from validators.metadata import stamp


def bounded(data):
    stack = [(data, 0)]
    budget = 1 << 20
    while stack:
        value, depth = stack.pop()
        require(depth <= 32, "Excessive nesting")
        if type(value) in (list, dict):
            require(len(value) <= 2048, "Collection limit")
            if type(value) is dict:
                for name in value:
                    require(type(name) is str and len(name) <= 128, "Invalid field")
                    budget -= len(name)
                value = value.values()
            stack.extend((v, depth + 1) for v in value)
        elif type(value) is str:
            budget -= len(value)
        else:
            require(value is None or type(value) is bool or
                    (type(value) is int and abs(value) < 2**63), "Unsupported type")
        budget -= 1
        require(budget >= 0, "Oversized checkpoint")
    require(len(encode(data).encode()) <= 1 << 20, "Oversized checkpoint")


def items(values, limit=64, minimum=0):
    require(type(values) is list and minimum <= len(values) <= limit, "Invalid record count")
    return values


def sha(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value), "Invalid SHA-256")
    return value


def flags(values):
    ls = [code(v) for v in items(values)]
    require(len(ls) == len(set(ls)), "Repeated identifier")
    return set(ls)


def durations(ops, snapshot, issues):
    clock = ops["clock"]
    fields(clock, "outage requested boot copied parsed attachments verified")
    times = {k: instant(value) for k, value in clock.items()}
    requested, verified = times["requested"], times["verified"]
    require(snapshot <= times["outage"] <= requested <= times["boot"] <= times["parsed"]
            and requested <= times["copied"] <= verified
            and requested <= times["attachments"] <= verified and times["parsed"] <= verified,
            "Impossible recovery timeline")
    elapsed = dict(metadata=times["outage"] - snapshot, discovery=times["parsed"] - requested,
                   attachments=times["attachments"] - requested)
    fields(ops["targets"], "metadata attachments discovery")
    results = {}
    for name, interval in elapsed.items():
        target = number(ops["targets"][name], 525600) * 60
        seconds = int(interval.total_seconds())
        results[name] = dict(seconds=seconds, target_seconds=target,
                             over_seconds=max(0, seconds - target), met=seconds <= target)
        if seconds > target:
            issues.append(name + "_objective_missed")
    scheduled = {stamp(snapshot - timedelta(weeks=i)) for i in range(number(ops["weeks"], 52))}
    recorded = items(ops["weekly_full"], 52)
    require(set(recorded) <= scheduled and len(set(recorded)) == len(recorded),
            "Unexpected weekly slot")
    gaps = sorted(scheduled - set(recorded))
    if gaps:
        issues.append("weekly_backup_gap")
    return dict(clock=clock, objectives=results, weekly_gaps=gaps,
                recovery_seconds=int((verified - requested).total_seconds()))


def access(ops, issues):
    primary, alternate = code(ops["primary"]), code(ops["alternate"])
    present = flags(ops["on_duty"])
    require(primary != alternate and present <= {primary, alternate}, "Unknown operator")
    chosen = next((actor for actor in (primary, alternate) if actor in present), None)
    if not chosen:
        issues.append("no_operator")
    for step in items(ops["steps"], 16):
        fields(step, "action actor at expired replacement")
        require(step["actor"] in present and step["action"] == "replace_expired_route_key" and
                code(step["expired"]) != code(step["replacement"]) and
                instant(ops["clock"]["requested"]) <= instant(step["at"]) <= instant(ops["clock"]["verified"]),
                "Unauthorized recovery step")
    available = flags(ops["available"])
    order = ["kms", "objects", "database"]
    require(available <= set(order), "Unknown service")
    if available != set(order):
        issues.append("missing_dependency")
    return dict(operator=chosen, primary_present=primary in present, manual=ops["steps"],
                dependency_order=order, unavailable=sorted(set(order) - available))


def regions(ops, marker, issues):
    r = ops["regions"]
    fields(r, "original alternate disabled prefer lease_until replica_sha256")
    a, b = code(r["original"]), code(r["alternate"])
    disabled = flags(r["disabled"])
    require(a != b and disabled <= {a, b} and r["prefer"] in (a, b), "Unknown worker region")
    matches = sha(r["replica_sha256"]) == marker
    selected = r["prefer"]
    if not matches:
        issues.append("replica_checksum_mismatch")
    if selected in disabled or (selected == b and not matches):
        selected = a if a not in disabled else (b if b not in disabled and matches else None)
        issues.append("failover_rejected")
    if selected is None:
        issues.append("no_verified_region")
    expired = instant(r["lease_until"]) <= instant(ops["clock"]["verified"])
    if not expired:
        issues.append("unexpired_lease")
    return dict(target=selected, preferred=r["prefer"], replica_matches=matches,
                previous_lease_expired=expired, disabled=sorted(disabled))


def queues(ops, scope, approvals, issues):
    loaded, start = ops["registry_at"], instant(ops["worker_at"])
    clock = ops["clock"]
    require(instant(clock["boot"]) <= start <= instant(clock["verified"]), "Invalid worker time")
    if loaded is not None:
        require(instant(clock["requested"]) <= instant(loaded) <= instant(clock["verified"]),
                "Invalid registry time")
    if loaded is None or instant(loaded) > start:
        issues.append("registry_unavailable_at_start")
    registry = {}
    for approval in items(approvals):
        fields(approval, "source grant tenant buyer max_per_minute expires committed approved")
        source = code(approval["source"])
        require(source not in registry and type(approval["approved"]) is bool
                and all(scope[k] == approval[k] for k in ("buyer", "tenant")), "Invalid registry scope")
        code(approval["grant"])
        number(approval["committed"], 1_000_000, minimum=0)
        number(approval["max_per_minute"], 1000)
        if instant(approval["expires"]) <= instant(clock["verified"]) or not approval["approved"]:
            issues.append("approval_expired_or_missing")
        registry[source] = approval
    plan = {}
    for row in items(ops["queues"], 64, 1):
        fields(row, "source tenant buyer grant authorized budget verified attempted cursor_valid")
        source = code(row["source"])
        require(source not in plan and all(scope[k] == row[k] for k in ("tenant", "buyer"))
                and type(row["authorized"]) is bool and type(row["cursor_valid"]) is bool, "Queue scope")
        approval = registry.pop(source, None)
        if (not approval or not row["authorized"] or approval["grant"] != row["grant"] or
                number(row["budget"], 1000) > approval["max_per_minute"]):
            issues.append("source_not_authorized")
        last = number(row["verified"], 1_000_000, minimum=0)
        attempted = number(row["attempted"], 1_000_001)
        if not row["cursor_valid"] or attempted != last + 1 or not approval or approval["committed"] != last:
            issues.append("cursor_unverified")
        budget = number(row["budget"], 1000)
        plan[source] = dict(source=source, grant=code(row["grant"]), per_minute=budget,
                            verified=last, resume_page=max(1, last), retry_page=last + 1,
                            initial_requests=1)
    if registry:
        issues.append("registry_queue_gap")
    require(scope["source_id"] in plan, "Missing registered source")
    priority = [scope["source_id"]] + sorted(set(plan) - {scope["source_id"]})
    return [plan[name] for name in priority]
