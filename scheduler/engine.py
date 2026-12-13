"""A bounded event journal. Simulated time advances only on submitted actions."""
import json
from tempfile import TemporaryFile

from budget.model import code, digest, encode, fields
from policy.model import require, rows
from retry.rules import DEFAULTS as RETRY, backoff
from validators.metadata import utc

from .dispatch import Capacity, counts, health, throughput
from .model import LANES, age, check_job, configure, permitted, plus, token


class Queue:
    def __init__(self, panel):
        self.profiles, self.limits, self.attempts = configure(panel)
        self.seed, self.hosts = panel["seed"], panel["hosts"]
        self.jobs, self.newest = {}, {}
        self.sequence = 0
        self.turns = {lane: dict(index=0, served={}) for lane in ("metadata", "cpu", "files")}
        self.now, self.sample = None, None
        self.events, self.transitions, self.starts = [], [], []
        self.refused, self.dead_letters, self.commits = [], [], []

    def advance(self, now):
        utc(now)
        require(self.now is None or now >= self.now, "Clock regression")
        self.now = now
        self.starts = [s for s in self.starts if age(now, s["at"]) < 60]
        for job in self.jobs.values():
            if job["state"] not in ("leased", "queued"):
                continue
            if not permitted(self.profiles[job["source"]], job["kind"], now):
                self.close(job, "revoked", "review_ended")
            elif job["state"] == "leased" and now >= job["lease"]["expires"]:
                lease = job["lease"]
                reason = "timeout" if lease["expires"] == lease["wall"] else "lease_lost"
                self.release(job, reason)
            if job["state"] == "queued" and now >= job["before"]:
                self.close(job, "expired", "missed_window")

    def close(self, job, state, reason):
        job.update(state=state, reason=reason, ended=self.now, lease=None)
        self.transitions.append(dict(job=job["id"], attempt=job["attempt"], at=self.now,
                                     state=state, reason=reason))

    def release(self, job, reason, sample=None):
        if (reason in ("parser_error", "access_denied")
                or job["attempt"] >= self.attempts[job["kind"]]):
            self.close(job, "quarantine", reason)
            self.dead_letters.append(dict(job=job["id"], source=job["source"],
                                          source_key=self.profiles[job["source"]]["source_key"],
                                          reason=reason, sample=sample,
                                          attempt=job["attempt"], at=self.now))
            return
        # A lost or returned lease can be handed off directly. Only an explicit
        # failure or wall timeout consumes the retry cooldown.
        due, jitter = self.now, 0
        if reason not in ("lease_lost", "shutdown"):
            due, jitter = backoff(dict(seed=self.seed, limits=RETRY), job["id"],
                                  job["attempt"], utc(self.now), {})
        self.close(job, "queued", reason)
        job.update(ended=None, due=due, jitter=jitter)

    def enqueue(self, step):
        fields(step, "op at jobs")
        incoming = rows(step["jobs"], "jobs")
        require(incoming and len(self.jobs) + len(self.refused) + len(incoming) <= 4096,
                "Invalid submission size")
        ids = set(self.jobs) | {r["job"] for r in self.refused}
        before, backlog = len(self.jobs), counts(self.jobs.values())["backlog"]
        for item in incoming:
            check_job(item, self.profiles)
            ident, source, kind = item["id"], item["source"], item["kind"]
            require(ident not in ids, "Duplicate job")
            ids.add(ident)
            reason = None
            if not permitted(self.profiles[source], kind, self.now):
                reason = "link_only"
            elif item["before"] <= self.now:
                reason = "missed_window"
            elif "page" in item and item["page"] <= self.profiles[source]["cursor"]:
                reason = "committed_page"
            elif "revision" in item:
                group = digest([source, item["target"]])
                version = item["revision"]
                if version < self.newest.get(group, 0):
                    reason = "obsolete"
                elif version > self.newest.get(group, 0):
                    self.newest[group] = version
                    for old in self.jobs.values():
                        if (source == old["source"] and item["target"] == old.get("target")
                                and old["state"] in ("queued", "leased")):
                            self.close(old, "obsolete", "new_revision")
                            backlog -= 1
            if not reason and LANES[kind] != "metadata" and backlog >= self.limits["admission"]:
                reason = "admission"
            if reason:
                self.refused.append(dict(job=ident, source=source, kind=kind, reason=reason))
                continue
            self.jobs[ident] = dict(item, lane=LANES[kind], order=len(self.jobs), attempt=0,
                                    due=max(self.now, item["ready"]), state="queued", lease=None,
                                    reference=None, ended=None, reason=None)
            backlog += 1
        return dict(admitted=len(self.jobs) - before, refused=len(incoming) + before - len(self.jobs))

    def claim(self, step):
        fields(step, "op at worker", "lane")
        worker = code(step["worker"])
        job, blocked = Capacity(self).choose(worker, step.get("lane", "any"))
        if job is None:
            return dict(status="idle", job=None, blocked=blocked)
        alias = job["source"]
        profile = self.profiles[alias]
        job["attempt"] += 1
        self.sequence += 1
        turn = self.turns[job["lane"]]
        turn["index"] += 1
        turn["served"][alias] = self.sequence
        if job["lane"] != "cpu":
            self.starts.append(dict(at=self.now, source=alias, host=profile["host"], kind=job["kind"]))
        wall = plus(self.now, self.limits["wall_seconds"])
        expires = min(wall, plus(self.now, self.limits["lease_seconds"]), profile["review"]["renew_at"])
        lease = dict(worker=worker, started=self.now, heartbeat=self.now, wall=wall, expires=expires,
                     token=token(self.seed, profile["source_key"], job["id"], worker, job["attempt"], self.now))
        job.update(state="leased", lease=lease, reason=None, delay_seconds=age(self.now, job["due"]))
        return dict(status="leased", job=job["id"], source=alias, source_key=profile["source_key"],
                    lane=job["lane"], kind=job["kind"], attempt=job["attempt"], blocked=blocked,
                    delay_seconds=age(self.now, job["due"]), **lease)

    def report(self, step):
        op = step["op"]
        extra = {"commit": "reference complete", "fail": "reason sample", "renew": "", "shutdown": ""}
        require(op in extra, "Unsupported operation")
        fields(step, "op at job source worker token " + extra[op])
        for k in ("job", "source", "worker", "token"):
            code(step[k])
        if op == "commit":
            code(step["reference"])
            require(type(step["complete"]) is bool, "Completion evidence required")
        if op == "fail":
            require(step["reason"] in ("parser_error", "invalid_format", "interrupted", "access_denied"),
                    "Unknown diagnosis")
            code(step["sample"])
        job = self.jobs.get(step["job"])
        lease = job and job["lease"]
        if (not lease or job["source"] != step["source"] or lease["worker"] != step["worker"]
                or lease["token"] != step["token"]):
            return dict(status="rejected", reason="lease_lost")
        profile = self.profiles[job["source"]]
        if op == "renew":
            expires = min(plus(self.now, self.limits["lease_seconds"]), lease["wall"],
                          profile["review"]["renew_at"])
            if expires <= lease["expires"]:
                return dict(status="rejected", reason="no_extension")
            lease.update(heartbeat=self.now, expires=expires)
            return dict(status="renewed", worker=lease["worker"], expires=expires)
        if op == "commit":
            if not step["complete"]:
                return dict(status="rejected", reason="incomplete")
            if "page" in job:
                if job["page"] != profile["cursor"] + 1:
                    return dict(status="rejected", reason="cursor_mismatch")
                profile["cursor"] += 1
                for other in self.jobs.values():
                    if (other is not job and other["source"] == job["source"]
                            and other.get("page") == job["page"] and other["state"] in ("queued", "leased")):
                        self.close(other, "obsolete", "committed_page")
            self.close(job, "completed", "verified")
            job["reference"] = step["reference"]
            self.commits.append(dict(job=job["id"], source=job["source"], at=self.now,
                                     attempt=job["attempt"], reference=job["reference"]))
        elif op == "shutdown":
            self.release(job, "shutdown")
        else:
            self.release(job, step["reason"], step["sample"])
            if step["reason"] == "access_denied":
                self.withdraw(job["source"])
        return dict(status=job["state"], job=job["id"], reason=job["reason"], due=job["due"])

    def withdraw(self, alias):
        require(code(alias) in self.profiles, "Unknown source")
        self.profiles[alias]["withdrawn"] = True
        self.advance(self.now)
        return dict(status="link_only", source=alias)

    def restart(self):
        # Persist all operational state, then drop it and reload. Preserve FIFO
        # independent of the order in which sorted JSON restored job keys.
        with TemporaryFile("w+", encoding="utf-8") as checkpoint:
            checkpoint.write(encode(vars(self)))
            checkpoint.flush()
            checkpoint.seek(0)
            vars(self).clear()
            vars(self).update(json.load(checkpoint))
        self.jobs = dict(sorted(self.jobs.items(), key=lambda pair: pair[1]["order"]))
        return dict(status="restored", grants=self.sequence)

    def apply(self, step):
        require(isinstance(step, dict) and "at" in step, "Expected an event")
        op = code(step.get("op"))
        self.advance(step["at"])
        if op == "enqueue":
            result = self.enqueue(step)
        elif op == "claim":
            result = self.claim(step)
        elif op == "withdraw":
            fields(step, "op at source")
            result = self.withdraw(step["source"])
        elif op in ("tick", "sample", "restart"):
            fields(step, "op at")
            if op == "sample":
                self.sample = dict(at=self.now, **counts(self.jobs.values()))
            result = self.restart() if op == "restart" else counts(self.jobs.values())
        else:
            result = self.report(step)
        self.events.append(dict(op=op, at=self.now, **result))

    def decision(self):
        workloads = health(self)
        ages = [row["oldest_seconds"] for row in workloads.values() if row["oldest_seconds"] is not None]
        capacity = Capacity(self)
        active = {k: capacity.active[k] for k in ("cpu", "io", "files", "metadata")}
        for profile in self.profiles.values():
            profile["scope"] = ("review_current" if any(permitted(profile, k, self.now) for k in LANES)
                                else "link_only")
        return dict(mode="offline", as_of=self.now, hosts=self.hosts, sources=self.profiles, events=self.events,
                    jobs=self.jobs, commits=self.commits, transitions=self.transitions,
                    refused=self.refused, dead_letters=self.dead_letters, limits=self.limits,
                    attempts=self.attempts, active=active, workloads=workloads, flow=throughput(self),
                    archive_starts_minute=capacity.starts["archive"],
                    oldest_seconds=max(ages, default=None),
                    amendment_lag_seconds=workloads["amendment"]["oldest_seconds"],
                    warnings=["local_journal_only", "review_and_evidence_not_authenticated",
                              "no_live_coverage"])


def claim_next(queue_state):
    """Return the decisions for each claim and the resulting queue. No external dispatch."""
    queue = Queue(queue_state)
    steps = queue_state["steps"]
    require(sum(e.get("op") == "restart" for e in steps if isinstance(e, dict)) <= 8,
            "Too many restarts")
    submitted = sum(len(e["jobs"]) for e in steps
                    if isinstance(e, dict) and isinstance(e.get("jobs"), list))
    require(submitted * len(steps) <= 1_000_000, "Replay budget exceeded")
    for event in steps:
        queue.apply(event)
    return queue.decision()
