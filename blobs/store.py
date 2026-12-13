"""Private, single-writer staging and reference service for saved original transfers."""
from copy import deepcopy
from datetime import timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory, NamedTemporaryFile

from budget.model import code, digest, fields, number
from identity.model import MAX_INPUT, encode
from objects.evidence import Evidence, checksum
from objects.report import Delivery, CACHE
from objects.store import Store
from policy.model import require
from transfers.stream import CAP, CHUNK, _html
from validators.metadata import utc, stamp


def _scope(data):
    fields(data, "source_id tenant buyer job")
    return {k: code(v) for k, v in data.items()}


def _body(path):
    with path.open("rb") as handle:
        return handle.read(CAP + 1)


def _admit(m, scope):
    fields(m, "scope source at status mime zone region", "content_length expires_at hold")
    require(_scope(m["scope"]) == scope, "Wrong job")
    number(m["status"], 599, minimum=100)
    if "content_length" in m:
        number(m["content_length"], CAP)
    require(m["zone"] in ("public", "restricted") and isinstance(m["mime"], str)
            and 0 < len(m["mime"]) <= 128, "Invalid response")
    code(m["region"])
    now = utc(m["at"])
    if "expires_at" in m:
        require(utc(m["expires_at"]) > now, "Local retention elapsed")
    if "hold" in m:
        fields(m["hold"], "id until")
        code(m["hold"]["id"])
        require("expires_at" in m and utc(m["hold"]["until"]) > utc(m["expires_at"]),
                "Invalid hold")
    source = Evidence(m["source"])
    meta = source.metadata
    require(source.kind == "original" and all(scope[k] == meta[k] for k in ("source_id", "buyer", "tenant"))
            and source.completed <= now < utc(source.transfer_expires), "Wrong source or time")
    require(source.matches and source.admission(m["at"]) == "eligible"
            and not source.access(m["at"], "public")["purge_required"], "Unjustified acquisition")
    if m["zone"] == "public":
        require(source.access(m["at"], "public")["reason"] == "granted", "Public grant required")
    return source


class _Partition(Store):
    """Use the C045 reference transaction and private grants for one visibility class."""

    def __init__(self, directory):
        directory.mkdir(mode=0o700)
        super().__init__(directory, sqlite3.connect(":memory:"), {}, 600)
        self.locations = {}
        self.handler = Delivery(self, ttl=600)

    def path(self, key):
        return self.locations[key]["path"]

    def attached(self, source):
        row = self.db.execute("SELECT object_key FROM refs WHERE id=?", (source.ref,)).fetchone()
        return row and row[0] == source.key

    def references(self, key):
        return sorted(r for r, source in self.sources.items()
                      if source.key == key and self.state(r) == "active")

    def target(self, region, tier, key):
        folder = self.root / code(region) / tier
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        return folder / key

    def promote(self, source, path, now, region, rollback, trace):
        key = source.key
        if key not in self.locations:
            target = self.target(region, "hot", key)
            path.chmod(0o400)
            os.link(path, target)
            path.unlink()
            self.locations[key] = dict(path=target, region=region, tier="hot", since=now,
                                       replicas=[], quarantine=False, restore=None)
            trace.append("promoted")
        else:
            trace.append("deduplicated")
        require(self.locations[key]["region"] == region, "Region mismatch")
        require(not self.locations[key]["quarantine"] and self.check(key) == "verified"
                and _body(self.path(key)) == source.body, "Unverified installation")
        trace.append("readback_verified")
        status = self._commit(source, now, rollback)
        trace.append(status)
        self.sources[source.ref] = source
        return status


