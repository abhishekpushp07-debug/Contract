"""Independent, field-level expectations with a different operational fault per journal."""
from copy import deepcopy
from hashlib import sha256
import json

from budget.model import encode

from .engine import claim_next
from .fixtures import fixture


FACTS = {
    1: {"events.1.job": "revision", "events.1.lane": "metadata", "workloads.ocr.queued": 100},
    2: {"active.io": 2, "events.3.blocked.host_busy": 1, "jobs.c.state": "queued"},
    3: {"events.4.job": "index", "active.cpu": 2, "events.3.blocked.cpu_full": 1, "active.metadata": 1},
    4: {"active.cpu": 0, "active.io": 8, "events.9.blocked.io_full": 92, "workloads.discovery.queued": 92},
    5: {"active.cpu": 3, "jobs.scan3.state": "queued", "events.4.blocked.tenant_budget": 1},
    6: {"oldest_seconds": 780, "workloads.discovery.oldest_seconds": 780, "amendment_lag_seconds": None},
    7: {"events.1.source": "A", "events.2.source": "B", "jobs.small.state": "leased"},
    8: {"events.2.job": "revision", "jobs.old.state": "queued", "jobs.routine.state": "queued"},
    9: {"jobs.index.lease.worker": "reader", "events.2.status": "renewed",
        "events.1.expires": "2026-12-01T09:00:15Z", "jobs.index.lease.expires": "2026-12-01T09:00:25Z",
        "events.3.status": "idle"},
    10: {"events.2.attempt": 2, "events.3.status": "idle", "events.4.status": "rejected",
         "events.5.status": "completed", "commits": [{"at": "2026-12-01T09:00:17Z", "source": "A",
                                                     "job": "index", "attempt": 2, "reference": "receipt-index"}]},
    11: {"jobs.rev7.state": "obsolete", "jobs.rev8.state": "completed", "commits.0.job": "rev8"},
    12: {"jobs.scan.state": "queued", "jobs.scan.reason": "timeout", "jobs.scan.lease": None,
         "events.1.wall": "2026-12-01T09:00:30Z"},
    13: {"jobs.scan.state": "quarantine", "jobs.scan.attempt": 2,
         "dead_letters.0.reason": "invalid_format", "events.5.status": "idle"},
    14: {"dead_letters.0.reason": "parser_error", "dead_letters.0.sample": "sample-bad",
         "dead_letters.0.source": "A", "jobs.bad.state": "quarantine"},
    15: {"flow.backlog": 10, "active.io": 0, "workloads.download.queued": 10},
    16: {"sources.A.cursor": 3, "sources.B.cursor": 0, "jobs.page4.reference": None, "flow.completed": 3},
    17: {"commits": [], "jobs.part.lease": None, "jobs.part.state": "queued",
         "events.2.reason": "incomplete", "events.3.reason": "shutdown"},
    18: {"flow.slope_per_minute": 10.0, "flow.initial": 100, "flow.backlog": 150, "flow.seconds": 300},
    19: {"refused": [{"job": "extra", "source": "A", "kind": "archive", "reason": "admission"}],
         "events.0.admitted": 1000, "events.2.job": "critical"},
    20: {"archive_starts_minute": 20, "events.44.blocked.archive_rate": 1, "events.46.job": "live",
         "workloads.discovery.status": "on_time", "active.files": 0, "active.metadata": 1},
    21: {"amendment_lag_seconds": 420, "workloads.amendment.oldest_seconds": 420,
         "workloads.ocr.oldest_seconds": 0},
    22: {"jobs.index.reference": "verified", "events.3.attempt": 2, "events.4.status": "completed",
         "events.6.status": "rejected", "events.6.reason": "lease_lost", "flow.completed": 1},
    23: {"workloads.discovery.status": "degraded", "workloads.discovery.suspect": ["reader"],
         "jobs.index.state": "leased"},
    24: {"events.4.job": "collect", "events.4.source": "B", "events.2.blocked.tenant_budget": 999,
         "active.cpu": 1, "active.metadata": 1, "workloads.preview.queued": 999},
    25: {"flow.drain_minutes": 10.0, "flow.backlog": 300, "flow.arrivals": 10,
         "flow.departures": 40, "flow.net_drain_per_minute": 30.0},
    26: {"workloads.ocr.status": "degraded", "workloads.discovery.status": "on_time",
         "workloads.ocr.oldest_seconds": 302},
}


