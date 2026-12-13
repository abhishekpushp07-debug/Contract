"""Fictional publisher-day inputs. These examples make no statements about live portals."""
from datetime import datetime, timedelta

from dispatch import alert_key
from sampling import freeze
from sampling.design import digest
from sampling.examples import design, source
from sources.onboarding import evaluate
from validators.metadata import stamp

DAY = "2026-06-01"
NOW = "2026-07-02T00:00:00Z"


def at(clock, day=DAY):
    return f"{day}T{clock}:00Z"


def event(i=1, sid="canal", date=DAY, kind="amendment", priority="critical"):
    return dict(source=sid, buyer=sid, tender=f"Pier{i}", lot="B", day=date, version=2,
                evidence=f"Order{i}", kind=kind, priority=priority,
                publisher=dict(at=at("09:50", date), reference=f"Issuer{i}"),
                probes=[dict(result=result, at=at(clock, date), reference=f"Probe{i}-{j}")
                        for j, (clock, result) in enumerate([("10:00", "absent"), ("10:15", "present")])])


def log(e, published, **times):
    trace = {k: e[k] for k in ("source", "tender", "lot", "version", "evidence")}
    return dict(trace, reference="Trace-" + e["tender"], worker_offset_seconds=0,
                published_at=published, **times)


def panel(events, logs, **extra):
    ids = sorted({e["source"] for e in events})
    directories = [dict(source(sid), buyers=[sid]) for sid in ids]
    d = design(*directories, days=30, sample=30)
    d["window"] = dict(start="2026-05-31T18:30:00Z", end="2026-06-30T18:30:00Z", holidays=[])
    visibility = dict(frame=freeze(d, 451), seed=451, as_of=NOW, reviewer="North", events=events)
    stages = dict(visibility_sha256=digest(visibility), tenant="demo", subscriber="R5",
                  recorder="South", logs=logs, policy=dict(objective_seconds=900, allowed_breach_bp=100),
                  **extra)
    return dict(visibility=visibility, stage_timestamps=stages)


def intent(e, queued, accepted, delivered=None, channel="email", retry=None):
    sid = e["source"]
    k = alert_key("demo", "R5", channel, e["tender"], e["lot"], queued)
    runs = [dict(at=retry, outcome="unavailable")] if retry else []
    runs.append(dict(at=accepted, outcome="accepted", provider_id="A1"))
    job = dict(subscriber="R5", kind="deadline", tender=e["tender"], lot=e["lot"], at=queued,
               version=e["version"], evidence=e["evidence"], path="/notice/2", expires_at=NOW,
               previous="2026-07-04T07:00:00Z", deadline="2026-07-03T07:00:00Z", runs=runs)
    receipts = [] if not delivered else [dict(key=k, attempt=len(runs), provider_id="A1",
                                             at=delivered, result="delivered")]
    return dict(tenant="demo", source=sid, issuer="Harbour Works", host=sid + ".example",
                channel=channel, access="public", transport="recorder", as_of=NOW,
                subscriptions=[dict(subscriber="R5", consent_at="2026-05-20T14:00:00Z")],
                policy=dict(per_minute=8, retry_seconds=60, max_attempts=3,
                            offset=330, sms_limit=300, advance="normal"),
                jobs=[job], receipts=receipts)


def health():
    route = dict(buyer="canal", tenant="demo", source_id="canal", selector="works",
                 url="https://canal.example/notices")
    link = dict(route, evidence=dict(kind="official", source="Demo list", observed_at=at("03:00")))
    identity = dict(candidates=[dict(route, display_name="Canal board")], links=[link])
    binding = {k: evaluate(identity)["profiles"][0][k] for k in ("source_key", "selector", "url")}
    jobs = [dict(binding, trace_id=f"{i:032x}", feed="amendments", status=status, attempted_at=at(clock))
            for i, (status, clock) in enumerate([("unreachable", "12:00"), (304, "13:00")], 1)]
    return dict(identity=identity, access=dict(binding, retention="summary", reference="Audit1"),
                jobs=jobs, adapter_version="edge-3", normalization_version="cells-2", now=NOW)


