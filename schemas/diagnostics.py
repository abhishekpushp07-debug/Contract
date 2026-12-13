"""Isolated compatibility and transaction probes. No operator ledger is touched."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import os
import re
import sqlite3
from threading import Barrier
from time import monotonic

from identity import Ledger as Identities
from network.rules import identifier
from policy.model import fields, require
from revisions import Ledger
from revisions.model import digest, stream
from .runner import evidence, number, seed
from .store import Store


def _identity(data):
    fields(data, "action retention deliveries", "document")
    with Identities() as ids:
        ids.apply(dict(deliveries=data["deliveries"]))
        db = ids._db
        before = ids.snapshot()
        try:
            db.execute("UPDATE observations SET event='replacement' WHERE seq=1")
        except sqlite3.IntegrityError as err:
            require(str(err) == "Immutable binding", "Unexpected write failure")
            db.rollback()
        else:
            raise AssertionError("Observation update succeeded")
        result = ids.snapshot()
        require(result == before, "Evidence was overwritten")
        observations = result["observations"]
        out = dict(natural_keys=[dict(tender_id=row["tender_id"], record_id=row["record_id"],
                                     buyer=row["profile"]["buyer"], tenant=row["profile"]["tenant"],
                                     source_key=row["profile"]["source_key"])
                                 for row in observations],
                   observations=observations, immutable=True, warnings_identity=result["warnings"])
        if "document" in data:
            ref = data["document"]
            fields(ref, "id tender_id")
            identifier(ref["id"])
            identifier(ref["tender_id"])
            db.execute("CREATE TABLE docs(id TEXT PRIMARY KEY, tender TEXT NOT NULL "
                       "REFERENCES opportunities(tender_id))")
            try:
                with db:
                    db.execute("INSERT INTO docs VALUES (?,?)", (ref["id"], ref["tender_id"]))
            except sqlite3.IntegrityError as err:
                require(err.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY, "Wrong constraint")
                out["binding"] = "foreign_key_rejection"
            else:
                out["binding"] = "accepted"
            out["documents"] = db.execute("SELECT count(*) FROM docs").fetchone()[0]
        return out


def _crash(path, request, *, after_commit=False):
    # Enter with no live connections. Die after the event write and before
    # inserting its first intent, without Python cleanup or SQLite close.
    pid = os.fork()
    if not pid:
        try:
            ledger = Ledger(path)
            if after_commit:
                ledger.publish(request)
                os._exit(74)  # caller never received acknowledgement
            ledger.db.create_function("power_loss", 0, lambda: os._exit(73))
            ledger.db.execute("""CREATE TEMP TRIGGER interrupt BEFORE INSERT ON outbox
                                 BEGIN SELECT power_loss(); END""")
            ledger.publish(request)
        except BaseException:
            os._exit(1)
        os._exit(2)
    require(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == (74 if after_commit else 73),
            "Crash point not reached")


def _race(path, candidates):
    require(candidates[0]["scope"] == candidates[1]["scope"] and
            candidates[0]["id"] != candidates[1]["id"] and
            candidates[0]["prior"] == candidates[1]["prior"], "Expected competing requests")
    ready = Barrier(2, timeout=10)

    def writer(request):
        with Ledger(path) as ledger:
            ready.wait()
            try:
                ledger.publish(request)
            except ValueError as exc:
                require(str(exc) == "Stale prior revision", "Unexpected race failure")
                return "stale"
            return "committed"

    with ThreadPoolExecutor(max_workers=2) as pool:
        return sorted(pool.map(writer, candidates))


def _isolation(path, request):
    with Ledger(path) as reader, Ledger(path) as writer:
        db = reader.db
        require(db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal", "WAL unavailable")

        def facts():
            return [list(r) for r in db.execute(
                "SELECT h.number,count(o.watcher) FROM history h LEFT JOIN outbox o "
                "ON o.scope=h.scope AND o.event=h.event WHERE h.scope=? GROUP BY h.number "
                "ORDER BY h.number", (stream(request["scope"]),))]

        with reader._transaction(write=False):
            before = facts()
            writer.publish(request)
            during = facts()
        return dict(isolation="WAL snapshot", before=before, same_transaction=during, after=facts())


def _timeout(path, budget):
    with Ledger(path) as owner, Ledger(path) as other, owner._transaction():
        other.db.execute(f"PRAGMA busy_timeout={budget}")
        start = monotonic()
        try:
            other.db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as err:
            elapsed = (monotonic() - start) * 1000
            require(err.sqlite_errorcode == sqlite3.SQLITE_BUSY and owner.db.in_transaction,
                    "Expected a held writer")
            return dict(timeout_ms=other.db.execute("PRAGMA busy_timeout").fetchone()[0],
                        held_through_budget=elapsed >= budget, writer="busy", retries=0)
        raise AssertionError("Unexpected second writer")


def _transactions(data, path):
    mode = data["action"]
    fields(data, "action retention requests" + (" timeout_ms" if mode == "lock" else ""))
    requests = data["requests"]
    require(isinstance(requests, list) and requests, "Missing requests")
    number(len(requests), 256)
    reserve = {"crash": 1, "race": 2, "snapshot": 1, "retry_after_timeout": 1}.get(mode, 0)
    require(len(requests) >= reserve, "Missing candidate")
    prefix = requests[:len(requests)-reserve]
    if prefix:
        seed(path, prefix)
    else:
        with Ledger(path):
            pass
    scope = requests[-1]["scope"]
    require(all(r["scope"] == scope for r in requests), "Use one stream for a transaction probe")
    report = dict(scope=scope)
    if mode == "crash":
        _crash(path, requests[-1])
        report["interrupted"] = "before_outbox_insert"
    elif mode == "retry_after_timeout":
        _crash(path, requests[-1], after_commit=True)
        with Ledger(path) as reopened:
            original = reopened.timeline(scope)[-1]
            replay = reopened.publish(requests[-1])
            report.update(acknowledgement="lost", original=original["event_id"],
                          retried=replay["event_id"])
    elif mode == "race":
        report["writers"] = _race(path, requests[-2:])
    elif mode == "snapshot":
        report.update(_isolation(path, requests[-1]))
    elif mode == "lock":
        report.update(_timeout(path, number(data["timeout_ms"], 2000)))
    with Ledger(path) as ledger:
        timeline = ledger.timeline(scope)
        audit = ledger.audit(scope)
    report.update(revisions=[r["revision"] for r in timeline], alerts=audit["eligible"],
                  pending=sum(d["state"] == "pending" for d in audit["deliveries"]))
    if mode == "publish":
        committed = {row["id"]: row["event_id"] for row in timeline}
        report["receipts"] = [committed[r["id"]] for r in requests]
        report["evidence"] = evidence(dict(events=timeline))
    if mode == "race":
        # Either writer can win. Report the stable predecessor chain and
        # verify the actual winner inside the audit, independent of scheduling.
        require(timeline[-1]["id"] in {r["id"] for r in requests[-2:]}, "No race winner")
        report["prior_events"] = [e["event_id"] for e in timeline[:-1]]
        report["predecessor"] = timeline[-1]["predecessor"]
    return report


def _associations(db, refs):
    require(isinstance(refs, list), "Expected references")
    number(len(refs), 512)
    db.execute("CREATE TEMP TABLE retained(id TEXT,scope TEXT,revision INTEGER,sha TEXT,"
               "PRIMARY KEY(scope,id,revision))")
    for ref in refs:
        fields(ref, "id scope revision sha256")
        identifier(ref["id"])
        require(re.fullmatch("[0-9a-f]{64}", ref["sha256"]), "Invalid file digest")
        db.execute("INSERT INTO retained VALUES(?,?,?,?)",
                   (ref["id"], stream(ref["scope"]), number(ref["revision"], 256), ref["sha256"]))
    query = ("SELECT f.id,f.scope,f.revision,f.sha FROM retained f LEFT JOIN history h "
             "ON h.scope=f.scope AND h.number=f.revision WHERE h.event IS NULL "
             "ORDER BY f.scope,f.id,f.revision")
    return dict(orphans=[dict(row) for row in db.execute(query)], checked=len(refs))


def _partition(db, events, ranges):
    require(isinstance(ranges, list), "Expected ranges")
    number(len(ranges), 24)
    ids = set()
    previous = None
    parts = []
    retained = []
    for index, span in enumerate(ranges):
        fields(span, "start end retire")
        start, end = span["start"], span["end"]
        require(type(span["retire"]) is bool and date.fromisoformat(start).isoformat() == start
                and date.fromisoformat(end).isoformat() == end and start < end
                and (previous is None or start >= previous), "Invalid or overlapping ranges")
        previous = end
        table = f"segment_{index}"
        db.execute(f"CREATE TEMP TABLE {table}(event TEXT PRIMARY KEY,day TEXT,receipt TEXT)")
        for row in events:
            if start <= row["effective_on"] < end:
                db.execute(f"INSERT INTO {table} VALUES(?,?,?)",
                           (row["event_id"], row["effective_on"], digest(row["citations"])))
                ids.add(row["event_id"])
        count = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        if span["retire"]:
            retained.extend(dict(r) for r in db.execute(f"SELECT * FROM {table} ORDER BY day,event"))
            db.execute(f"DROP TABLE {table}")
        parts.append(dict(span, rows=count, status="retired" if span["retire"] else "active"))
    require(len(ids) == len(events), "Range missing for a revision")
    return dict(parts=parts, retained=retained,
                protected=db.execute("SELECT count(*) FROM history").fetchone()[0])


def probe(data, path):
    mode = data.get("action")
    if mode == "identity":
        return _identity(data)
    if mode in ("publish", "crash", "race", "snapshot", "lock", "retry_after_timeout"):
        return _transactions(data, path)
    if mode in ("partition", "audit_files"):
        fields(data, "action retention requests " + ("ranges" if mode == "partition" else "files"))
        targets = seed(path, data["requests"])
        with Store(path, targets) as store, store._transaction():
            store.guard()
            original = store.legacy()
            if mode == "partition":
                detail = _partition(store.db, original["events"], data["ranges"])
            else:
                detail = _associations(store.db, data["files"])
            require(store.legacy() == original, "Changed original ledger")
            return dict(detail, evidence=evidence(original))
    if mode == "benchmark":
        from .plans import measure
        return measure(data)
    raise ValueError("Unknown operation")
