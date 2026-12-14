"""R05 group 4 controls: failure exercises on disposable copies."""
import hashlib
import os
import sqlite3
import stat
from pathlib import Path

from v3.r05 import data
from v3.r05.common import Rejected, digest, sha256_bytes


# R05.16 -------------------------------------------------------------------
def missing_before_start(required, extracted, start):
    """R05.16 Subtract extracted paths from the manifest and start only when nothing is missing."""
    missing = sorted(set(required) - set(extracted))
    if missing:
        return {"ok": False, "reason": "missing_required_file", "missing": missing, "started": False}
    start()
    return {"ok": True, "reason": None, "missing": [], "started": True}


# R05.17 -------------------------------------------------------------------
def load_binaries(staged_dir, digests, loader):
    """R05.17 Verify each staged binary against its own digest before loading it."""
    loaded, rejected = [], []
    for name in sorted(digests):
        raw = (Path(staged_dir) / name).read_bytes()
        if sha256_bytes(raw) != digests[name]:
            rejected.append({"name": name, "reason": "digest_mismatch", "size": len(raw)})
            continue
        loader(name, raw)
        loaded.append(name)
    return {"loaded": loaded, "rejected": rejected}


def truncate_last_block(path, block=512):
    raw = Path(path).read_bytes()
    keep = (len(raw) - 1) // block * block
    Path(path).write_bytes(raw[:keep])
    return len(raw) - keep


# R05.18 -------------------------------------------------------------------
def interrupted_migration(snapshot, workdir, stop_after=None):
    """R05.18 Migrate a clone; an interruption leaves the prior snapshot readable at its schema."""
    clone = data.copy_store(snapshot, Path(workdir) / "clone.sqlite")
    before = data.schema_hash(snapshot)
    snap_id = data.store_id(snapshot)
    con = sqlite3.connect(clone)
    with con:
        con.execute("UPDATE store_meta SET value='clone' WHERE key='store_id'")
    con.close()
    outcome = {"interrupted": False, "applied": []}
    try:
        result = data.migrate_copy(snapshot, clone, "clone", snap_id, stop_after=stop_after)
        outcome["applied"] = result["applied"]
    except Rejected as error:
        if error.reason != "interrupted":
            raise
        outcome.update(interrupted=True, applied=error.detail["applied"])
    after = data.schema_hash(snapshot)
    outcome.update(snapshot_before=before, snapshot_after=after,
                   snapshot_rows=len(data.read_records(snapshot)), clone=data.schema_hash(clone))
    return outcome


# R05.19 -------------------------------------------------------------------
def open_batch_store(path):
    con = sqlite3.connect(path)
    with con:
        con.execute("CREATE TABLE IF NOT EXISTS records (source_key TEXT, revision INTEGER, body TEXT,"
                    " PRIMARY KEY (source_key, revision))")
    return con


def apply_batch(con, batch, fail_after=None):
    """R05.19 Commit records one by one; replays insert absent keys and refuse changed bodies."""
    written = 0
    for n, r in enumerate(batch, 1):
        body = digest(r["body"])
        with con:
            row = con.execute("SELECT body FROM records WHERE source_key=? AND revision=?",
                              (r["source_key"], r["revision"])).fetchone()
            if row is None:
                con.execute("INSERT INTO records VALUES (?, ?, ?)", (r["source_key"], r["revision"], body))
                written += 1
            elif row[0] != body:
                raise Rejected("conflicting_replay", r["source_key"])
        if fail_after is not None and n >= fail_after:
            raise Rejected("write_failed", {"committed_through": n})
    return written


def counts(con):
    rows = con.execute("SELECT source_key, revision, COUNT(*) FROM records GROUP BY source_key, revision"
                       " ORDER BY source_key, revision").fetchall()
    return {"%s|%d" % (k, r): c for k, r, c in rows}


# R05.20 -------------------------------------------------------------------
def inventory(root):
    """R05.20 Relative path -> SHA-256 for every regular file under root."""
    root = Path(root)
    out = {}
    for current, dirs, files in os.walk(root):
        for name in files:
            p = Path(current) / name
            out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return dict(sorted(out.items()))


def make_read_only(root):
    for current, dirs, files in os.walk(root):
        for name in files:
            p = Path(current) / name
            p.chmod(p.stat().st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def recheck_original(recorded, root):
    """R05.20 Compare a fresh inventory to the recorded pre-exercise inventory."""
    fresh = inventory(root)
    changed = sorted(k for k in set(recorded) & set(fresh) if recorded[k] != fresh[k])
    missing, added = sorted(set(recorded) - set(fresh)), sorted(set(fresh) - set(recorded))
    return {"ok": not (changed or missing or added), "changed": changed, "missing": missing,
            "added": added, "digest": digest(fresh)}


# R05-4 --------------------------------------------------------------------
def recovery_gate(components):
    """R05-4 Recovery is complete only when every component verified; failures are quarantined."""
    quarantined = sorted(name for name, ok in components.items() if not ok)
    return {"complete": not quarantined, "quarantined": quarantined,
            "verified": sorted(name for name, ok in components.items() if ok)}