def sample(minutes, *, split=None, weekend=0, portals=("canal",)):
    events, logs = [], []
    for i, lag in enumerate(minutes, 1):
        date = "2026-06-06" if i <= weekend else DAY
        e = event(i, portals[(i - 1) % len(portals)], date)
        if split is not None and i > split:
            e.update(kind="notice", priority="ordinary")
        start = at("10:15", date)
        e["probes"] = [dict(at=start, result="transition", reference=f"Signal{i}")]
        events.append(e)
        logs.append(log(e, stamp(datetime.fromisoformat(start) + timedelta(minutes=lag))))
    return panel(events, logs)


def fixture(n):
    e = event()
    worker = log(e, at("10:20"), fetched_at=at("10:16"), indexed_at=at("10:18"))
    extra = {}
    if n in (1, 2, 3, 4, 6):
        pass
    elif n == 5:
        worker = log(e, "2026-06-01T10:14:30Z")
        worker.update(worker_offset_seconds=-90)
    elif n in (7, 8):
        extra["dispatch"] = [intent(e, at("10:20"), at("10:20"))]
    elif n in (9, 10, 11):
        e["probes"][1]["at"] = at("10:07")
        worker = log(e, at("10:12"), fetched_at=at("10:08"), indexed_at=at("10:11"))
        if n in (10, 11):
            extra["dispatch"] = [intent(e, at("10:12"), at("10:14"))]
    elif n == 12:
        return sample([2, 5, 9])
    elif n == 13:
        return sample(range(1, 21))
    elif n == 14:
        return sample([1, 8, 3, 7])
    elif n == 15:
        e.update(probes=[], publisher=dict(date=DAY, reference="Issuer1"))
    elif n == 16:
        start = DAY + "T23:55:00+05:30"
        e.update(probes=[dict(result="transition", at=start, reference="Signal1")])
        worker = log(e, start)
        extra["dispatch"] = [intent(e, at("18:25"), at("18:35"))]
    elif n == 17:
        return sample([11, 12, 14, 1, 2, 3], weekend=3)
    elif n in (18, 22):
        return sample([10, 12, 15, 2, 3, 4, 5], split=3)
    elif n == 19:
        e["publisher"]["at"] = at("09:00")
    elif n == 20:
        e["probes"][0]["at"] = at("11:59")
        e["probes"][1]["at"] = at("13:01")
        e["probes"].insert(1, dict(result="unavailable", at=at("12:30"), reference="Gap"))
        worker = log(e, at("13:06"))
        extra["health"] = [health()]
    elif n == 21:
        e.pop("publisher")
        e["probes"] = [dict(at=at("09:30"), result="transition", reference="Signal1")]
        worker = log(e, at("09:31"), fetched_at=at("09:30"), indexed_at=DAY + "T15:00:00+05:30")
    elif n == 23:
        extra["dispatch"] = [intent(e, at("10:20"), at("10:23"), at("10:24"), retry=at("10:21"))]
    elif n == 24:
        data = panel([e], [worker])
        updates = [dict(at=at(t), reference=f"Tick{i}") for i, t in enumerate(["10:00", "10:08", "10:26"])]
        data["visibility"]["refresh"] = [dict(source="canal", stated_seconds=900, reference="Terms",
                                              updates=updates)]
        data["stage_timestamps"]["visibility_sha256"] = digest(data["visibility"])
        return data
    elif n == 25:
        return sample([5] * 97 + [15, 16, 20])
    elif n == 26:
        return sample([3, 6, 9, 4, 7, 10], portals=("canal", "port", "water"))
    else:
        raise ValueError("Unknown example")
    return panel([e], [worker], **extra)