# Fault, first field or invariant required to reject it, erroneous replacement.
FAULTS = {
    1: ("Blocked the correction behind the scans", "events.1.job", None),
    2: ("Ran a third request on the same host", "active.io", 3),
    3: ("Halted discovery on CPU saturation", "events.4.job", None),
    4: ("Charged all waiting connections to CPU workers", "active.cpu", 100),
    5: ("Let the fourth recognition worker run", "active.cpu", 4),
    6: ("Measured age from the future correction", "oldest_seconds", -120),
    7: ("Repeatedly served the busy district ahead of B", "events.2.source", "A"),
    8: ("Selected the oldest archive job first", "events.2.job", "old"),
    9: ("Assigned the renewed lease to a second owner", "jobs.index.lease.worker", "second"),
    10: ("Accepted commits from both lease generations", "events.4.status", None),
    11: ("Committed the superseded revision last", "jobs.rev7.state", "completed"),
    12: ("Left an overdue task permanently leased", "jobs.scan.state", "leased"),
    13: ("Scheduled an additional automatic attempt after exhaustion", "jobs.scan.state", "queued"),
    14: ("Deleted the failed job without a dead letter", "dead_letters.0.reason", None),
    15: ("Retried all failures immediately", "retry_spread", None),
    16: ("Advanced the cursor to the failed page", "sources.A.cursor", 4),
    17: ("Committed the partial download on shutdown", "commits", [{"job": "part", "reference": "partial"}]),
    18: ("Reported a flat backlog during growth", "flow.slope_per_minute", 0.0),
    19: ("Refused the critical check instead of the extra archive job", "refused",
         [{"job": "critical", "source": "A", "kind": "amendment", "reason": "admission"}]),
    20: ("Filled all IO workers with backfills and blocked discovery", "events.46.job", None),
    21: ("Kept only a queue-wide average", "amendment_lag_seconds", None),
    22: ("Overwrote a validated result with a stale commit", "jobs.index.reference", "stale"),
    23: ("Reported healthy discovery after missed heartbeats", "workloads.discovery.status", "on_time"),
    24: ("Let preview traffic stall collection for the other tenant", "events.4.job", None),
    25: ("Forecast from completions alone, omitting arrivals", "flow.drain_minutes", 7.5),
    26: ("Replaced workload observations with a single green status", "workloads.ocr.status", None),
}


def read(row, path):
    for part in path.split("."):
        row = row[int(part)] if isinstance(row, list) else row[part]
    return row


def verify(n, decision):
    for path, value in FACTS[n].items():
        try:
            actual = read(decision, path)
        except (KeyError, IndexError, TypeError):
            raise AssertionError(path) from None
        if encode(actual) != encode(value):
            raise AssertionError(path)
    if n in (10, 22):
        events = decision["events"]
        if events[1]["token"] == events[2 if n == 10 else 3]["token"]:
            raise AssertionError("reused_token")
    if n == 15:
        due = [job["due"] for job in decision["jobs"].values()]
        if (len(due) != 10 or len(set(due)) < 2 or min(due) < "2026-12-01T09:00:31Z"
                or max(due) > "2026-12-01T09:00:46Z"):
            raise AssertionError("retry_spread")


def corrupt(n, baseline):
    damaged = deepcopy(baseline)
    _, path, value = FAULTS[n]
    if n in (1, 3, 24):
        index = 1 if n == 1 else 4
        job = damaged["events"][index]["job"]
        damaged["jobs"][job].update(state="queued", lease=None)
        damaged["events"][index].update(job=None, status="idle")
        damaged["active"].update(metadata=0, io=0)
    elif n in (2, 5):
        ident, lane = ("c", "io") if n == 2 else ("scan3", "cpu")
        damaged["active"][lane] += 1
        damaged["jobs"][ident]["state"] = "leased"
        damaged["events"][-1].update(status="leased", job=ident, blocked={})
    elif n == 7:
        damaged["events"][2].update(source="A", job="busy1")
        damaged["jobs"]["small"].update(state="queued", lease=None)
    elif n == 8:
        damaged["events"][2].update(job="old", kind="archive", lane="files")
        damaged["jobs"]["old"]["state"] = "leased"
        damaged["jobs"]["revision"].update(state="queued", lease=None)
    elif n == 9:
        damaged["jobs"]["index"]["lease"]["worker"] = "second"
        damaged["events"][3].update(job="index", status="leased")
    elif n == 10:
        damaged["events"][4]["status"] = "completed"
        damaged["commits"].append(dict(damaged["commits"][0], attempt=1))
    elif n == 11:
        damaged["jobs"]["rev7"]["state"] = "completed"
        damaged["commits"].append(dict(damaged["commits"][0], job="rev7", reference="receipt-rev7"))
    elif n == 14:
        del damaged["jobs"]["bad"]
        damaged["dead_letters"].clear()
    elif n == 15:
        for job in damaged["jobs"].values():
            job["due"] = "2026-12-01T09:00:01Z"
    elif n == 19:
        damaged["refused"] = deepcopy(value)
        damaged["events"][2].update(job="extra", kind="archive", lane="files")
    elif n == 20:
        damaged["active"].update(io=8, files=8, metadata=0)
        damaged["events"][46].update(job=None, status="idle")
    elif n == 21:
        del damaged["amendment_lag_seconds"]
        damaged["average_wait_seconds"] = 20
    elif n == 26:
        damaged["workloads"] = {"status": "on_time"}
    else:
        parent, _, field = path.rpartition(".")
        (read(damaged, parent) if parent else damaged)[field] = value
    return damaged


def prove(n):
    panel = fixture(n)
    raw = encode(panel).encode()
    decision = claim_next(panel)
    verify(n, decision)
    replay = claim_next(json.loads(raw))
    if encode(replay) != encode(decision) or raw != encode(panel).encode():
        raise AssertionError("Unstable queue replay")
    fault, path, _ = FAULTS[n]
    try:
        verify(n, corrupt(n, decision))
    except AssertionError as mismatch:
        if mismatch.args != (path,):
            raise
    else:
        raise AssertionError("Missed negative control")
    expected = dict(FACTS[n])
    if n in (10, 22):
        expected["distinct_tokens"] = True
    if n == 15:
        expected["distinct_delays"] = "at least two values within 30 to 45 seconds"
    return dict(kind="synthetic", case=f"P081.{n:02}", pocket=f"C081.{n - (n > 9):02}",
                input_sha256=sha256(raw).hexdigest(), fixture=panel, expected=expected,
                decision=decision, replay="pass", result="pass", mutation_detected=f"{fault} ({path})")
