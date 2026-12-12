"""Offline event simulation for one shared host budget."""
from collections import defaultdict, deque
from datetime import UTC, datetime
from hashlib import sha256
from heapq import heappop, heappush

from policy.model import fields, require, rows

from .core import MINUTE, clock, code, count, stamp
from .measure import peak_hour
from .plan import channel


HOUR = 60 * MINUTE
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _jitter(jobs, bound):
    """Resolve hash collisions within each simultaneous group by probing free slots."""
    groups = defaultdict(list)
    for key, job in jobs.items():
        groups[stamp(clock(job["due_at"]))].append(key)
    offsets = {}
    for due, keys in groups.items():
        used = set()
        for key in sorted(keys):
            seed = sha256(f"{key}/{due}".encode()).digest()
            offset = int.from_bytes(seed[:8], "big") % (bound + 1)
            if len(used) == bound + 1:
                used.clear()
            while offset in used:
                offset = (offset + 1) % (bound + 1)
            used.add(offset)
            offsets[key] = offset
    return offsets


def _workers(jobs, restart):
    fields(restart, "at spread_minutes")
    at = clock(restart["at"])
    bound = count(restart["spread_minutes"])
    workers = sorted({code(job.get("worker")) for job in jobs.values()})
    require(len(workers) <= bound + 1, "Need a separate start slot for each worker")
    return {key: at + i * bound // max(len(workers) - 1, 1) * MINUTE for i, key in enumerate(workers)}


def _windows(args):
    windows = []
    for period in rows(args.get("maintenance", []), "maintenance"):
        fields(period, "start end")
        start, end = clock(period["start"]), clock(period["end"])
        require(start < end, "Invalid maintenance period")
        windows.append((start, end))
    return deque(sorted(windows))


def _eligible(now, history, cap, windows):
    if len(history) >= cap:
        now = max(now, history[-cap] + HOUR)
    while windows and windows[0][0] <= now:
        now = max(now, windows.popleft()[1])
    return now


def dispatch(args):
    return _schedule(args, _eligible)


def _schedule(args, eligible):
    fields(args, "host hourly_cap jobs", "previous_starts maintenance jitter_minutes restart")
    host = code(args["host"])
    cap = count(args["hourly_cap"])
    jobs = {}
    due = {}
    for job in rows(args["jobs"], "jobs"):
        fields(job, "id channel due_at", "priority worker")
        key = code(job["id"])
        require(key not in jobs, "Duplicate job")
        channel(job["channel"])
        count(job.get("priority", 0))
        if "worker" in job:
            code(job["worker"])
        jobs[key] = job
        due[key] = clock(job["due_at"])
    require(jobs, "Need at least one job")
    history = sorted(clock(t) for t in rows(args.get("previous_starts", []), "previous_starts"))
    require(not history or history[-1] <= min(due.values()), "History overlaps new work")
    require(peak_hour(history) <= cap, "History exceeds the host budget")
    windows = _windows(args)
    offsets = _jitter(jobs, count(args.get("jitter_minutes", 0)))
    workers = _workers(jobs, args["restart"]) if "restart" in args else {}

    future = []
    for key, job in jobs.items():
        ready = due[key] + offsets[key] * MINUTE
        if workers:
            ready = max(ready, workers[job["worker"]])
        future.append((ready, key))
    future.sort()
    starts, waiting = [], []
    started_workers = set()
    last_first = None
    now = future[0][0]
    while cap and (waiting or future):
        if not waiting:
            now = max(now, future[0][0])
        now = eligible(now, history, cap, windows)
        while future and future[0][0] <= now:
            ready, key = heappop(future)
            # Each point buys one hour of waiting. Older work can overtake new arrivals.
            rank = (ready - EPOCH) // MINUTE - 60 * jobs[key].get("priority", 0)
            heappush(waiting, (rank, ready, key))
        _, _, key = heappop(waiting)
        if workers and jobs[key]["worker"] not in started_workers:
            # Maintenance or a full host window may reunite staggered workers.
            if last_first == now:
                heappush(future, (now + MINUTE, key))
                continue
            started_workers.add(jobs[key]["worker"])
            last_first = now
        starts.append(dict(id=key, channel=jobs[key]["channel"], due_at=stamp(due[key]),
                           start=stamp(now), queue_minutes=(now - due[key]) // MINUTE))
        history.append(now)

    result = dict(host=host, hourly_cap=cap, peak_hourly=peak_hour(history), starts=starts,
                  blocked=[] if cap else sorted(jobs),
                  max_queue_minutes=max((s["queue_minutes"] for s in starts), default=None))
    if "jitter_minutes" in args:
        result["offsets_minutes"] = offsets
    if workers:
        result["worker_ready"] = {key: stamp(t) for key, t in workers.items()}
    return result


def headroom(args):
    fields(args, "interval_minutes capacity demand")
    minutes = count(args["interval_minutes"], 1)
    capacity = count(args["capacity"])
    demand = [count(x) for x in rows(args["demand"], "demand")]
    require(demand, "Supply observed demand for at least one interval")
    peak = max(demand)
    return dict(interval_minutes=minutes, capacity=capacity, peak=peak, headroom=capacity - peak)


def expand(workload, factor):
    jobs = list(workload["jobs"])
    amendments = [job for job in jobs if job["channel"] == "amendment"]
    require(amendments and len(amendments) * (factor - 1) + len(jobs) <= 100_000,
            "Choose a bounded amendment scenario")
    for repeat in range(2, factor + 1):
        jobs.extend(dict(job, id=f"{job['id']}.{repeat}") for job in amendments)
    return dict(workload, jobs=jobs)


def volume(args):
    fields(args, "workload factor")
    base = dispatch(args["workload"])
    factor = count(args["factor"], 2)
    stressed = dispatch(expand(args["workload"], factor))
    return dict(factor=factor, baseline=base, scenario=stressed)
