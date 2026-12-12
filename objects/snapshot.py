"""Opt-in private snapshots. The restart path checks integrity only."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import stat

from budget.model import number
from identity.model import MAX_INPUT, encode
from policy.model import require
from transfers.stream import CAP
from validators.metadata import utc
from .evidence import checksum, object_key
from .report import _evaluate

ROOT = Path(__file__).resolve().parents[1]
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
LEDGER = "ledger.json"
MARKER = "COMPLETE"


def _prepare(report, store, at):
    """Take the actual installed bytes and committed rows, never staging or orphan files."""
    inventory = report["inventory"]
    require(utc(at) >= utc(report["as_of"]) and inventory["status"] == "checked"
            and not (inventory["missing"] or inventory["orphans"] or report["staged"]),
            "Incomplete inventory")
    rows = store.ledger()
    require(len(rows) == len(store.sources), "Incomplete ledger")
    bodies = {}
    for row in rows:
        source = store.sources[row["id"]]
        policy = source.access(at, "public")
        require(row["state"] == "active" and source.matches and source.admission(at) == "eligible"
                and not policy["purge_required"], "Ineligible object")
        retention = source.decisions(at)["retain"]
        # Do not carry an integrity assurance through a known change of terms.
        until = min(retention["retain_until"], source.transfer_expires, policy["limit"])
        require(at < until, "Expired evidence")
        row.update(verify_before=until, retention_version=retention["snapshot"],
                   retention_rules=retention["active"])
        key = row["key"]
        if key not in bodies:
            bodies[key] = store.path(key).read_bytes()
        require(len(bodies[key]) == row["bytes"] and checksum(bodies[key]) == row["digest"]
                and bodies[key] == source.body and key == "sha256:" + row["digest"], "Invalid object")
    metadata = dict(format="private-objects-v1", recorded_at=at, references=rows,
                    verify_before=min(r["verify_before"] for r in rows))
    raw = encode(metadata).encode()
    require(len(raw) <= MAX_INPUT, "Oversized snapshot")
    return raw, bodies


def _private(fd):
    info = os.fstat(fd)
    require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
            "Expected private directory")


@contextmanager
def _directory(destination, create):
    """Walk absolute directory components without following links."""
    path = Path(destination)
    require(path.anchor == "/" and path.name and ".." not in path.parts
            and not path.is_relative_to(ROOT), "Unsafe snapshot path")
    parent = os.open("/", DIR)
    try:
        for name in path.parent.parts[1:]:
            child = os.open(name, DIR, dir_fd=parent)
            os.close(parent)
            parent = child
        _private(parent)
        if create:
            os.mkdir(path.name, mode=0o700, dir_fd=parent)
            os.fsync(parent)
        folder = os.open(path.name, DIR, dir_fd=parent)
        try:
            _private(folder)
            yield folder
        finally:
            os.close(folder)
    finally:
        os.close(parent)


def _write(folder, name, data):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    with os.fdopen(os.open(name, flags, 0o400, dir_fd=folder), "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _read(folder, name, limit):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(name, flags, dir_fd=folder)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o400
                and info.st_nlink == 1 and info.st_uid == os.geteuid()
                and 0 < info.st_size <= limit, "Unsafe snapshot member")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(limit + 1)
        require(len(data) == info.st_size, "Snapshot member changed")
        return data
    finally:
        os.close(fd)


def _check(folder, expected, at):
    object_key("sha256:" + expected)
    require(_read(folder, MARKER, 64) == expected.encode("ascii"), "Missing completion record")
    raw = _read(folder, LEDGER, MAX_INPUT)
    require(checksum(raw) == expected, "Ledger mismatch")
    record = json.loads(raw)
    rows = record["references"]
    require(record["format"] == "private-objects-v1" and raw == encode(record).encode()
            and isinstance(rows, list) and 1 <= len(rows) <= 8
            and utc(record["recorded_at"]) <= utc(at) < utc(record["verify_before"]),
            "Invalid or expired snapshot")
    sizes = {}
    refs = set()
    for row in rows:
        key = object_key(row["key"])
        size = number(row["bytes"], CAP)
        require(row["state"] == "active" and row["algorithm"] == "sha256"
                and key == "sha256:" + row["digest"] and sizes.setdefault(key, size) == size
                and row["id"] not in refs and row["scope"]["source_key"] and row["binding"]
                and row["transfer_id"] and row["policy_sha256"] and row["retention_version"]
                and row["retention_rules"] and utc(at) < utc(row["verify_before"]),
                "Invalid reference")
        refs.add(row["id"])
    remaining = {MARKER, LEDGER, *sizes}
    with os.scandir(folder) as entries:
        for entry in entries:
            require(entry.name in remaining, "Unexpected snapshot member")
            remaining.remove(entry.name)
    require(not remaining, "Incomplete snapshot")
    for key, size in sizes.items():
        body = _read(folder, key, size)
        require(len(body) == size and "sha256:" + checksum(body) == key, "Object mismatch")
    return dict(snapshot_sha256=expected, recorded_at=record["recorded_at"],
                verify_before=record["verify_before"], references=len(refs), objects=len(sizes),
                integrity="verified", download_allowed=False, publication_allowed=False)


def save_snapshot(panel, destination, *, at):
    """Create a new private snapshot, returning its separately retained integrity pin."""
    raw, bodies = _evaluate(panel, lambda report, handler: _prepare(report, handler.store, at))
    expected = checksum(raw)
    with _directory(destination, create=True) as folder:
        for key, body in bodies.items():
            _write(folder, key, body)
        _write(folder, LEDGER, raw)
        os.fsync(folder)
        try:
            _write(folder, MARKER, expected.encode("ascii"))
            os.fsync(folder)
            return _check(folder, expected, at)
        except BaseException:
            # No ambiguous complete state after an interrupted commit.
            try:
                os.unlink(MARKER, dir_fd=folder)
                os.fsync(folder)
            except FileNotFoundError:
                pass
            raise


def check_snapshot(destination, *, expected_sha256, at):
    """Read only, requiring the trusted operator's original, independently held pin."""
    try:
        with _directory(destination, create=False) as folder:
            return _check(folder, expected_sha256, at)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, RecursionError, OverflowError):
        raise ValueError("Snapshot invalid, unavailable or expired") from None
