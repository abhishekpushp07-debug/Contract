"""Small synthetic event sequences. Expand test samples only in memory."""
from copy import deepcopy
from datetime import timedelta

from validators.metadata import stamp, utc


def at(seconds):
    return stamp(utc("2026-06-01T10:00:00Z") + timedelta(seconds=seconds))


def job(tenant="east", **options):
    return dict(dict(source=dict(buyer="port", source_id="press", tenant=tenant),
                     file="notice-12", mime="text/html", last_good="revision-1"), **options)


def start(second, key="J"):
    return dict(op="start", at=at(second), job=key)


def finish(second, reply, attempt=1, key="J", **extra):
    return dict(op="finish", at=at(second), job=key, attempt=attempt, reply=reply, **extra)


def ok():
    return dict(status=200, sample_id="notice")


SAMPLES = {
    "notice": "<html><p>Notice 12 revised</p></html>",
    "stalled": "<html><p>Notice",
    "cut": "%PDF-1.7\nNotice",
    "malformed": "<broken notice",
    "diagnostic": "session=synthetic-marker",
    "sheet": "<Workbook>",
}


def expand(recipe):
    panel = deepcopy(recipe)
    for step in panel["steps"]:
        reply = step.get("reply", {})
        if "sample_id" in reply:
            reply["body"] = SAMPLES[reply.pop("sample_id")]
            reply.setdefault("size", len(reply["body"].encode()))
    return panel


def _classification(n, panel):
    steps, spec = panel["steps"], panel["jobs"]["J"]
    reply = {
        1: dict(error="connect_timeout"),
        2: dict(error="read_timeout", sample_id="stalled", size=48),
        3: dict(error="interrupted", sample_id="cut", size=512),
        4: dict(status=429),
        5: dict(status=429, retry_after="120"),
        6: dict(status=429, retry_after="Mon, 01 Jun 2026 10:05:00 GMT"),
        7: dict(status=429, retry_after="5"),
        8: dict(status=503),
        9: dict(status=404, removed=True),
        10: dict(status=403, expired=True),
        11: dict(status=403),
        12: dict(status=200, sample_id="malformed"),
    }[n]
    if n == 3:
        spec.update(file="drawing-8", mime="application/pdf")
    if n == 8:
        panel["maintenance"] = [dict(start=at(1), end=at(300), evidence="hours-6")]
    if n in (10, 11):
        spec.update(stable_entry="https://port.example/notices", entry_permitted=n == 10)
    steps.extend([start(0), finish(1 if n == 8 else 0, reply)])
    if n == 6:
        steps[-1]["processed_at"] = at(360)
    if n in (5, 7, 8):
        due = {5: 120, 7: 30, 8: 300}[n]
        steps.extend([start(due - 1), start(due)])
    if n in (9, 10, 11, 12):
        steps.append(start(300))


def _exhausted(n, panel):
    steps, spec = panel["steps"], panel["jobs"]["J"]
    if n == 21:
        spec.update(file="boq-8", mime="application/vnd.ms-excel")
    for i in range(3):
        reply = dict(error="connect_timeout") if n != 21 else dict(error="interrupted", sample_id="sheet")
        steps.extend([start(30*i), finish(30*i, reply, i+1)])
    steps.append(start(90))
    if n == 26:
        steps.extend([dict(op="resubmit", at=at(91), job="J", previous=3,
                           author="operator-2", approval="approval-6"),
                      start(120), finish(120, ok(), 4)])


def _circuits(n, panel):
    steps, jobs = panel["steps"], panel["jobs"]
    panel["policy"]["threshold"] = 2
    jobs.update(K=job(), L=job("west"))
    scope = "tenant" if n == 17 else "host"
    steps.extend([start(0), start(0, "K"), finish(0, dict(status=503, scope=scope)),
                  finish(0, dict(status=503, scope=scope), key="K")])
    if n in (16, 17):
        jobs["M"] = job()
        steps.extend([start(1, "M"), start(1, "L")])
    else:
        jobs.update({f"R{i}": job() for i in range(7)})
        steps.extend(start(60, key) for key in jobs)
        if n == 19:
            steps.extend([finish(61, ok(), 2), start(61, "L")])


def _recovery(panel):
    panel["policy"].update(threshold=1, per_minute=2)
    panel["jobs"].update(K=job(), L=job("west"), M=job())
    panel["steps"].extend([
        start(0), finish(0, dict(status=429, retry_after="600")), start(1, "K"), start(599),
        start(600), finish(600, dict(status=503, retry_after="120"), 2),
        start(601, "L"), start(719), start(720), finish(720, ok(), 3),
        start(720, "K"), finish(720, ok(), key="K"), start(720, "L"), start(779, "M"),
        start(780, "L"), finish(780, ok(), key="L"), start(780, "M"), finish(780, ok(), key="M")
    ])


def fixture(n):
    steps, jobs = [], {"J": job()}
    panel = dict(host="port.example", jobs=jobs, seed="day", steps=steps,
                 policy=dict(jitter_seconds=0, minimum_seconds=30))
    if 1 <= n <= 12:
        _classification(n, panel)
    elif n in (13, 21, 26):
        _exhausted(n, panel)
    elif n == 14:
        panel["policy"]["elapsed_seconds"] = 60
        steps.extend([start(0), finish(0, dict(status=429, retry_after="300")), start(1)])
    elif n == 15:
        panel["policy"].update(threshold=20, jitter_seconds=30)
        jobs.clear()
        jobs.update({f"W{i}": job(owner=f"worker-{i}") for i in range(10)})
        steps.extend(start(0, key) for key in jobs)
        steps.extend(finish(0, dict(error="read_timeout"), key=key, processed_at=at(600)) for key in jobs)
    elif n in (16, 17, 18, 19):
        _circuits(n, panel)
    elif n == 20:
        steps.extend([start(0), finish(0, dict(status=429, retry_after="120")),
                      dict(op="restart", at=at(60)), start(119), start(120)])
    elif n == 22:
        jobs["J"]["owner"] = "parent"
        steps.extend([start(0), finish(0, dict(error="connect_timeout"), handlers=["child", "parent"])])
    elif n == 23:
        steps.extend([start(0), finish(0, dict(status=503, sample_id="diagnostic"))])
    elif n == 24:
        _recovery(panel)
    elif n == 25:
        jobs.clear()
        for i in range(10):
            key = f"B{i}"
            jobs[key] = job()
            reply = dict(error="interrupted") if i % 3 == 1 else ok()
            steps.extend([start(0, key), finish(0, reply, key=key)])
        for key in ("B1", "B4", "B7"):
            steps.extend([start(30, key), finish(30, ok(), 2, key)])
    else:
        raise ValueError("Unknown retry case")
    return panel