class BlobStore:
    """Private context for one tenant, buyer and job. Use one writer at a time."""

    def __init__(self, scope):
        self._scope = _scope(scope)
        self._dir = None
        self._now = None
        self._count = self._manifest_bytes = self._received = 0
        self._busy = False
        self._records = {}
        self._staging = {}
        self._identities = set()
        self._incidents = []
        self._removals = []
        self._warnings = []
        self._egress = 0

    def __enter__(self):
        require(self._dir is None, "Store already opened")
        self._dir = TemporaryDirectory()
        self._root = Path(self._dir.name)
        self._parts = {zone: _Partition(self._root / zone) for zone in ("public", "restricted")}
        return self

    def __exit__(self, *args):
        for p in self._parts.values():
            p.db.close()
            p.sources.clear()
            p.handler.outputs.clear()
            p.handler.delivered.clear()
        self._dir.cleanup()
        self._parts.clear()
        self._records.clear()
        self._staging.clear()
        self._busy = True

    def _advance(self, at):
        require(self._dir is not None and not self._busy and self._count < 256, "Unavailable")
        utc(at)
        require(not self._now or self._now <= at, "Clock moved backwards")
        self._count += 1
        if at == self._now:
            return
        self._now = at
        expired = []
        for ref, record in self._records.items():
            if record["closed"]:
                continue
            m, p = record["manifest"], record["part"]
            source = p.sources[ref]
            policy = source.access(at, "public")
            if at >= source.transfer_expires or policy["purge_required"] or source.admission(at) != "eligible":
                expired.append((ref, policy["reason"] if policy["purge_required"] else "source_expired"))
            elif "expires_at" in m and at >= m["expires_at"]:
                if "hold" in m and at < m["hold"]["until"]:
                    record["held"] = True
                else:
                    expired.append((ref, "retention_elapsed"))
        for ref, why in expired:
            self._expire(ref, why)

    def _expire(self, ref, reason):
        r = self._records[ref]
        p = r["part"]
        key = p.sources[ref].key
        with p.db:
            p.db.execute("UPDATE refs SET state='collected' WHERE id=?", (ref,))
        self._discard(ref)
        del p.sources[ref]
        r.update(closed=reason, manifest=None, held=False)
        # An unrelated reference may still justify retention of this object.
        deleted = False
        if key in p.locations and not p.references(key):
            place = p.locations.pop(key)
            for path in [place["path"], *place["replicas"]]:
                path.unlink(missing_ok=True)
            deleted = True
        self._removals.append(dict(ref=ref, at=self._now, reason=reason, deleted=deleted))

    def _discard(self, ref):
        if ref in self._staging:
            self._staging.pop(ref)["path"].unlink(missing_ok=True)

    def _register(self, source, m):
        ref, p = source.ref, self._parts[m["zone"]]
        identity = source.metadata["transfer_id"]
        if ref in self._records:
            old = self._records[ref]
            require(not old["closed"] and digest(dict(m, at=None)) == old["fingerprint"], "Reference conflict")
        else:
            require(identity not in self._identities and len(self._records) < 128, "Duplicate or too many references")
            self._identities.add(identity)
            self._records[ref] = dict(part=p, manifest=m, fingerprint=digest(dict(m, at=None)),
                                     closed=None, held=False, binding=source.binding,
                                     zone=m["zone"], url_sha256=checksum(m["source"]["url"].encode()),
                                     retain_until=source.decisions(m["at"])["retain"]["retain_until"])
            p.sources[ref] = source
        return p

    def commit_stream(self, manifest, stream, *, rollback=False):
        """Consume a bounded iterable of bytes. No incomplete observation creates a reference."""
        try:
            raw = encode(manifest).encode()
            self._manifest_bytes += len(raw)
            require(self._manifest_bytes <= MAX_INPUT and type(rollback) is bool, "Invalid manifest")
            m = json.loads(raw)
            source = _admit(m, self._scope)
            self._advance(m["at"])
            p = self._register(source, m)
            self._busy = True
            try:
                return self._consume(p, source, m, stream, rollback)
            finally:
                self._busy = False
        except (KeyError, IndexError, TypeError, AttributeError, ValueError, OSError,
                RecursionError, OverflowError, sqlite3.Error, AssertionError):
            raise ValueError("Invalid manifest, scope or stream") from None

    def _consume(self, p, source, m, stream, rollback):
        ref, at = source.ref, m["at"]
        trace = []
        result = dict(op="commit", at=at, ref=ref, expected_sha256=source.expected,
                      expected_bytes=len(source.body), content_length=m.get("content_length"),
                      http_status=m["status"], parts=0, received=0, trace=trace,
                      committed=False, retry_eligible=False, downloadable=False)
        hasher = sha256()
        path = None

        def finish(status):
            result.update(status=status, sha256=hasher.hexdigest(), staged=ref in self._staging)
            if status not in ("committed", "already_committed"):
                self._warnings.append(dict(ref=ref, at=at, reason=status))
            return result

        if m["status"] != 200:
            return finish("http_error")
        try:
            with NamedTemporaryFile(dir=self._root, delete=False) as stage:
                path = Path(stage.name)
                trace.append("private_staging")
                interrupted = False
                iterator = iter(stream)
                while True:
                    try:
                        chunk = next(iterator)
                    except StopIteration:
                        break
                    except (OSError, EOFError):
                        interrupted = True
                        break
                    require(type(chunk) is bytes and 0 < len(chunk) <= CHUNK and result["parts"] < 1024,
                            "Invalid part")
                    self._received += len(chunk)
                    require(result["received"] + len(chunk) <= CAP and self._received <= 2 * CAP,
                            "Stream too large")
                    stage.write(chunk)
                    hasher.update(chunk)
                    result["received"] += len(chunk)
                    result["parts"] += 1
                stage.flush()
                os.fsync(stage.fileno())
            with path.open("rb") as staged:
                if _html(staged.read(4096), m["mime"].lower()):
                    return finish("login_or_error_body")
            if m["mime"] != source.metadata["transfer_mime"]:
                return finish("mime_mismatch")
            if interrupted:
                if not p.state(ref) and result["received"] and source.body.startswith(_body(path)):
                    self._discard(ref)
                    self._staging[ref] = dict(path=path, parts=result["parts"], bytes=result["received"],
                                              eligible_at=stamp(utc(at) + p.grace))
                    path = None
                result.update(retry_eligible=True)
                return finish("interrupted")
            n = result["received"]
            if n != m.get("content_length", n) or n != len(source.body):
                return finish("truncated" if n < max(m.get("content_length", 0), len(source.body)) else "excess")
            trace.append("length_verified")
            if hasher.hexdigest() != source.expected or _body(path) != source.body:
                return finish("checksum_mismatch")
            trace.append("digest_verified")
            if p.state(ref) == "active":
                status = "already_committed"
            else:
                self._discard(ref)
                status = p.promote(source, path, at, m["region"], rollback, trace)
                if status == "committed":
                    self._records[ref]["manifest"] = m
            result.update(committed=p.state(ref) == "active", downloadable=self._status(ref) == "available")
            return finish(status)
        finally:
            if path is not None:
                path.unlink(missing_ok=True)

    def _inspect(self, p, key):
        place = p.locations[key]
        faults = []
        for number_, path in enumerate([place["path"], *place["replicas"]]):
            try:
                actual = checksum(_body(path))
            except FileNotFoundError:
                actual = None
            if actual is None or "sha256:" + actual != key:
                faults.append(dict(copy=number_, observed_sha256=actual))
        if faults:
            corrupt = any(row["observed_sha256"] is not None for row in faults)
            state = "quarantined" if corrupt or place["quarantine"] else "missing"
            if not place.get("incident") == faults:
                self._incidents.append(dict(at=self._now, expected_sha256=key[7:],
                                            affected_refs=p.references(key), faults=faults, status=state))
                place["incident"] = faults
            place["quarantine"] = state == "quarantined"
            return state
        return "quarantined" if place["quarantine"] else "verified"

    def _status(self, ref):
        r = self._records[ref]
        p = r["part"]
        if r["closed"]:
            return r["closed"]
        if p.state(ref) != "active":
            return "partial" if ref in self._staging else "not_committed"
        source = p.sources[ref]
        if not p.attached(source):
            return "missing_pointer"
        state = self._inspect(p, source.key)
        if state != "verified":
            return state
        place = p.locations[source.key]
        if r["held"]:
            return "held"
        if place["tier"] != "hot":
            return "restoring" if place["restore"] else "cold"
        if r["zone"] == "restricted":
            return "restricted"
        reason = source.access(self._now, "public")["reason"]
        return "available" if reason == "granted" else reason

    def request(self, step, *, deliver=None):
        """Evaluate one scoped public request. Only a trusted Python sink can receive bytes."""
        op = step["op"]
        require(op in ("issue", "redeem", "download") and (deliver is None or callable(deliver)),
                "Invalid request")
        fields(step, "scope op ref at binding" + (" ticket" if op != "download" else ""))
        ref, at = code(step["ref"]), step["at"]
        utc(at)
        if op != "download":
            code(step["ticket"])
        record = self._records.get(ref)
        if (_scope(step["scope"]) != self._scope or not record
                or code(step["binding"]) != record["binding"]):
            reason = "scope_denied"
        else:
            self._advance(at)
            reason = self._status(ref)
        if reason != "available":
            return dict(op=op, ref=ref, at=at, allowed=False, reason=reason,
                        bytes=0, signed=False, expires=None, cache_control=CACHE)
        p = record["part"]
        handler = p.handler
        action = dict(step, audience="public")
        del action["scope"]
        result = handler.request(action, at)
        if result["signed"]:
            # C045 already clips at known policy changes. Also cap at this store's local expiry.
            ticket = step["ticket"]
            claims, _ = handler.tickets[ticket]
            ends = [result["expires"], p.sources[ref].transfer_expires]
            if "expires_at" in record["manifest"]:
                ends.append(record["manifest"]["expires_at"])
            claims["expires"] = result["expires"] = min(ends)
            handler.tickets[ticket] = claims, handler._sign(claims)
        if handler.outputs:
            _, body = handler.outputs.pop()
            handler.delivered.clear()
            self._egress += len(body)
            if deliver:
                deliver(ref, body)
        return dict(op=op, ref=ref, at=at, **result)

    def action(self, step):
        """Apply a local operator action or a documented private failure drill."""
        op = step["op"]
        if op in ("issue", "redeem", "download"):
            return self.request(step)
        extra = {"move": "region", "replicate": "copies", "damage": "copy",
                 "lose": "", "detach": "", "recover": "sha256", "scrub": "",
                 "transition": "after_days", "restore_start": "", "restore_finish": "",
                 "retention": "", "orphans": "", "clean": "", "ages": "",
                 "egress": "meter_id outbound_bytes paise_per_gb"}
        require(op in extra and _scope(step["scope"]) == self._scope, "Unknown operation or scope")
        whole = op in ("orphans", "clean", "ages", "egress")
        fields(step, "scope op at " + extra[op] + ("" if whole else " ref binding"))
        if not whole:
            ref = code(step["ref"])
            r = self._records[ref]
            require(code(step["binding"]) == r["binding"], "Incorrect document")
        at = step["at"]
        self._advance(at)
        if whole:
            return dict(op=op, at=at, **self._inventory_action(step))
        event = dict(op=op, at=at, ref=ref)
        if op == "retention":
            # Receipts are caller-owned. Keep the enforcement record private.
            hold = deepcopy(r["manifest"]["hold"]) if r["held"] else None
            return dict(event, status=self._status(ref), hold=hold, retained=not r["closed"])
        p = r["part"]
        require(not r["closed"] and p.state(ref) == "active", "Active reference required")
        source = p.sources[ref]
        key = source.key
        place = p.locations[key]
        path = place["path"]
        if op == "detach":
            require(p.attached(source), "No attached pointer")
            with p.db:
                p.db.execute("UPDATE refs SET object_key='' WHERE id=?", (ref,))
        elif op == "recover":
            require(not p.attached(source) and step["sha256"] == source.expected
                    and self._inspect(p, key) == "verified" and _body(path) == source.body,
                    "Unverified recovery")
            with p.db:
                p.db.execute("UPDATE refs SET object_key=? WHERE id=?", (key, ref))
            event.update(reattached=source.expected, refetched=False)
        elif op == "lose":
            path.unlink()
        elif op == "damage":
            item = number(step["copy"], len(place["replicas"]), minimum=0)
            target = [path, *place["replicas"]][item]
            # Flip a byte on this private disposable test copy only.
            target.chmod(0o600)
            with target.open("r+b") as f:
                value = f.read(1)[0]
                f.seek(0)
                f.write(bytes([value ^ 1]))
                f.flush()
                os.fsync(f.fileno())
            target.chmod(0o400)
            return dict(event, changed_copy=item)
        elif op == "scrub":
            event.update(integrity=self._inspect(p, key))
        else:
            require(p.attached(source) and self._inspect(p, key) == "verified", "Unsafe object")
            if op == "replicate":
                require(not place["replicas"], "Already replicated")
                for i in range(number(step["copies"], 2)):
                    copy = path.with_name(path.name + f".{i+1}")
                    with copy.open("xb") as f:
                        f.write(_body(path))
                    copy.chmod(0o400)
                    place["replicas"].append(copy)
                event.update(copies=1 + len(place["replicas"]))
            else:
                require(not place["replicas"], "Relocate only single copies")
                region, tier = place["region"], place["tier"]
                if op == "move":
                    region = code(step["region"])
                elif op == "transition":
                    age = (utc(at) - utc(place["since"])).days
                    event.update(age_days=age, eligible=age >= number(step["after_days"], 36500))
                    if event["eligible"]:
                        tier = "cold"
                elif op == "restore_start":
                    require(tier == "cold" and place["restore"] is None, "Not cold or already restoring")
                    place["restore"] = at
                elif op == "restore_finish":
                    require(tier == "cold" and place["restore"] is not None, "No restore in progress")
                    duration = int((utc(at) - utc(place["restore"])).total_seconds())
                    event.update(started_at=place["restore"], duration_seconds=duration,
                                 restored_sha256=checksum(_body(path)))
                    place["restore"] = None
                    tier = "hot"
                target = p.target(region, tier, key)
                if target != path:
                    os.link(path, target)
                    path.unlink()
                    place.update(path=target, tier=tier, region=region)
                event.update(region=place["path"].parent.parent.name, tier=place["path"].parent.name)
        return dict(event, status=self._status(ref))

    def _inventory_action(self, step):
        op, at = step["op"], step["at"]
        if op in ("orphans", "clean"):
            candidates = sorted(ref for ref, row in self._staging.items() if row["eligible_at"] <= at)
            removed = []
            if op == "clean":
                for ref in candidates:
                    self._discard(ref)
                    removed.append(ref)
            return dict(candidates=candidates, reclaimed=removed)
        if op == "ages":
            ages = [(utc(at) - utc(place["since"])).days
                    for p in self._parts.values() for key, place in p.locations.items()
                    if place["path"].is_file() and p.references(key)]
            return dict(under_one_day=ages.count(0), one_day_or_more=len(ages)-ages.count(0))
        size = number(step["outbound_bytes"], 10**15, minimum=0)
        rate = number(step["paise_per_gb"], 10**8, minimum=0)
        return dict(meter_id=code(step["meter_id"]), outbound_bytes=size,
                    paise_per_gb=rate, cost_paise=(size * rate + 500_000_000) // 10**9,
                    basis="supplied_decimal_GB_meter")

    def report(self):
        """Recheck every active file before reporting. No URLs, tickets or bytes are emitted."""
        require(self._now and not self._busy, "No active store")
        ledger = []
        objects = []
        for zone, p in self._parts.items():
            for row in p.ledger():
                ref = row["id"]
                status = self._status(ref)
                place = p.locations.get(row["key"])
                scope = row["scope"]
                record = self._records[ref]
                m = record["manifest"]
                ledger.append(dict(ref=ref, zone=zone, status=status, downloadable=status == "available",
                                   sha256=row["digest"], bytes=row["bytes"], role=scope["role"],
                                   tender=scope["tender_id"], document=scope["document_id"],
                                   revision=scope["revision_id"], lot=scope["lot_id"], binding=row["binding"],
                                   policy_sha256=row["policy_sha256"], transfer_id=row["transfer_id"],
                                   captured_at=row["captured_at"], acquired_at=row["acquired_at"],
                                   name=row["name"], url_sha256=record["url_sha256"], source_key=scope["source_key"],
                                   transfer_grant=row["transfer_grant"], mime=row["transfer_mime"],
                                   capture_grant=row["capture_grant"], initial_retain_until=record["retain_until"],
                                   hold=m.get("hold") if m else None, region=place["region"] if place else None))
            for key, place in sorted(p.locations.items()):
                objects.append(dict(zone=zone, sha256=key[7:], region=place["region"], tier=place["tier"],
                                    integrity=self._inspect(p, key), since=place["since"],
                                    copies=sum(path.is_file() for path in [place["path"], *place["replicas"]]),
                                    immutable=place["path"].is_file() and not bool(place["path"].stat().st_mode & 0o222),
                                    refs=p.references(key)))
        staging = [dict(ref=ref, **{k: v for k, v in row.items() if k != "path"})
                   for ref, row in sorted(self._staging.items())]
        return json.loads(encode(dict(scope=self._scope, as_of=self._now, ledger=ledger, objects=objects,
                                      staging=staging, incidents=self._incidents, warnings=self._warnings,
                                      removals=self._removals, delivered_bytes=self._egress,
                                      network_started=False, publication_allowed=False)))


def commit_stream(manifest, stream):
    """Check one original in a fresh private store and return its receipt."""
    require(isinstance(manifest, dict) and "scope" in manifest, "Missing manifest")
    with BlobStore(manifest["scope"]) as store:
        receipt = store.commit_stream(manifest, stream)
        return dict(receipt, inventory=store.report())
