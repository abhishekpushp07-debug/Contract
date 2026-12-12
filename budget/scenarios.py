"""Exercise real worker connections and reread committed events after restart."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier

from .store import Budget


def _race(path, clock, spec):
    workers = spec["workers"]
    barrier = Barrier(workers)
    template = spec["job"]

    def attempt(i):
        client = Budget(path, clock=clock)
        barrier.wait(timeout=10)
        return client.admit(f"pool-{i}", dict(template, id=f"{template['id']}-{i}"))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outcomes = list(pool.map(attempt, range(workers)))
    if len({row["sequence"] for row in outcomes}) != workers:
        raise AssertionError("Lost parallel dispatch observations")
    # Lock order is arbitrary. Workers and jobs differ only by suffix. Preserve
    # distinct identities by numbering this single round in commit order.
    return {row["sequence"]: (i, row["worker"], row["job"]["id"])
            for i, row in enumerate(sorted(outcomes, key=lambda r: r["sequence"]))}


def _read(client, entrants):
    trace = []
    while True:
        page = client.ledger(after=len(trace))
        if not page:
            break
        for row in page:
            if row["sequence"] != len(trace) + 1:
                raise AssertionError("Nonconsecutive dispatch events")
            if row["sequence"] in entrants:
                rank, worker, key = entrants[row["sequence"]]
                if (row["worker"], row["job"]["id"]) != (worker, key):
                    raise AssertionError("Changed race participant")
                row["worker"] = f"pool-{rank}"
                row["job"]["id"] = f"{key.rsplit('-', 1)[0]}-{rank}"
            trace.append(row)
    return trace


def exercise(panel, *, detach=False):
    base = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=panel["epoch_us"])
    instant = base

    def clock():
        return instant

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "budget.sqlite"
        Budget(path, plan=panel["plan"], clock=clock)
        owners = {}
        entrants = {}
        reads = []
        for step in panel["steps"]:
            op = step["op"]
            instant = base + timedelta(seconds=step["at"])
            args = {k: v for k, v in step.items() if k not in ("op", "at", "id")}
            db = Budget(path, clock=clock)
            if op == "race":
                entrants.update(_race(path, clock, step))
                continue
            if op == "history":
                if detach:
                    with closing(sqlite3.connect(path)) as storage:
                        with storage:
                            storage.execute("UPDATE changes SET previous=NULL WHERE action='restore'")
                reads.append(dict(op=op, result=db.history(**args)))
                continue
            if op in ("start", "finish"):
                args["worker"], args["token"] = owners.pop(step["id"])
            result = getattr(db, op)(**args)
            if "token" in result:
                owners[result["job"]["id"]] = (result["worker"], result["token"])
        audit = Budget(path, clock=clock)
        trace = _read(audit, entrants)
        return trace + reads + [dict(op="summary", result=audit.summary())]
