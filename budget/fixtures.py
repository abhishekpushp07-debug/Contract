"""Synthetic host policies, requests and worker schedules. No live addresses."""
from copy import deepcopy

HOST = "docs.example"
MIRROR = "relay.example"
EPOCH_US = 1_775_001_600_000_000  # 2026-04-01 00:00:00 UTC


def _source(label):
    return dict(per_minute=200, tenants={
        name: dict(buyer="harbour", evidence=f"permit-{label}-{name}", hosts=[HOST], per_minute=200)
        for name in ("north", "south")
    })


def fixture(n):
    hosts = {HOST: dict(per_minute=200, concurrent=200)}
    limits = hosts[HOST]
    source = _source("port")
    north = source["tenants"]["north"]
    south = source["tenants"]["south"]
    plan = dict(hosts=hosts, sources=dict(port=source, roads=_source("roads")))
    steps = []

    def send(i, *, worker="reader", at=0, op="admit", seconds=None, **kw):
        job = dict(dict(id=f"r{i}", buyer="harbour", source_id="port", tenant="north",
                        kind="listing", url="https://docs.example/list"), **kw)
        step = dict(op=op, at=at, worker=worker, job=job)
        if seconds is not None:
            step["seconds"] = seconds
        steps.append(step)

    def finish(i, *, at=0, actual_bytes=0, **kw):
        steps.append(dict(op="finish", at=at, id=f"r{i}", actual_bytes=actual_bytes, **kw))

    def repeat(count, **kw):
        for i in range(count):
            send(i, **kw)

    if n == 1:
        limits["per_minute"] = 12
        for i in range(14):
            send(i, worker="files" if i % 2 else "pages", source_id="roads" if i % 2 else "port")
    elif n == 2:
        limits["concurrent"] = 2
        repeat(3, kind="file")
    elif n == 3:
        limits["per_minute"] = 12
        source["per_minute"] = 6
        repeat(7)
        send(7, source_id="roads")
    elif n == 4:
        north["per_minute"] = south["per_minute"] = 2
        repeat(3)
        for i in range(3, 6):
            send(i, tenant="south")
    elif n == 5:
        limits["bytes_per_day"] = 4_000_000
        send(0, kind="file", max_bytes=5_000_000)
    elif n == 6:
        limits["maintenance"] = dict(utc_minute=0, duration_minutes=30, evidence="publisher-hours")
        send(0)
        send(0, at=1800)
    elif n == 7:
        limits.update(per_minute=4, classes=dict(listing=2, file=2))
        repeat(3, kind="file")
        send(3)
        send(4)
    elif n == 8:
        limits.update(per_minute=6, amendment_reserve=2)
        repeat(5)
        send(5, kind="amendment")
        send(6, kind="amendment")
    elif n == 9:
        limits["burst"] = 4
        send(0)
        finish(0)
        for i in range(1, 7):
            send(i, at=7200)
    elif n in (10, 11):
        limits["per_minute"] = 1 if n == 10 else 2
        if n == 11:
            send(0)
        send(1, op="race")
        steps[-1]["workers"] = 2 if n == 10 else 8
    elif n == 12:
        limits["per_minute"] = 1
        send(0, op="reserve", seconds=5)
        send(1, worker="next", at=4)
        send(1, worker="next", at=5)
    elif n == 13:
        limits["concurrent"] = 1
        send(0, op="reserve", seconds=20)
        steps.append(dict(op="start", id="r0", at=1))
        send(1, at=2, worker="next")
        finish(0, at=3)
        send(1, at=3, worker="next")
    elif n == 14:
        limits["per_minute"] = 4
        repeat(5, via="browser", navigation="visit-8")
    elif n == 15:
        hosts[MIRROR] = dict(per_minute=3, concurrent=3)
        north["hosts"].append(MIRROR)
        limits["per_minute"] = 3
        send(0)
        finish(0, outcome="redirect")
        send(1, via="redirect", previous="r0", url="https://relay.example/start")
        finish(1, outcome="redirect")
        send(2, via="redirect", previous="r1", url="https://docs.example/landing")
    elif n == 16:
        limits["per_minute"] = 2
        send(0)
        finish(0, outcome="transient")
        send(1, via="retry", previous="r0", at=2)
    elif n == 17:
        limits["bytes_per_day"] = 4_000_000
        send(0, kind="file", max_bytes=4_000_000)
        finish(0, at=7, actual_bytes=3_000_000)
        send(1, at=8, kind="file", max_bytes=1_000_000)
    elif n == 18:
        limits["concurrent"] = 1
        send(0, kind="file", worker="docs")
        send(1, kind="file", worker="attachments", tenant="south", source_id="roads")
    elif n == 19:
        limits.update(per_minute=20, paths={"/list": 3})
        repeat(4)
        send(4, url="https://docs.example/detail")
    elif n == 20:
        send(0)
        finish(0, outcome="transient", retry_after=60)
        send(1, at=59, source_id="roads")
        send(1, at=60, source_id="roads")
    elif n == 21:
        limits["per_day"] = 1
        send(0)
        send(1, at=3600)
    elif n == 22:
        limits["per_minute"] = 50
        repeat(100)
    elif n == 23:
        limits["per_minute"] = 1
        send(0)
        send(1, kind="amendment", urgent=True)
    elif n == 24:
        north["per_minute"] = 3
        send(0, op="race")
        steps[-1]["workers"] = 5
    elif n == 25:
        limits["concurrent"] = 1
        send(0)
        send(1, kind="archive", due_us=EPOCH_US - 36 * 3600 * 1_000_000)
        send(2, kind="archive", due_us=EPOCH_US - 3600 * 1_000_000)
    elif n == 26:
        limits["per_minute"] = 4
        steps.append(dict(op="override", at=0, host=HOST, per_minute=1, seconds=30,
                          actor="duty-lead", reason="slowdown"))
        send(0)
        send(1, at=29)
        send(1, at=30)
        steps.append(dict(op="history", at=30, host=HOST))
    else:
        raise ValueError("Unknown example")
    return deepcopy(dict(plan=plan, epoch_us=EPOCH_US, steps=steps))
