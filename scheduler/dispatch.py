"""Candidate selection and telemetry from admitted work and charged starts."""
from collections import Counter

from policy.model import require
from .model import LANES, age, permitted


def counts(jobs):
    totals = Counter(j["state"] for j in jobs)
    return dict(admitted=len(jobs), completed=totals["completed"],
                backlog=totals["queued"] + totals["leased"])


def throughput(queue):
    now, base = queue.now, queue.sample
    latest = counts(queue.jobs.values())
    result = dict(**latest, slope_per_minute=None, net_drain_per_minute=None, drain_minutes=None)
    if base and (elapsed := age(now, base["at"])) > 0:
        arrivals = latest["admitted"] - base["admitted"]
        completed = latest["completed"] - base["completed"]
        change = latest["backlog"] - base["backlog"]
        result.update(seconds=elapsed, initial=base["backlog"], arrivals=arrivals,
                      departures=completed, other_removals=arrivals - completed - change,
                      slope_per_minute=change * 60 / elapsed,
                      net_drain_per_minute=(completed - arrivals) * 60 / elapsed)
        if completed > arrivals and result["other_removals"] == 0:
            result["drain_minutes"] = latest["backlog"] * elapsed / ((completed - arrivals) * 60)
    return result


def eligible(queue, job):
    profile = queue.profiles[job["source"]]
    return (job["state"] == "queued" and job["due"] <= queue.now < job["before"]
            and permitted(profile, job["kind"], queue.now)
            and job.get("page", profile["cursor"] + 1) == profile["cursor"] + 1)


def suspect(queue, lease):
    return age(queue.now, lease["heartbeat"]) >= 2 * queue.limits["heartbeat_seconds"]


def health(queue):
    by_kind = {k: dict(queued=0, active=0, completed=0, failures=0, oldest_seconds=None,
                       suspect=[], late=0, unverified=0) for k in LANES}
    for job in queue.jobs.values():
        row = by_kind[job["kind"]]
        state = job["state"]
        if state == "queued":
            row["queued"] += 1
            if eligible(queue, job):
                wait = age(queue.now, job["due"])
                row["oldest_seconds"] = max(wait, row["oldest_seconds"] or 0)
            if job["due"] <= queue.now and age(queue.now, job["due"]) > queue.limits["lag_seconds"]:
                row["late"] += 1
            if job["attempt"]:
                row["failures"] += 1
        elif state == "leased":
            row["active"] += 1
            lease = job["lease"]
            if suspect(queue, lease):
                row["suspect"].append(lease["worker"])
            if age(lease["started"], job["due"]) > queue.limits["lag_seconds"]:
                row["late"] += 1
        elif state == "completed":
            row["completed"] += 1
            if job["delay_seconds"] > queue.limits["lag_seconds"]:
                row["late"] += 1
            if (not permitted(queue.profiles[job["source"]], job["kind"], queue.now)
                    or age(queue.now, job["ended"]) > queue.limits["lag_seconds"]):
                row["unverified"] += 1
        elif state in ("expired", "quarantine", "revoked"):
            row["failures"] += 1
    for row in by_kind.values():
        if row["suspect"] or row["late"] or row["failures"]:
            row["status"] = "degraded"
        elif row["completed"] > row["unverified"]:
            row["status"] = "on_time"
        elif row["queued"] or row["active"]:
            row["status"] = "waiting"
        else:
            row["status"] = "unknown"
    return by_kind


class Capacity:
    """Apply gates before ranking, across all lanes sharing a host or worker."""

    def __init__(self, queue):
        self.queue = queue
        self.busy, self.active, self.starts = set(), Counter(), Counter()
        self.file_slots, self.file_starts = Counter(), Counter()
        for job in queue.jobs.values():
            if job["state"] != "leased":
                continue
            self.busy.add(job["lease"]["worker"])
            source = job["source"]
            profile = queue.profiles[source]
            self.active[job["lane"]] += 1
            if job["lane"] == "cpu":
                self.active[job["kind"], profile["source_key"]] += 1
            else:
                self.active["io"] += 1
                self.active["host", profile["host"]] += 1
                self.active["source", source] += 1
                if job["lane"] == "files":
                    self.file_slots["host", profile["host"]] += 1
                    self.file_slots["source", source] += 1
        for start in queue.starts:
            self.starts["source", start["source"]] += 1
            self.starts["host", start["host"]] += 1
            if LANES[start["kind"]] == "files":
                self.file_starts["host", start["host"]] += 1
                self.file_starts["source", start["source"]] += 1
            if start["kind"] == "archive":
                self.starts["archive"] += 1
        self.live_hold = any(row["status"] == "degraded" or row["oldest_seconds"] is not None
                             for kind, row in health(queue).items() if LANES[kind] == "metadata")

    def gate(self, job):
        q, count = self.queue, self.active
        limits = q.limits
        source, kind, lane = job["source"], job["kind"], job["lane"]
        profile = q.profiles[source]
        if lane == "cpu":
            cap = limits.get(kind + "_per_tenant")
            if cap and count[kind, profile["source_key"]] >= cap:
                return "tenant_budget"
            return "cpu_full" if count["cpu"] >= limits["cpu"] else None
        host = profile["host"]
        for scope, key, rules in (("host", host, q.hosts[host]),
                                  ("source", source, profile["review"])):
            if count[scope, key] >= rules["concurrent"]:
                return scope + "_busy"
            if self.starts[scope, key] >= rules["per_minute"]:
                return scope + "_rate"
            if lane == "files" and (self.file_slots[scope, key] >= max(1, rules["concurrent"] - 1)
                                    or self.file_starts[scope, key] >= max(1, rules["per_minute"] - 1)):
                return "reserved_metadata"
        if count["io"] >= limits["io"]:
            return "io_full"
        if lane == "files" and count["files"] >= min(limits["files"], limits["io"] - 1):
            return "reserved_metadata"
        if kind == "archive":
            if self.live_hold:
                return "live_pressure"
            if self.starts["archive"] >= limits["archive_per_minute"]:
                return "archive_rate"
        return None

    def choose(self, worker, lane):
        require(lane in ("any", "metadata", "files", "cpu"), "Invalid lane")
        if worker in self.busy:
            return None, {"worker_busy": 1}
        q, reasons, choices = self.queue, Counter(), []
        for job in q.jobs.values():
            if lane not in ("any", job["lane"]) or not eligible(q, job):
                continue
            reason = self.gate(job)
            if reason:
                reasons[reason] += 1
            else:
                choices.append(job)
        return min(choices, key=self.rank, default=None), dict(reasons)

    def rank(self, job):
        # The least recently served source wins within each service tier.
        # An amendment with a close deadline may jump one round of rotation.
        q = self.queue
        source = job["source"]
        turn = q.turns[job["lane"]]
        recent = turn["served"].get(source, 0)
        imminent = (job["kind"] == "amendment" and age(job["before"], q.now) <= 60
                    and turn["index"] % 2 == 0)
        tier = 0 if job["lane"] == "metadata" else 2 if job["kind"] == "archive" else 1
        return (tier, not imminent, recent, job["before"], job["kind"] != "amendment",
                job["due"], job["order"])
