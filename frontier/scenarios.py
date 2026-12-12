"""Drive the public queue with a controlled clock and inspect persisted decisions."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier

from . import Frontier, LeaseLost


class Clock:
    def __init__(self, value):
        self.value = value

    def __call__(self):
        return datetime.fromisoformat(self.value)


def _race(size, operation):
    barrier = Barrier(size, timeout=15)

    def run(i):
        barrier.wait()
        return operation(i)

    with ThreadPoolExecutor(max_workers=size) as workers:
        return list(workers.map(run, range(size)))


def _priority(batch):
    return [dict(target=r["job"]["target"], base=r["base_priority"],
                 score=r["effective_priority"]) for r in batch]


def _stage_and_exit():
    """Separate disposable worker. Exit abruptly after the durable stage commit."""
    path, panel = json.load(sys.stdin)
    queue = Frontier(path, clock=Clock(panel["start"]))
    lease, = queue.claim("before", "attachment", seconds=panel["lease_seconds"])
    queue.stage(lease["job"]["key"], "before", lease["token"], panel["material"].encode())
    os._exit(77)


def exercise(n, panel, *, detach_previous=False, detach_pause=False):
    with TemporaryDirectory() as root:
        return _run(n, panel, Path(root) / "work.sqlite", detach_previous, detach_pause)


def _run(n, f, path, detach_previous, detach_pause):
    clock = Clock(f["start"])

    def reopen():
        return Frontier(path, clock=clock)

    q = reopen()
    if n == 1:
        for job in f["jobs"]:
            q.enqueue(job)
        return dict(classes=[dict(kind=r["kind"], target=r["target"]) for r in q.snapshot()])
    if n == 2:
        for job in f["listings"]:
            q.enqueue(job)
        q.enqueue(f["detail"])
        listings = q.claim(f["indexer"], "listing", limit=f["requested"])
        extra = q.claim(f["indexer"], "listing")
        details = q.claim(f["reader"], "detail")
        return dict(held=len(listings), extra=len(extra),
                    waiting=sum(r["state"] == "pending" and r["kind"] == "listing" for r in q.snapshot()),
                    detail_claims=[dict(target=r["job"]["target"], worker=r["worker"]) for r in details])
    if n == 3:
        q.enqueue(f["job"])
        other = {p: len(q.claim("reader", p)) for p in f["other_pools"]}
        binary = q.claim("drawings", "binary")
        return dict(other=other, binary=[dict(target=r["job"]["target"], request=r["job"]["request"])
                                        for r in binary])
    if n in (4, 5, 7):
        receipts = [q.enqueue(job) for job in f["jobs"]]
        rows = reopen().snapshot()
        if n == 4:
            return dict(returned=[r["job"]["key"] for r in receipts], keys=[r["key"] for r in rows])
        if n == 5:
            return dict(tenants=[dict(tenant=r["tenant"], key=r["key"]) for r in rows])
        return dict(inserted=[r["inserted"] for r in receipts],
                    windows=[dict(at=r["window"], key=r["key"]) for r in rows])
    if n == 6:
        q.enqueue(f["job"])
        lease, = reopen().claim("files", "attachment")
        job = lease["job"]
        return dict(target=job["target"], entry=job.get("entry"),
                    transient_stored="transient_url" in job or
                    f["job"]["transient_url"].encode() in path.read_bytes())
    if n == 8:
        key = q.enqueue(f["job"])["job"]["key"]
        grant, = q.claim("reader", "detail")
        args = key, "reader", grant["token"]
        detached = {k: v for k, v in f["evidence"].items() if k != "reference"}
        try:
            q.finish(*args, detached)
        except ValueError:
            q.finish(*args, f["evidence"])
            rejected = True
        else:
            rejected = False
        row, = reopen().snapshot()
        return dict(rejected_missing_reference=rejected, state=row["state"], evidence=row["result"])
    if n in (9, 10):
        q.enqueue(f["job"])
        clock.value = f["check"]
        batch = reopen().claim("reader", "detail")
        row, = q.snapshot()
        if n == 10:
            return dict(checked=clock.value, claims=len(batch), state=row["state"])
        first = clock.value
        clock.value = f["job"]["earliest"]
        return dict(checked=first, early_claims=len(batch), waiting_state=row["state"],
                    at_boundary=len(q.claim("reader", "detail")))
    if n == 11:
        receipts = _race(f["concurrent"], lambda i: q.enqueue(f["job"]))
        pending = [r["key"] for r in q.snapshot() if r["state"] == "pending"]
        restarted = reopen()
        restarted.enqueue(dict(f["job"], window=f["next_window"]))
        return dict(submissions=len(receipts), inserts=sum(r["inserted"] for r in receipts),
                    pending=pending, after_restart=[r["key"] for r in restarted.snapshot()])
    if n == 12:
        q.enqueue(f["job"])
        clock.value = f["rediscovery"]
        receipt = reopen().enqueue(f["job"])
        return dict(inserted=receipt["inserted"],
                    queue=[dict(key=r["key"], state=r["state"], since=r["created"]) for r in q.snapshot()])
    if n == 13:
        key = q.enqueue(f["job"])["job"]["key"]
        batches = _race(len(f["racers"]), lambda i: q.claim(f["racers"][i], "detail"))
        winner, = [r for batch in batches for r in batch]
        loser, = set(f["racers"]) - {winner["worker"]}
        current, = q.history(key)
        try:
            q.finish(key, loser, winner["token"], f["evidence"])
        except LeaseLost:
            denied = True
            q.finish(key, winner["worker"], winner["token"], f["evidence"])
        else:
            denied = False
        row, = q.snapshot()
        return dict(grants=sorted(map(len, batches)), owner_matches=current["worker"] == winner["worker"],
                    loser_denied=denied, winner_completed=denied and row["state"] == "completed")
    if n == 14:
        key = q.enqueue(f["job"])["job"]["key"]
        lease, = q.claim("reader", "detail", seconds=f["lease_seconds"])
        clock.value = f["heartbeat"]
        q.renew(key, "reader", lease["token"], seconds=f["lease_seconds"])
        clock.value = f["check"]
        competitors = reopen().claim("next", "detail")
        record, = q.history(key)
        return dict(initial=lease["deadline"], renewals=record["renewals"],
                    final=record["deadline"], competing_grants=len(competitors))
    if n == 15:
        key = q.enqueue(f["job"])["job"]["key"]
        first, = q.claim(f["original"], "detail", seconds=f["lease_seconds"])
        clock.value = f["reclaim"]
        second, = reopen().claim(f["replacement"], "detail")
        denied = []
        for worker in (f["original"], f["replacement"]):
            try:
                q.finish(key, worker, first["token"], f["evidence"])
            except LeaseLost:
                denied.append(worker)
        q.finish(key, f["replacement"], second["token"], f["evidence"])
        if detach_previous:
            # Corrupt only the disposable test DB, then read back via the normal history API.
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("UPDATE attempts SET previous=NULL WHERE key=? AND attempt=2", (key,))
        history = reopen().history(key)
        return dict(stale_rejected=denied, rotated=first["token"] != second["token"],
                    chain=[{k: r[k] for k in ("attempt", "previous", "outcome", "worker")} for r in history])
    if n == 16:
        for job in f["jobs"]:
            q.enqueue(job)
        grants = q.claim(f["worker"], "detail", limit=f["requested"])
        additional = reopen().claim(f["worker"], "detail", limit=f["requested"])
        return dict(granted=len(grants), additional=len(additional),
                    reserved=sum(r["state"] == "leased" for r in q.snapshot()))
    if n == 17:
        key = q.enqueue(f["job"])["job"]["key"]
        for reason in f["failures"]:
            grant, = q.claim("reader", "detail")
            q.fail(key, "reader", grant["token"], reason)
        return dict(outcomes=[{k: r[k] for k in ("attempt", "reason", "outcome")}
                              for r in reopen().history(key)])
    if n == 18:
        for job in f["jobs"]:
            q.enqueue(job)
        return dict(order=_priority(q.claim("reader", "detail", limit=2)))
    if n == 19:
        q.enqueue(f["archive"])
        served = []
        for when in f["arrivals"]:
            clock.value = when
            q.enqueue(dict(f["revision"], window=when))
            grant, = q.claim("reader", "detail")
            served.append(grant["job"]["target"])
            q.finish(grant["job"]["key"], "reader", grant["token"],
                     dict(kind="amendment", entry=f["revision"]["entry"], reference="Rev-2"))
        clock.value = f["check"]
        q.enqueue(dict(f["revision"], window=clock.value))
        return dict(served=served, order=_priority(reopen().claim("reader", "detail", limit=2)))
    if n == 20:
        for job in f["jobs"]:
            q.enqueue(job)
        clock.value = f["boundary"]
        at_bound = q.starvation_alerts(f["bound_seconds"])
        clock.value = f["check"]
        return dict(at_bound=at_bound, alerts=reopen().starvation_alerts(f["bound_seconds"]))
    if n == 21:
        key = q.enqueue(f["job"])["job"]["key"]
        first, = q.claim("reader", "detail")
        q.fail(key, "reader", first["token"], f["transient"])
        retry, = q.claim("reader", "detail")
        clock.value = f["observed"]
        q.terminate(key, "reader", retry["token"], f["permanent"])
        clock.value = f["check"]
        restarted = reopen()
        duplicate = restarted.enqueue(f["job"])
        row, = restarted.snapshot()
        return dict(state=row["state"], reason=row["reason"], result=row["result"],
                    inserted=duplicate["inserted"], claims=len(restarted.claim("other", "detail")),
                    attempts=[{k: r[k] for k in ("attempt", "previous", "outcome", "reason", "ended")}
                              for r in restarted.history(key)])
    if n == 22:
        key = q.enqueue(f["job"])["job"]["key"]
        first, = q.claim("reader", "detail")
        q.fail(key, "reader", first["token"], f["failure"])
        clock.value = f["approved_at"]
        request = key, first["attempt"], f["approval"]
        created = q.replay(*request)
        repeated = reopen().replay(*request)
        retry, = reopen().claim("recheck", "detail")
        q.finish(key, "recheck", retry["token"], f["evidence"])
        if detach_previous:
            # Remove the approval-to-attempt binding only in this disposable database.
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("DELETE FROM replays WHERE key=? AND predecessor=?", (key, first["attempt"]))
        original, retried = reopen().history(key)
        return dict(inserted=[created["inserted"], repeated["inserted"]], jobs=len(q.snapshot()),
                    original=dict(attempt=original["attempt"], outcome=original["outcome"],
                                  reason=original["reason"]), granted=retry.get("replay"),
                    retry=dict(attempt=retried["attempt"], outcome=retried["outcome"],
                               previous=retried["previous"], intent=retried.get("replay")))
    if n == 23:
        for job in f["jobs"]:
            q.enqueue(job)
        held, = q.claim("first", "detail")
        source = held["job"]["source_key"]
        clock.value = f["paused_at"]
        q.pause(source)
        if detach_pause:
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("DELETE FROM pauses WHERE source_key=?", (source,))
        clock.value = f["check"]
        restarted = reopen()
        batch = restarted.claim("second", "detail", limit=10)
        return dict(pauses=restarted.pauses(), existing=held["job"]["target"],
                    granted=[dict(tenant=r["job"]["tenant"], target=r["job"]["target"]) for r in batch],
                    paused_grants=sum(r["job"]["source_key"] == source for r in batch),
                    states=[r["state"] for r in restarted.snapshot()])
    if n == 24:
        for job in f["jobs"]:
            q.enqueue(job)
        return dict(pending=reopen().depth())
    if n == 25:
        key = q.enqueue(f["job"])["job"]["key"]
        try:
            worker = subprocess.run(
                [sys.executable, "-B", "-c", "from frontier.scenarios import _stage_and_exit; _stage_and_exit()"],
                cwd=Path(__file__).resolve().parents[1], timeout=15, capture_output=True,
                input=json.dumps([str(path), f]).encode())
        except subprocess.TimeoutExpired:
            raise AssertionError("Staging worker did not exit") from None
        if worker.returncode != 77:
            raise AssertionError("Worker failed before simulated crash")
        staged = q.staged(key)
        before = q.revisions()
        clock.value = f["restart"]
        restarted = reopen()
        retry, = restarted.claim("after", "attachment")
        published = restarted.publish(key, "after", retry["token"], staged["digest"])
        row, = reopen().snapshot()
        return dict(staged=staged, before=before, inserted=published["inserted"], evidence=row["result"],
                    attempts=[a["outcome"] for a in q.history(key)], revisions=reopen().revisions())
    if n == 26:
        for job in f["jobs"]:
            q.enqueue(job)
        reader, = q.claim("reader", "detail")
        before = q.drain()
        q.finish(reader["job"]["key"], "reader", reader["token"], f["evidence"])
        file, = q.claim("files", "attachment")
        q.terminate(file["job"]["key"], "files", file["token"], f["reason"])
        clock.value = f["check"]
        return dict(before=before, after=reopen().drain())
    raise ValueError("Unknown frontier case")
