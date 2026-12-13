"""Recover private history, replay original evidence and check every affected lot revision."""
from base64 import b64decode
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from blobs import BlobStore
from budget.model import code, fields
from identity.model import encode
from policy.model import require
from revisions import Ledger
from revisions.model import digest
from schemas import read_snapshot
from transfers.stream import CHUNK

from .checks import items, sha


def _inventory(db):
    events = [list(r) for r in db.execute("SELECT * FROM history ORDER BY scope,number")]
    alerts = [list(r) for r in db.execute("SELECT * FROM outbox ORDER BY scope,event,watcher,channel")]
    return dict(revisions=len(events), alerts=len(alerts), sha256=digest([events, alerts]))


def _recover(p, root):
    backup, tail, scope = p["backup"], p["tail"], p["scope"]
    old = items(backup["requests"], 32, 1)
    wal = items(tail["wal"], 32)
    target = old[0]["scope"]
    for row in old + wal:
        profile = row["panel"]["invitation"]["delivery"]["profile"]
        require(row["scope"] == target and
                all(scope[k] == profile[k] for k in ("source_id", "tenant", "buyer")),
                "Unexpected ledger scope")
    migrated = root / "restored.sqlite"
    with Ledger(root / "snapshot.sqlite") as source, Ledger(migrated) as isolated:
        for request in old:
            event = source.publish(request)
            require(event["known_at"] <= backup["at"], "Future record in snapshot")
        before = _inventory(source.db)
        source.db.backup(isolated.db)
        require(_inventory(isolated.db) == before, "Backup copy mismatch")
        for request in wal:
            event = isolated.publish(request)
            require(event["known_at"] <= tail["through"] and
                    (event["revision"] <= before["revisions"] or event["known_at"] > backup["at"]),
                    "Unbound replay time")
        after = _inventory(source.db)
        require(before == after, "Source modified")
    snapshot = read_snapshot(migrated, [target])
    require(snapshot["alerts"] and all(r["state"] == "pending" for r in snapshot["alerts"]),
            "Expected recoverable pending alerts")
    stats = dict(source_before=before, source_after=after, isolated=True, ledger_sha256=digest(snapshot),
                 revisions=len(snapshot["events"]), pending=len(snapshot["alerts"]),
                 deduplicated=len(old) + len(wal) - len(snapshot["events"]))
    return stats, snapshot


def _objects(p):
    scope, backup, tail = p["scope"], p["backup"], p["tail"]
    refs, versions = {}, {"checkpoint": [], "post_checkpoint": []}
    with BlobStore(scope) as store:
        for cohort, manifests in (("checkpoint", backup["files"]), ("post_checkpoint", tail["newer"])):
            for m in sorted(items(manifests, 32), key=lambda x: (x["at"], x["source"]["id"])):
                ref = code(m["source"]["id"])
                require(ref not in refs and m["at"] <= p["operations"]["clock"]["attachments"] and
                        (m["at"] <= backup["at"]) == (cohort == "checkpoint"), "Object clock or identity")
                body = b64decode(m["source"]["body_b64"], validate=True)
                receipt = store.commit_stream(m, (body[i:i+CHUNK] for i in range(0, len(body), CHUNK)))
                require(receipt["committed"], "Object restore failed")
                refs[ref] = m["source"]["transfer"]["locator"]["lot"]
                versions[cohort].append(ref)
        store.action(dict(op="ages", scope=scope, at=tail["through"]))
        report = store.report()
        require(not report["incidents"] and not report["removals"] and not report["staging"]
                and len(report["ledger"]) == len(refs), "Incomplete or expired object inventory")
        records = {r["ref"]: dict(r, printed_lot=refs[r["ref"]]) for r in report["ledger"]}
    return versions, records


