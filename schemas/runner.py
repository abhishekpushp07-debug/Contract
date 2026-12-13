"""Caller-driven, private C040 upgrade and compatibility drills."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from identity import resolve
from identity.model import encode, MAX_INPUT
from policy.model import fields, require
from revisions import Ledger
from revisions.model import digest, stream
from .store import Store, _checksum


def number(n, maximum):
    require(type(n) is int and 1 <= n <= maximum, "Expected a bounded positive integer")
    return n


def seed(path, requests):
    number(len(requests), 256)
    require(isinstance(requests, list), "Expected C040 requests")
    targets = {}
    bindings = resolve(dict(deliveries=[r["panel"]["invitation"]["delivery"] for r in requests]))
    with Ledger(path) as ledger:
        for request, binding in zip(requests, bindings["receipts"], strict=True):
            event = ledger.publish(request)
            require(event["identity"] == binding["observation_id"] and
                    event["scope"]["tender_id"] == binding["tender_id"], "Identity mismatch")
            targets[stream(event["scope"])] = event["scope"]
    return list(targets.values())


def evidence(snapshot):
    return [dict(scope=r["scope"], revision=r["revision"], event=r["event_id"],
                 identity=r["identity"], reference=r["reference"], predecessor=r["predecessor"],
                 effective_on=r["effective_on"], observed_at=r["first_seen"], known_at=r["known_at"],
                 source_event=r["source_event"], material=r["material"], cosmetic=r["cosmetic"],
                 warnings=r["warnings"], citations=r["citations"], request_sha256=r["request_sha256"])
            for r in snapshot["events"]]


class _Rollback(Exception):
    pass


def _copy(db, size, limit, rollback):
    saved = []
    for _ in range(limit):
        try:
            with db._transaction():
                if not saved:
                    require(db.guard() == 2, "Expand before backfill")
                    db.restore()
                receipt = db.copy_next(size)
                if rollback:
                    require(receipt, "No batch to interrupt")
                    raise _Rollback
        except _Rollback:
            return dict(status="rolled_back", attempted=receipt, committed=[])
        if receipt is None:
            break
        saved.append(receipt)
    return dict(status="ok", committed=saved)


def _migrate(data, path, private_run):
    fields(data, "action retention steps batch_size " + ("requests" if private_run else "scopes"),
           "timing_receipt")
    size = number(data["batch_size"], 256)
    steps = data["steps"]
    require(isinstance(steps, list) and 1 <= len(steps) <= 24, "Expected migration steps")
    for step in steps:
        if isinstance(step, dict):
            fields(step, "batches")
            number(step["batches"], 4096)
        else:
            allowed = ("expand", "finish", "reopen", "cutover", "reverse", "retire", "inspect", "restore")
            faults = ("rollback_batch", "lose_checkpoint", "drift", "online_expand", "old_client")
            require(step in allowed or (private_run and step in faults), "Unsupported step")
    require("drift" not in steps[:-1], "Drift must stop the rehearsal")
    targets = seed(path, data["requests"]) if private_run else data["scopes"]
    with Store(path, targets) as db:
        initial = db.status()
    report = dict(initial=initial, steps=[])
    db = Store(path, targets)
    try:
        for step in steps:
            if step == "reopen":
                db.db.close()
                db = Store(path, targets)
                result = dict(status="reopened")
            elif step == "old_client":
                with Ledger(path) as client:
                    events = []
                    deliveries = []
                    for scope in db.targets.values():
                        events.extend(client.timeline(scope))
                        deliveries.extend(dict(r, scope=stream(scope)) for r in client.audit(scope)["deliveries"])
                    result = dict(status="read", optional_absent=all("route" not in d for d in deliveries),
                                  compatible=digest(dict(events=events, alerts=deliveries)) ==
                                  initial["snapshot_sha256"])
            elif step == "online_expand":
                require(db.db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal", "No WAL")
                with Store(path, targets) as old, old._transaction(write=False):
                    require(old.guard() == 1, "Expected v1 before expansion")
                    original = old.legacy()
                    db.change("expand")
                    result = dict(status="expanded", old_snapshot_unchanged=old.legacy() == original)
            elif step == "drift":
                db.db.execute("ALTER TABLE outbox ADD COLUMN unexpected TEXT")
                try:
                    db.status()
                except ValueError as exc:
                    require(str(exc) == "Schema checksum mismatch", "Unexpected drift failure")
                    report["steps"].append(dict(step=step, status="checksum_mismatch",
                                                observed=_checksum(db.db)))
                    report["blocked"] = True
                    return report
                raise AssertionError("Unnoticed drift")
            elif isinstance(step, dict) or step in ("finish", "rollback_batch"):
                limit = step["batches"] if isinstance(step, dict) else 4096
                result = _copy(db, size, limit, step == "rollback_batch")
            else:
                result = dict(status=db.change(step))
            status = db.status()
            if private_run:
                require(status["snapshot_sha256"] == initial["snapshot_sha256"],
                        "Upgrade changed the original ledger")
            report["steps"].append(dict(step=step, **result, **status))
        with db._transaction(write=False):
            db.guard()
            report["evidence"] = evidence(db.legacy())
    finally:
        db.db.close()
    final = report["steps"][-1]
    report["blocked"] = any(s["status"] == "held" for s in report["steps"]) and final["served"] != "route"
    if "timing_receipt" in data:
        receipt = data["timing_receipt"]
        fields(receipt, "elapsed_us snapshot_sha256 run_sha256")
        number(receipt["elapsed_us"], 86_400_000_000)
        run = {k: v for k, v in data.items() if k != "timing_receipt"}
        require(private_run and final["served"] == "route" and receipt["run_sha256"] == digest(run)
                and receipt["snapshot_sha256"] == final["snapshot_sha256"], "Unbound timing sample")
        report["release"] = dict(counts=final["counts"], timing_sample=receipt, clock="caller_monotonic",
                                 versions=[initial["version"], final["version"]], served=final["served"])
    return report


def apply_revision(schema, *, database=None):
    """Apply a fixed expansion, backfill, cutover or reversal. SQL is never an input."""
    raw = encode(schema).encode()
    require(len(raw) <= MAX_INPUT, "Input too large")
    data = json.loads(raw)
    require(isinstance(data, dict) and data.get("retention") == "approved_private",
            "Caller must verify private retention")
    result = dict(input_sha256=sha256(raw).hexdigest(), publication_allowed=False,
                  download_allowed=False, notifications_sent=0, live_coverage=False,
                  warnings=["caller_verifies_source_and_retention", "private_evidence_only"])
    try:
        if database is not None:
            require(data.get("action") == "migrate" and "timing_receipt" not in data,
                    "Only scoped migration is allowed on a supplied ledger")
            detail = _migrate(data, database, False)
        else:
            with TemporaryDirectory() as folder:
                path = Path(folder) / "ledger.sqlite"
                if data.get("action") == "migrate":
                    detail = _migrate(data, path, True)
                else:
                    from .diagnostics import probe
                    detail = probe(data, path)
    except (KeyError, IndexError, AttributeError, TypeError) as exc:
        raise ValueError("Incomplete schema evidence") from exc
    return dict(result, action=data["action"], **detail)
