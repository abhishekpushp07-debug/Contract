"""Exercise the local queue and observe the time two synthetic readers actually start."""
from datetime import UTC, datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from budget.model import digest
from validators.metadata import stamp, utc

from .fixtures import panel
from .journal import append
from .model import plus


def now():
    return stamp(datetime.now(UTC).replace(microsecond=0))


def run():
    start = monotonic()
    origin = now()
    header = panel([], cpu=3, ocr_per_tenant=3, admission=1000,
                   lease_seconds=30, wall_seconds=60, heartbeat_seconds=10)
    del header["steps"]
    for scope in header["sources"].values():
        scope["review"].update(valid_from=origin, renew_at=plus(origin, 600))
    drawings = [dict(id=f"drawing-{i}", kind="ocr", source="A", ready=origin, before=plus(origin, 300))
                for i in range(1000)]
    with TemporaryDirectory() as folder:
        db = Path(folder) / "queue.db"
        setup = [dict(op="enqueue", at=origin, jobs=drawings)]
        setup.extend(dict(op="claim", worker=f"scanner-{i}", at=origin, lane="cpu") for i in range(3))
        loaded = append(db, setup, initial=header)
        if loaded["active"]["cpu"] != 3 or loaded["workloads"]["ocr"]["queued"] != 997:
            raise AssertionError("Drawing pressure missing")
        scheduled = now()
        checks = [dict(id="correction", kind="amendment", source="A",
                       ready=plus(scheduled, 1), before=plus(scheduled, 6)),
                  dict(id="small-district", kind="discovery", source="B",
                       ready=plus(scheduled, 2), before=plus(scheduled, 7))]
        append(db, [dict(op="enqueue", at=scheduled, jobs=checks)])
        observed = []
        for item in checks:
            sleep(max(0, (utc(item["ready"]) - datetime.now(UTC)).total_seconds()))
            worker = "reader-" + item["source"]
            result = append(db, [dict(op="claim", at=now(), worker=worker)])
            started = datetime.now(UTC)
            grant = result["events"][-1]
            if not (grant["job"] == item["id"] and grant["source"] == item["source"]
                    and result["active"]["cpu"] == 3 and result["workloads"]["ocr"]["queued"] == 997
                    and utc(item["ready"]) <= utc(grant["started"]) <= started < utc(item["before"])):
                raise AssertionError("Missed scheduled check under load")
            # Only synthetic local metadata is inspected. Keep queue time separate
            # from the actual UTC time the worker first sees the committed claim.
            sample = dict(record=item["id"], entry=result["sources"][item["source"]]["entry"])
            committed = append(db, [dict(op="commit", at=now(), job=item["id"], source=item["source"],
                                         token=grant["token"], worker=worker, complete=True,
                                         reference=digest(sample))])
            if committed["events"][-1]["status"] != "completed":
                raise AssertionError("Worker could not close the task")
            observed.append(dict(item, leased=grant["started"], worker_started=stamp(started),
                                 lag_seconds=(started - utc(item["ready"])).total_seconds(),
                                 active_scans=result["active"]["cpu"],
                                 queued_scans=result["workloads"]["ocr"]["queued"]))
    return dict(mode="offline", checks=observed, drawings_submitted=len(drawings),
                elapsed_seconds=monotonic() - start, completed=committed["flow"]["completed"])


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
