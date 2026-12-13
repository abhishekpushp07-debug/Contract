"""Measure offline visibility, publication and recorder delays for one sampled edition."""
from policy.model import fields, require
from registry.model import day, items, key, label
from sampling import draw
from sampling.design import bounded, digest

from .clocks import clocks, emergence, instant, printed, refresh_windows
from .evidence import identity, impact, notifications, outages, receipt
from .summary import summarize


def _events(rows, sources, units):
    events = {}
    for event in items(rows, 512):
        fields(event, "source buyer day tender lot version evidence kind priority probes", "publisher")
        sid = key(event["source"])
        unit = sid + "@" + day(event["day"])
        require(unit in units and label(event["buyer"]) in sources[sid]["buyers"],
                "Unselected publisher-day or buyer")
        ident = identity(event)
        key(event["evidence"])
        require(ident not in events, "Repeated source change")
        require(event["kind"] in ("notice", "amendment")
                and event["priority"] in ("critical", "ordinary"), "Unknown change class")
        events[ident] = event
    return events


def _logs(rows, events):
    logs = {}
    for row in items(rows, 512):
        require(type(row) is dict and all(f in row for f in ("source", "tender", "lot", "version")),
                "Missing worker identity")
        ident = identity(row)
        require(ident in events and ident not in logs
                and row.get("evidence") == events[ident]["evidence"], "Mismatched or repeated log")
        logs[ident] = row
    return logs


def measure(visibility, stage_timestamps):
    """Evaluate a bounded C092 selection and its separately pinned stage evidence."""
    bounded(dict(visibility=visibility, stage_timestamps=stage_timestamps))
    v, stages = visibility, stage_timestamps
    fields(v, "frame seed as_of reviewer events", "refresh")
    fields(stages, "visibility_sha256 tenant recorder logs policy", "subscriber dispatch health")
    require(stages["visibility_sha256"] == digest(v), "Changed visibility evidence")
    require(key(v["reviewer"]) != key(stages["recorder"]), "Independent observer required")
    selection = draw(v["frame"], v["seed"])
    tenant = selection["tenant"]
    require(tenant == stages["tenant"], "Tenant mismatch")
    frame = selection["frame"]
    now = instant(v["as_of"])
    start, end = (instant(frame["window"][k]) for k in ("start", "end"))
    require(end <= now, "Incomplete review window")
    units = {u["id"]: u for u in selection["units"]}
    selected = {u["source"] for u in units.values()}
    sources = {s["id"]: s for s in frame["directory"]["sources"] if s["id"] in selected}
    events = _events(v["events"], sources, units)
    logs = _logs(stages["logs"], events)
    histories = outages(stages.get("health", []), tenant, sources, units, now)
    subscriber = key(stages["subscriber"]) if "subscriber" in stages else None
    messages = notifications(stages.get("dispatch", []), subscriber, tenant, sources, events, units, now)
    observed = set()
    measured = []
    for ident, event in sorted(events.items()):
        sid = event["source"]
        unit = sid + "@" + event["day"]
        observed.add(unit)
        observation, lower, first, warnings = emergence(event, now, units)
        if ident in logs:
            worker = logs[ident]
            require(worker.get("reference") not in [p["reference"] for p in event["probes"]],
                    "Independent probe required")
            pipeline, times = clocks(worker, now, lower, first, warnings)
        else:
            warnings.append("no_worker_log")
            pipeline = dict(worker=None, fetched_at=None, indexed_at=None, published_at=None, published_ist=None,
                            fetch_to_index_seconds=None, index_to_publication_seconds=None,
                            visibility_to_publication=None)
            times = (None, None, None)
        if not first:
            warnings.append("visibility_unobserved")
        elif not lower:
            warnings.append("last_absence_unknown")
        health = impact(histories.get(sid), event, lower, first, times, now)
        if health and health["overlaps"]:
            warnings.append("transport_outage_overlap")
        channels = {channel: receipt(message, pin, lower, first, times)
                    for channel, (message, pin) in sorted(messages[ident].items())}
        info = {k: event[k] for k in ("source", "buyer", "day", "tender", "lot", "version",
                                      "evidence", "kind", "priority")}
        measured.append(dict(**info, day_type="weekend" if units[unit]["weekend"] else "weekday",
                             visibility=observation, **pipeline, channels=channels,
                             health=health, warnings=warnings))
    refresh = refresh_windows(v.get("refresh", []), sources, units)
    basis = "independent public display to product publication"
    scope = dict(tenant=tenant, kind=frame["directory"]["kind"], edition=frame["directory"]["edition"],
                 reviewer=v["reviewer"], recorder=stages["recorder"], subscriber=subscriber,
                 start_inclusive=printed(start), end_exclusive=printed(end), local_days="IST +05:30",
                 as_of=printed(now), frame_sha256=selection["frame_sha256"], basis=basis,
                 selected_days=sorted(units), days_without_events=sorted(units.keys() - observed),
                 excluded_sources=selection["exclusions"], reserved_days=selection["holdout"]["count"],
                 sources=[dict(id=sid, route=s["route"], reference=s["reference"], family=s["family"])
                          for sid, s in sorted(sources.items())], n=len(measured),
                 national_rate=None, instant_updates_guaranteed=False, live=False,
                 publication_allowed=False, collection_allowed=False)
    return dict(scope=scope, events=measured, summary=summarize(measured, stages["policy"]), refresh=refresh,
                visibility_sha256=digest(v), stage_timestamps_sha256=digest(stages),
                warnings=["Offline evidence only. Independently check rights, clocks, issuers, probes and receipts.",
                          "Selected days without reported changes have unknown coverage.",
                          "Exact delays alone enter quantiles and the observed breach rate.",
                          "Publisher-days are clustered. These descriptive results cannot establish population rates.",
                          "An acknowledgement alone cannot confirm delivery. A receipt cannot establish a read."])


def replay(panel):
    fields(panel, "visibility stage_timestamps")
    return measure(**panel)
