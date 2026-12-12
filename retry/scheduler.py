"""Discrete-event simulation. Only admitted starts consume retry or host capacity."""
from copy import deepcopy
from datetime import timedelta
import json
from tempfile import TemporaryFile

from budget.model import code, encode, fields, number
from policy.model import require, rows
from validators.metadata import stamp, utc
from .response import PERMANENT, classify
from .rules import backoff, eligibility, initial, scopes, update_circuits


def history(job):
    """Read and validate the full chain, including any operator-authorized attempt."""
    require(isinstance(job, dict), "Expected a job")
    attempts = rows(job.get("history"), "history")
    approvals = set()
    for i, run in enumerate(attempts):
        require(isinstance(run, dict) and type(run.get("attempt")) is int and run["attempt"] == i + 1
                and "previous" in run and (run["previous"] is None if i == 0 else
                type(run["previous"]) is int and run["previous"] == i), "Missing predecessor")
        exhausted = bool(i and attempts[i-1].get("review") in ("attempt_cap", "elapsed"))
        require(("approval" in run) == ("author" in run) == exhausted, "Unlinked approval")
        if exhausted:
            code(run["author"])
            require(code(run["approval"]) not in approvals, "Reused approval")
            approvals.add(run["approval"])
    return deepcopy(attempts)


def _review(job, reason):
    job["state"] = "review"
    run = job["history"][-1]
    run["review"] = reason
    return dict(reason=reason, failure=run["outcome"], file=job["file"], attempt=run["attempt"])


def _start(state, job, event, now):
    reason = eligibility(state, job, now)
    event["admitted"] = reason is None
    if reason:
        event["reason"] = reason
        if reason == "elapsed":
            event["review"] = _review(job, reason)
        return
    previous = len(job["history"])
    probes = [s for s in scopes(job) if state["circuits"].get(s, {}).get("open")]
    for scope in probes:
        state["circuits"][scope]["probe"] = event["job"]
    if not previous:
        job["deadline"] = stamp(now + timedelta(seconds=state["limits"]["elapsed_seconds"]))
    run = dict(attempt=previous + 1, previous=previous or None, at=stamp(now), probes=probes,
               **job.pop("operator", {}))
    if probes:
        run["observed_failures"] = {s: state["circuits"][s]["failures"] for s in probes}
    event.update(run)
    job["history"].append(run)
    job.update(state="active", due=None)
    state["starts"].append(stamp(now))


def _publishable(result):
    return result["complete"] and result["outcome"] == "valid"


def _finish(state, job, step, event, now):
    attempt = number(step["attempt"])
    require(job["state"] == "active" and len(job["history"]) == attempt, "Stale completion")
    run = job["history"][-1]
    if "processed_at" in step:
        require(utc(step["processed_at"]) >= now, "Processing before observation")
    result = classify(step["reply"], job, now, state["maintenance"])
    run.update(finished=stamp(now), outcome=result["outcome"])
    event.update(result, attempt=attempt, published=_publishable(result),
                 circuits=update_circuits(state, job, run, now, result))
    if event["published"]:
        job.update(current=result.get("reference"), state="complete")
    elif not result["transient"]:
        job["state"] = PERMANENT[result["outcome"]]
        if job["state"] == "inspect_entry":
            event["reinspect"] = job["stable_entry"]
        if job["state"] in ("sample_review", "review"):
            event["review"] = _review(job, job["state"])
    else:
        limits = state["limits"]
        due, jitter = backoff(state, event["job"], attempt, now, result)
        # Keep this floor even when automatic attempts stop and an operator intervenes.
        job["due"] = due
        if attempt >= limits["attempts"] or "approval" in run:
            event["review"] = _review(job, "attempt_cap")
        elif due >= job["deadline"]:
            event["review"] = _review(job, "elapsed")
        else:
            job["state"] = "waiting"
            handlers = rows(step.get("handlers", [job["owner"]]), "handlers")
            require(job["owner"] in handlers, "Retry owner absent")
            # One slot per failed attempt, independent of the number of reporting workers.
            event["followups"] = []
            for worker in handlers:
                if code(worker) == job["owner"] and not event["followups"]:
                    event["followups"].append(dict(owner=worker, due=due, previous=attempt))
            event.update(due=due, jitter_seconds=jitter)


def _resubmit(state, job, step, event):
    prior = history(job)
    require(job["state"] == "review" and prior[-1]["review"] in ("attempt_cap", "elapsed")
            and number(step["previous"]) == len(prior), "Only the latest exhausted job may be replayed")
    approval = code(step["approval"])
    require(approval not in state["approvals"], "Reused approval")
    state["approvals"].append(approval)
    job.update(state="resubmitted", deadline=None,
               operator=dict(author=code(step["author"]), approval=approval))
    event.update(job["operator"], previous=len(prior))


def _restart(state):
    # The replacement scheduler has only the serialized checkpoint. Body text is never stored.
    with TemporaryFile() as stream:
        stream.write(encode(state).encode())
        stream.seek(0)
        return json.load(stream)


def simulate(panel):
    """Replay a chronological, single-host scenario on caller-supplied event clocks."""
    state = initial(panel)
    events = []
    for step in panel["steps"]:
        fields(step, "op at", "job attempt reply processed_at handlers previous author approval")
        op, at = step["op"], step["at"]
        now = utc(at)
        require(not state["clock"] or at >= state["clock"], "Clock regression")
        state["clock"] = at
        event = dict(op=op, at=at)
        events.append(event)
        if op == "restart":
            fields(step, "op at")
            state = _restart(state)
            event["pending"] = {k: j["due"] for k, j in state["jobs"].items() if j["state"] == "waiting"}
            continue
        key = code(step.get("job"))
        require(key in state["jobs"], "Unknown job")
        job = state["jobs"][key]
        event.update(job=key, source_key=job["source_key"])
        if op == "start":
            fields(step, "op at job")
            _start(state, job, event, now)
        elif op == "finish":
            fields(step, "op at job attempt reply", "processed_at handlers")
            _finish(state, job, step, event, now)
        elif op == "resubmit":
            fields(step, "op at job previous author approval")
            _resubmit(state, job, step, event)
        else:
            raise ValueError("Unknown operation")
        event.update(state=job["state"], current=job["current"])
    jobs = {}
    for key, job in state["jobs"].items():
        jobs[key] = dict(source_key=job["source_key"], state=job["state"], file=job["file"],
                         current=job["current"], history=history(job),
                         due=job["due"] if job["state"] in ("waiting", "resubmitted") else None)
    submitted = sum(bool(j["history"]) for j in jobs.values())
    requests = sum(len(j["history"]) for j in jobs.values())
    admitted = [dict(job=e["job"], at=e["at"]) for e in events if e.get("admitted")]
    return dict(host=state["host"], events=events, jobs=jobs, circuits=state["circuits"],
                admitted=admitted,
                metrics=dict(jobs=submitted, requests=requests,
                             amplification=requests / submitted if submitted else None))
