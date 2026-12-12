"""Build a deterministic, source-level triage report from one local snapshot."""

from datetime import timedelta

from .health import assess, FAILURES, SUCCESS
from .ownership import roster, CHANNELS
from .recovery import recovery
from .validation import array, clock, fields, key, require


def _incident(event, source, channel, category, host, owners):
    if host:
        owner = owners[host]
    else:
        role = "rights_reviewer" if category == "rights" else "maintainer"
        owner = source["roles"][role]
    return dict(id=event["issue"], channel=channel, category=category, host=host,
                owner=owner, sources=[source["id"]], observations=[])


def _intake(panel, now):
    hosts = panel.get("hosts", {})
    require(isinstance(hosts, dict), "Expected host assignments")
    owners = {key(name): key(person) for name, person in hosts.items()}
    sources = {}
    cases = {}
    seen = set()
    for row in array(panel["sources"]):
        source = roster(row, now)
        name = source["id"]
        require(name not in sources, "Duplicate source")
        sources[name] = source
        source.update(channels={}, successes={})
        for channel in CHANNELS:
            data = row["channels"][channel]
            health, ordered, ticks = assess(data, now)
            source["channels"][channel] = health
            source["successes"][channel] = ticks
            host = key(data["host"]) if "host" in data else None
            require(not host or host in owners, "Missing host assignment")
            for event in ordered:
                require(event["id"] not in seen, "Duplicate observation ID")
                seen.add(event["id"])
                if event["code"] in SUCCESS:
                    continue
                category = FAILURES[event["code"]]
                dependency = host if category == "network" else None
                case = cases.setdefault(event["issue"],
                                        _incident(event, source, channel, category, dependency, owners))
                require(case["category"] == category and case["channel"] == channel
                        and case["host"] == dependency and (dependency or name in case["sources"]),
                        "Issue ID reused outside its scope")
                if name not in case["sources"]:
                    case["sources"].append(name)
                case["observations"].append(dict(event, source=name))
    require(sources, "Expected at least one active source")
    return sources, cases


def _opening(case):
    return clock(case["observations"][0]["at"])


def _gaps(source, channel, data, now):
    """Reconstruct stale intervals from the retained polling history."""
    health = source["channels"][channel]
    ticks = source["successes"][channel]
    # A declared monitoring start permits sparse earlier history for recurrence.
    start = clock(data["tracking_since"]) if "tracking_since" in data else None
    origins = [(tick, tick.isoformat()) for tick in ticks if start is None or tick >= start]
    if start:
        origins.insert(0, (start, None))
    if not origins and health["status"] == "unknown":
        health["action"] = dict(owner=source["roles"]["maintainer"], task="supply_tracking_since")
    for i, (at, last) in enumerate(origins):
        # Polls have whole-second precision. Freshness is inclusive of the TTL.
        if (now - at).total_seconds() <= health["ttl_minutes"] * 60:
            continue
        opened = at + timedelta(minutes=health["ttl_minutes"], seconds=1)
        if i + 1 < len(origins) and origins[i + 1][0] <= opened:
            continue
        issue = f"monitor:{source['id']}:{channel}:{opened.isoformat()}"
        yield dict(issue=issue, source=source["id"], at=opened.isoformat(), revision=source["revision"],
                   code="stale" if last else "unknown", last_success_at=last)


def _link_monitor(worker, monitor):
    """Keep the prior intake and timeline. Only the worker incident routes actions."""
    worker.setdefault("linked_monitors", []).append({
        key: monitor[key] for key in ("id", "observations", "timeline", "owner", "urgency",
                                     "requests", "evidence", "missing_files")
    })
    priority = ("normal", "urgent", "emergency")
    worker["urgency"] = max(worker["urgency"], monitor["urgency"], key=priority.index)


def triage(panel):
    fields(panel, "as_of sources", "hosts issues")
    now = clock(panel["as_of"])
    sources, cases = _intake(panel, now)
    notes = panel.get("issues", {})
    require(isinstance(notes, dict), "Expected issue notes")
    reported = {}
    linked = set()
    for issue, case in cases.items():
        case["observations"].sort(key=lambda row: (clock(row["at"]), row["id"]))
        case["sources"].sort()
        affected = [sources[name] for name in case["sources"]]
        case.update(recovery(case, notes.get(issue, {}), affected, now))
        if case["category"] != "rights":
            closed = clock(case["timeline"][-1]["at"]) if case["status"] == "restored" else now
            for name in case["sources"]:
                first = next(row for row in case["observations"] if row["source"] == name)
                reported.setdefault((name, case["channel"]), []).append((clock(first["at"]), issue, closed))

    for row in panel["sources"]:
        name = row["id"]
        source = sources[name]
        for channel, data in row["channels"].items():
            for event in _gaps(source, channel, data, now):
                issue = event["issue"]
                opened = clock(event["at"])
                # A delayed report may explain a gap that already has operator notes.
                # Prefer the most recent failure active on this source at the lapse.
                matches = [(begin, worker) for begin, worker, end in reported.get((name, channel), [])
                           if begin <= opened <= end]
                if matches and issue not in notes:
                    continue
                case = _incident(event, source, channel, "freshness", None, {})
                case["observations"].append(event)
                case.update(recovery(case, notes.get(issue, {}), [source], now))
                if matches:
                    _, worker = max(matches)
                    _link_monitor(cases[worker], case)
                    linked.add(issue)
                else:
                    cases[issue] = case
        del source["successes"]
    require(notes.keys() <= cases.keys() | linked, "Unlinked issue notes")

    incidents = sorted(cases.values(), key=lambda row: (_opening(row), row["id"]))
    for i, case in enumerate(incidents):
        case["recurrence"] = [other["id"] for other in incidents[:i]
                              if other["category"] == case["category"] and other["channel"] == case["channel"]
                              and set(other["sources"]).intersection(case["sources"])
                              and _opening(case) - _opening(other) <= timedelta(days=7)]
        if case["recurrence"]:
            case["recurrence"].append(case["id"])
    return dict(as_of=panel["as_of"], sources=list(sources.values()), incidents=incidents)
