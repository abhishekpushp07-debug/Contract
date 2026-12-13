"""Restart a verified private job with operator-pinned, exclusive C045 snapshot files."""
from contextlib import contextmanager
import json
import os

from budget.model import digest
from identity.model import MAX_INPUT, encode
from objects.evidence import checksum, object_key
from objects.snapshot import _directory, _write, _read, LEDGER, MARKER
from policy.model import require
from transfers.stream import CAP, CHUNK
from validators.metadata import utc
from .store import BlobStore, _body, _scope


def save_checkpoint(store, destination, *, at):
    """Write only healthy hot originals. The operator keeps the manifest set and pin apart."""
    store._advance(at)
    report = store.report()
    rows = report["ledger"]
    require(rows and len(rows) == len(store._records) and not report["staging"]
            and not report["incidents"] and not report["removals"], "Incomplete store")
    deadline = []
    references = []
    bodies = {}
    for row in sorted(rows, key=lambda r: (r["acquired_at"], r["ref"])):
        ref = row["ref"]
        record = store._records[ref]
        m, p = record["manifest"], record["part"]
        source = p.sources[ref]
        loc = p.locations[source.key]
        require(row["status"] in ("available", "restricted") and not loc["replicas"]
                and m["region"] == row["region"] and m["at"] == row["acquired_at"],
                "Only unmodified hot originals can be saved")
        limit = source.access(at, "public")["limit"]
        deadline.extend([source.transfer_expires, source.decisions(at)["retain"]["retain_until"]])
        if limit:
            deadline.append(limit)
        if "expires_at" in m:
            deadline.append(m["expires_at"])
        name = m["zone"] + "-" + source.expected
        if name not in bodies:
            body = _body(p.path(source.key))
            require(body == source.body and checksum(body) == source.expected, "Readback failed")
            bodies[name] = body
        references.append(dict(ref=ref, object=name, manifest_sha256=digest(m)))
    payload = dict(format="blobs-v1", recorded_at=at, scope=store._scope, refs=references,
                   verify_before=min(deadline))
    require(at < payload["verify_before"], "Expired checkpoint")
    raw = encode(payload).encode()
    pin = checksum(raw)
    with _directory(destination, create=True) as folder:
        for name, body in bodies.items():
            _write(folder, name, body)
        _write(folder, LEDGER, raw)
        os.fsync(folder)
        _write(folder, MARKER, pin.encode())
        os.fsync(folder)
    return dict(sha256=pin, verify_before=payload["verify_before"],
                objects=len(bodies), references=len(references), publication_allowed=False)


@contextmanager
def restore_checkpoint(destination, manifests, *, scope, expected_sha256, at):
    """Validate the job and all installed bytes before exposing any restored context."""
    object_key("sha256:" + expected_sha256)
    require(isinstance(manifests, list) and len(encode(manifests).encode()) <= MAX_INPUT
            and 1 <= len(manifests) <= 128, "Expected original manifests")
    by_id = {m["source"]["id"]: m for m in manifests}
    with BlobStore(scope) as store:
        with _directory(destination, create=False) as folder:
            raw = _read(folder, LEDGER, MAX_INPUT)
            require(checksum(raw) == expected_sha256 and _read(folder, MARKER, 64) == expected_sha256.encode(),
                    "Checkpoint pin mismatch")
            saved = json.loads(raw)
            require(saved["scope"] == _scope(scope) and saved["format"] == "blobs-v1"
                    and utc(saved["recorded_at"]) <= utc(at) < utc(saved["verify_before"])
                    and len(by_id) == len(manifests) == len(saved["refs"]), "Invalid checkpoint")
            names = {LEDGER, MARKER}
            for row in saved["refs"]:
                require(row["ref"] in by_id, "Missing reference")
                m = by_id.pop(row["ref"])
                name = row["object"]
                require(digest(m) == row["manifest_sha256"]
                        and name == m["zone"] + "-" + m["source"]["digest"], "Changed manifest")
                names.add(name)
                data = _read(folder, name, CAP)
                require(checksum(data) == m["source"]["digest"], "Checkpoint copy damaged")
                result = store.commit_stream(m, (data[i:i+CHUNK] for i in range(0, len(data), CHUNK)))
                require(result["committed"], "Reference rejected")
            with os.scandir(folder) as entries:
                for entry in entries:
                    require(entry.name in names, "Unexpected checkpoint member")
                    names.remove(entry.name)
            require(not names, "Missing checkpoint member")
        store._advance(at)
        require(all(row["status"] in ("available", "restricted") for row in store.report()["ledger"]),
                "Restore failed verification")
        yield store