def _reconcile(links, objects, events, at, issues):
    samples = {}
    for link in items(links):
        fields(link, "request request_sha256 file deadline boq_sha256")
        sha(link["request_sha256"])
        sha(link["boq_sha256"])
        require(code(link["request"]) not in samples and code(link["file"]), "Repeated sample")
        samples[link["request"]] = link
    expected_files = {s["file"] for s in samples.values()}
    missing = sorted(expected_files - objects.keys())
    orphaned = sorted(objects.keys() - expected_files)
    if missing or orphaned:
        issues.append("file_inventory_gap")
    checks = []
    for event in events:
        scope = event["scope"]
        sample = samples.pop(event["id"], {})
        ref = sample.get("file")
        obj = objects.get(ref)
        facts = event["facts"]
        boq = facts["boq"]
        url_hash = sha256(boq["url"].encode()).hexdigest()
        valid = bool(obj and obj["source_key"] == scope["source_key"] and obj["tender"] == scope["tender_id"]
                     and obj["printed_lot"] == scope["lot"] and obj["role"] == "boq"
                     and obj["status"] == "available" and obj["zone"] == "public" and obj["downloadable"]
                     and obj["url_sha256"] == url_hash and obj["sha256"] == sample["boq_sha256"]
                     and sample["request_sha256"] == event["request_sha256"]
                     and sample["deadline"] == facts["deadline"] == event["citations"]["deadline"]["value"]
                     and (event["known_at"] > at or obj["acquired_at"] <= at))
        checks.append(dict(request=event["id"], request_sha256=event["request_sha256"],
                           revision=event["revision"], event=event["event_id"], deadline=facts["deadline"],
                           zone=event["zone"]["name"], file=ref, boq_version=boq["version"],
                           access=boq["access"], url_sha256=url_hash, verified=valid,
                           deadline_receipt=event["citations"]["deadline"]["receipt"]["sha256"],
                           boq_sha256=obj["sha256"] if obj else None,
                           expected_sha256=sample.get("boq_sha256"), warnings=event["warnings"]))
    mismatched = sum(not row["verified"] for row in checks) + len(samples) + len(orphaned)
    if mismatched:
        issues.append("mismatched_links")
    return dict(checked=checks, mismatched_links=mismatched, missing_versions=missing,
                unlinked_files=orphaned, unknown_requests=sorted(samples))


def rebuild(events, links):
    """Rebuild from an empty local index and verify all revision lookups."""
    rows = []
    with closing(sqlite3.connect(":memory:")) as index:
        index.execute("CREATE TABLE lot(ref TEXT, lot TEXT, version INTEGER, data TEXT,"
                      "PRIMARY KEY(ref,lot,version))")
        initial = index.execute("SELECT count(*) FROM lot").fetchone()[0]
        for event, checked in zip(events, links["checked"], strict=True):
            ref, lot, rev = event["reference"], event["scope"]["lot"], event["revision"]
            record = dict(reference=ref, lot=lot, revision=rev, event=event["event_id"],
                          deadline=event["facts"]["deadline"], boq_sha256=checked["boq_sha256"])
            rows.append(record)
            index.execute("INSERT INTO lot VALUES (?,?,?,?)", (ref, lot, rev, encode(record)))
        for item in rows:
            found = index.execute("SELECT data FROM lot WHERE ref=? AND lot=? AND version=?",
                                  (item["reference"], item["lot"], item["revision"])).fetchone()
            require(found and found[0] == encode(item), "Index mismatch")
        require(index.execute("SELECT count(*) FROM lot").fetchone()[0] == len(events), "Index count")
    return dict(initial=initial, rebuilt=len(rows), sampled_revisions=[r["revision"] for r in rows],
                documents=rows, sha256=digest(rows))


def recover(p, issues):
    versions, objects = _objects(p)
    with TemporaryDirectory() as scratch:
        stats, snapshot = _recover(p, Path(scratch))
    events = snapshot["events"]
    links = _reconcile(p["tail"]["links"], objects, events, p["backup"]["at"], issues)
    search = rebuild(events, links)
    return dict(database=stats, versions=versions, evidence=links, search=search,
                objects_sha256=digest(objects)), snapshot
