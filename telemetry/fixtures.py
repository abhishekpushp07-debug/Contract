"""Small synthetic source histories. Generate bulky fetch logs in memory only."""
from copy import deepcopy
from datetime import datetime, timedelta
from hashlib import sha256

from sources.onboarding import evaluate

DAY = "2026-03-14"
URL = "https://canal.example/register"


def at(clock, day=DAY):
    return f"{day}T{clock}:00Z"


def panel(source="A", tenant="west", selector="works", url=URL):
    route = dict(buyer="canal", source_id=source, tenant=tenant, selector=selector, url=url)
    citation = dict(kind="official", source="Fictional works directory", observed_at=at("00:00"))
    identity = dict(candidates=[dict(route, display_name="Canal projects")],
                    links=[dict(route, evidence=citation)])
    key = evaluate(identity)["profiles"][0]["source_key"]
    return dict(identity=identity, adapter_version="R2", normalization_version="cells-2",
                access=dict(source_key=key, selector=selector, url=url, retention="summary",
                            reference="local-drill"), now=at("12:00"), jobs=[])


def scope(data):
    return {k: data["access"][k] for k in ("source_key", "selector", "url")}


def job(data, clock, number, status=200, result="parsed", size=8, feed="listing",
        observed=None, **extra):
    stamp = at(clock)
    record = dict(scope(data), trace_id=f"{number:032x}", status=status, attempted_at=stamp,
                  feed=feed, **extra)
    if status == 200:
        digest = sha256(f"sample-{number}-{result}-{size}".encode()).hexdigest()
        record["response"] = dict(sha256=digest, result=result, observed_at=observed or stamp,
                                  fetched_at=stamp, processed_at=stamp)
        if result in ("parsed", "confirmed_empty"):
            record["response"]["rows"] = size
    return record


def _minutes(start, length):
    base = datetime.strptime(start, "%H:%M")
    for index in range(length):
        yield index + 1, (base + timedelta(minutes=index)).strftime("%H:%M")


def fixture(n):
    data = panel(selector="changes" if n == 12 else "works")
    jobs = data["jobs"]
    ops = scope(data)
    if n == 1:
        jobs.extend([job(data, "10:00", 1, 429), job(data, "10:02", 2, result="exception")])
    elif n == 2:
        for i, clock in _minutes("09:00", 10):
            jobs.append(job(data, clock, i, result="exception" if i == 6 else "parsed"))
    elif n == 3:
        ops["baseline_rows"] = 30
        jobs.append(job(data, "11:00", 1, size=1))
    elif n == 4:
        for i, clock in _minutes("09:00", 4):
            jobs.append(job(data, clock, i, result="empty_render"))
    elif n in (5, 22):
        holidays = {}
        if n == 22:
            data["now"] = at("12:00", "2026-03-16")
            holidays = {"2026-03-16": 0}
        ops["activity"] = dict(weekday_counts=dict(mon=8, tue=5, wed=6, thu=5, fri=9, sat=0, sun=0),
                               holidays=holidays, notices=0, reference="calendar-26")
    elif n == 6:
        jobs.extend([job(data, "11:15", 1, observed=at("11:12")), job(data, "11:53", 2, "timeout")])
    elif n == 7:
        jobs.append(job(data, "09:02", 1, observed=at("08:57"), indexed_at=at("09:05")))
    elif n == 8:
        jobs.append(job(data, "10:09", 1, feed="amendments",
                        visible_at=at("10:04"), delivered_at=at("10:16")))
    elif n == 9:
        ops["documents"] = [dict(reference=f"file-{i}", kind="boq" if i < 3 else "other",
                                 result="missing" if i < 3 else "gated") for i in range(5)]
    elif n == 10:
        for i, clock in _minutes("10:00", 20):
            jobs.append(job(data, clock, i, 403 if i % 5 == 0 else 200))
    elif n == 11:
        for i, clock in _minutes("09:00", 2):
            jobs.append(job(data, clock, i, result="login_page"))
    elif n == 12:
        jobs.append(job(data, "10:00", 1, result="template_changed", feed="amendments"))
    elif n == 13:
        jobs.append(job(data, "10:00", 1, result="exception"))
    elif n == 14:
        jobs.append(job(data, "10:00", 1))
        data["synthetic_ids"] = dict(prefix="NOTICE-", first=1, count=100_000)
    elif n == 15:
        jobs.append(job(data, "10:00", 1))
        data["synthetic_headers"] = ["Cookie", "Authorization"]
    elif n == 16:
        for i, clock in _minutes("08:00", 101):
            jobs.append(job(data, clock, i, result="exception" if i == 101 else "parsed"))
    elif n == 17:
        jobs.append(job(data, "10:00", 17, indexed_at=at("10:05")))
    elif n == 18:
        jobs.extend([job(data, "03:15", 1, 503), job(data, "03:45", 2)])
    elif n in (19, 20):
        ops["route"] = dict(feed="listing", max_silence_seconds=1200, monitoring_since=at("00:00"),
                            on_call="notices-primary")
        if n == 19:
            jobs.append(job(data, "09:00", 1))
        else:
            data["now"] = at("01:30")
            ops["route"]["maintenance"] = dict(start=at("01:00"), end=at("02:00"),
                                               approved=True, reference="change-103")
    elif n == 21:
        ops["heartbeat"] = dict(last_at=None, max_gap_seconds=300, tasks_before=18, tasks_now=18)
    elif n == 23:
        jobs.extend([job(data, "11:00", 1), job(data, "11:30", 2, result="unreadable")])
    elif n == 24:
        ops["cards"] = ["stale"] * 60 + ["fresh"] * 440
    elif n == 25:
        ops["eligible_rows"] = None
        jobs.append(job(data, "10:20", 1, result="incomplete"))
    elif n == 26:
        ops["incident"] = dict(opened_at=at("11:08"), acknowledged_at=None, urgent=True,
                               threshold_seconds=900, sent_at=at("11:09"))
    else:
        raise ValueError("Unknown example")
    if ops != scope(data):
        data["operations"] = ops
    return data


def expand(example):
    data = deepcopy(example)
    if "synthetic_ids" in data:
        recipe = data.pop("synthetic_ids")
        if recipe != dict(prefix="NOTICE-", first=1, count=100_000):
            raise ValueError("Unsupported synthetic log")
        data["fetch_log"] = [recipe["prefix"] + str(i) for i in
                             range(recipe["first"], recipe["first"] + recipe["count"])]
    if "synthetic_headers" in data:
        labels = data.pop("synthetic_headers")
        if labels != ["Cookie", "Authorization"]:
            raise ValueError("Unsupported synthetic headers")
        data["jobs"][0]["headers"] = {key: "dummy-" + str(i) for i, key in enumerate(labels)}
    return data
