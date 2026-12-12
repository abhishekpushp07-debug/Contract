"""Local immutable files with transactional, separately scoped references."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import file_digest
import json
import os
import sqlite3
from tempfile import NamedTemporaryFile
from threading import Barrier, Lock

from budget.model import fields
from identity.model import encode
from policy.model import require
from transfers.stream import unpack, CAP
from validators.metadata import utc, stamp
from .evidence import checksum, object_key


class Store:
    def __init__(self, directory, db, sources, grace):
        self.root = directory / "bodies"
        self.root.mkdir(mode=0o700)
        self.db = db
        self.lock = Lock()
        self.db.execute("""CREATE TABLE refs(
            id TEXT PRIMARY KEY, object_key TEXT NOT NULL,
            metadata TEXT NOT NULL, state TEXT NOT NULL)""")
        self.sources = sources
        self.grace = timedelta(seconds=grace)
        self.staged = {}
        self.offline = False
        self.deletions = []

    def ledger(self):
        rows = self.db.execute("SELECT metadata, state FROM refs ORDER BY id")
        return [dict(json.loads(meta), state=state) for meta, state in rows]

    def state(self, ref):
        row = self.db.execute("SELECT state FROM refs WHERE id = ?", (ref,)).fetchone()
        return row[0] if row else None

    def withdraw(self, ref):
        require(self.state(ref) == "active", "Missing active reference")
        with self.db:
            self.db.execute("UPDATE refs SET state = 'withdrawn' WHERE id = ?", (ref,))
        return dict(state="withdrawn")

    def path(self, key):
        return self.root / object_key(key)

    def check(self, key):
        if self.offline:
            return "temporarily_unavailable"
        try:
            with self.path(key).open("rb") as stream:
                observed = file_digest(stream, "sha256").hexdigest()
        except FileNotFoundError:
            return "missing"
        return "verified" if "sha256:" + observed == key else "corrupt"

    def _install(self, key, body, barrier=None):
        """Never replace a key, even if a prior worker won the race."""
        with NamedTemporaryFile(dir=self.root.parent) as tmp:
            tmp.write(body)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.fchmod(tmp.fileno(), 0o400)
            if barrier:
                barrier.wait(timeout=10)
            created = False
            try:
                os.link(tmp.name, self.path(key))
                created = True
            except FileExistsError:
                pass
            result = self.check(key)
            if result != "verified" and created:
                self.path(key).unlink()
            return result

    def _commit(self, source, now, rollback):
        metadata = dict(source.metadata, acquired_at=now)
        insert = "INSERT INTO refs VALUES(?, ?, ?, 'active')"
        params = (source.ref, source.key, encode(metadata))
        with self.lock:
            try:
                with self.db:
                    self.db.execute(insert, params)
                    if rollback:
                        # Inject a constraint failure after the first insert.
                        self.db.execute(insert, params)
            except sqlite3.IntegrityError:
                require(rollback and self.state(source.ref) is None, "Reference conflict")
                return "rolled_back"
        return "committed"

    def acquire(self, step, now):
        fields(step, "op at refs", "fault readback_b64 target")
        refs = step["refs"]
        require(isinstance(refs, list) and 1 <= len(refs) <= 4 and len(set(refs)) == len(refs)
                and all(not self.state(r) for r in refs), "Invalid acquisition")
        require(len(refs) == 1 or len(step) == 3, "Invalid concurrent fault")
        require("fault" not in step or step["fault"] == "rollback", "Unknown fault")
        candidates = [self.sources[r] for r in refs]
        rows = []
        for source in candidates:
            reason = source.admission(now)
            if self.offline:
                reason = "temporarily_unavailable"
            if "target" in step and object_key(step["target"]) != source.key:
                reason = "immutable_key"
            rows.append(dict(id=source.ref, key=source.key, digest=source.claim,
                             algorithm=source.algorithm, transfer_id=source.metadata["transfer_id"],
                             status=reason, committed=False))
        workers = [i for i, row in enumerate(rows) if row["status"] == "eligible"]
        barrier = Barrier(len(workers)) if len(workers) > 1 else None

        def promote(index):
            source, row = candidates[index], rows[index]
            data = source.body
            if "readback_b64" in step:
                require(not self.path(source.key).exists(), "Fault requires a fresh key")
                data = unpack(step["readback_b64"], CAP)
            status = self._install(source.key, data, barrier)
            row["readback"] = status
            if status == "verified":
                status = self._commit(source, now, step.get("fault") == "rollback")
            row.update(status=status, committed=status == "committed")

        if barrier:
            with ThreadPoolExecutor(max_workers=len(workers)) as pool:
                list(pool.map(promote, workers))
        elif workers:
            promote(workers[0])
        return dict(promotions=rows, concurrent=bool(barrier), inventory=self.inventory(now))

    def abandon(self, ref, now):
        source = self.sources[ref]
        require(not self.offline and ref not in self.staged and not self.state(ref)
                and source.admission(now) == "eligible", "Cannot stage object")
        with NamedTemporaryFile(dir=self.root.parent, delete=False) as tmp:
            tmp.write(source.body)
        deadline = min(stamp(utc(now) + self.grace),
                       source.decisions(now)["retain"]["retain_until"])
        self.staged[ref] = tmp.name, deadline
        return dict(staged=ref, eligible_at=deadline)

    def clean(self, now):
        removed = []
        for ref, (path, deadline) in list(self.staged.items()):
            if not self.offline and (now >= deadline or self.sources[ref].admission(now) != "eligible"):
                os.unlink(path)
                removed.append(ref)
                del self.staged[ref]
        return dict(dispatched=bool(removed), removed=removed, pending=sorted(self.staged))

    def retention(self, key, now):
        reasons = []
        for ref, in self.db.execute(
                "SELECT id FROM refs WHERE object_key=? AND state='active' ORDER BY id", (key,)):
            d = self.sources[ref].decisions(now)["retain"]
            if d["status"] == "allow":
                reasons.append(dict(id=ref, until=d["retain_until"], grant_version=d["snapshot"],
                                    rules=d["active"]))
        return dict(justifications=reasons, until=max((r["until"] for r in reasons), default=None))

    def inventory(self, now):
        if self.offline:
            return dict(status="temporarily_unavailable", objects=None, missing=None, orphans=None)
        known = {r["key"] for r in self.ledger() if r["state"] != "collected"}
        found = {p.name for p in self.root.iterdir()}
        objects = [dict(key=k, algorithm="sha256", bytes=self.path(k).stat().st_size,
                        integrity=self.check(k), retention=self.retention(k, now))
                   for k in sorted(found)]
        return dict(status="checked", objects=objects, missing=sorted(known - found),
                    orphans=sorted(found - known))

    def collect(self, key, now):
        if self.offline:
            return dict(dispatched=False, reason="temporarily_unavailable")
        retention = self.retention(key, now)
        if retention["justifications"]:
            return dict(dispatched=False, reason="retained", retention=retention)
        if not self.path(key).is_file():
            return dict(dispatched=False, reason="missing")
        self.path(key).unlink()
        with self.db:
            self.db.execute("UPDATE refs SET state='collected' WHERE object_key=?", (key,))
        self.deletions.append(dict(key=key, at=now, reason="no_lawful_reference"))
        return dict(dispatched=True, reason="deleted", retention=retention)

    def restore(self, step, now):
        fields(step, "op at ref body_b64 algorithm digest")
        source = self.sources[step["ref"]]
        body = unpack(step["body_b64"], CAP)
        actual = checksum(body)
        row = dict(digest=actual, key=source.key, verified=False)
        persisted = next((r for r in self.ledger() if r["id"] == source.ref), None)
        if self.offline:
            reason = "temporarily_unavailable"
        elif not persisted or persisted["state"] != "active" or source.admission(now) != "eligible":
            reason = "unjustified"
        elif not (step["algorithm"] == persisted["algorithm"] == "sha256"
                  and step["digest"] == persisted["digest"] == actual == source.expected
                  and persisted["key"] == source.key):
            reason = "checksum_mismatch"
        else:
            reason = self._install(source.key, body)
            row["verified"] = reason == "verified"
        return dict(row, reason=reason)
