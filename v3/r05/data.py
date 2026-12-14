"""R05 group 3 controls: recover a permitted sample store on disposable SQLite copies."""
import shutil
import sqlite3
from pathlib import Path

from indexing.model import tokens
from v3.r05.common import Rejected, digest

SCHEMA = [
    "CREATE TABLE store_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE notices (source TEXT, notice_id TEXT, revision INTEGER, title TEXT, deadline TEXT,"
    " PRIMARY KEY (source, notice_id, revision))",
]


def record_key(r):
    return "%s|%s|%d" % (r["source"], r["notice_id"], r["revision"])


def create_store(path, store_id, records):
    con = sqlite3.connect(path)
    with con:
        for stmt in SCHEMA:
            con.execute(stmt)
        con.execute("INSERT INTO store_meta VALUES ('store_id', ?), ('schema_version', '1')", (store_id,))
        con.executemany("INSERT INTO notices VALUES (:source, :notice_id, :revision, :title, :deadline)", records)
    con.close()


def read_records(path):
    con = sqlite3.connect("file:%s?mode=ro" % Path(path).as_posix(), uri=True)
    rows = con.execute("SELECT source, notice_id, revision, title, deadline FROM notices"
                       " ORDER BY source, notice_id, revision").fetchall()
    con.close()
    return [dict(zip(("source", "notice_id", "revision", "title", "deadline"), r)) for r in rows]


def schema_hash(path):
    con = sqlite3.connect("file:%s?mode=ro" % Path(path).as_posix(), uri=True)
    sql = con.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name").fetchall()
    version = con.execute("SELECT value FROM store_meta WHERE key='schema_version'").fetchone()[0]
    con.close()
    return {"hash": digest(sql), "version": int(version)}


# R05.11 -------------------------------------------------------------------
def restore_sample(records, allowlist, path, store_id):
    """R05.11 Compare record keys with the snapshot allowlist both ways before opening the store."""
    keys = {record_key(r) for r in records}
    extra, absent = sorted(keys - set(allowlist)), sorted(set(allowlist) - keys)
    if extra:
        raise Rejected("out_of_scope_record", extra)
    if absent:
        raise Rejected("allowlisted_record_missing", absent)
    create_store(path, store_id, records)
    return {"records": len(records), "keys_digest": digest(sorted(keys))}


# R05.12 -------------------------------------------------------------------
MIGRATIONS = [
    ("2", ["ALTER TABLE notices ADD COLUMN status TEXT DEFAULT ''"]),
    ("3", ["CREATE INDEX notices_deadline ON notices (deadline)"]),
]


def store_id(path):
    con = sqlite3.connect("file:%s?mode=ro" % Path(path).as_posix(), uri=True)
    value = con.execute("SELECT value FROM store_meta WHERE key='store_id'").fetchone()[0]
    con.close()
    return value


def migrate_copy(source_path, target_path, target_id, source_id, dry_run=False, stop_after=None):
    """R05.12 Migrate only the disposable copy; refuse when the target names the source store."""
    before = schema_hash(source_path)
    if target_id == source_id or Path(target_path).resolve() == Path(source_path).resolve():
        raise Rejected("target_is_source", {"source_schema": before["hash"]})
    if store_id(target_path) != target_id:
        raise Rejected("target_identifier_mismatch")
    applied = []
    if not dry_run:
        con = sqlite3.connect(target_path)
        for version, statements in MIGRATIONS:
            with con:
                for stmt in statements:
                    con.execute(stmt)
                con.execute("UPDATE store_meta SET value=? WHERE key='schema_version'", (version,))
            applied.append(version)
            if stop_after is not None and version == stop_after:
                con.close()
                raise Rejected("interrupted", {"applied": applied})
        con.close()
    after = schema_hash(source_path)
    if after != before:
        raise Rejected("source_schema_changed")
    return {"applied": applied, "source_schema": after, "target_schema": schema_hash(target_path)}


# R05.13 -------------------------------------------------------------------
def rebuild_lot_parents(revisions, lots):
    """R05.13 Join lots to revisions on notice ID and revision ID together."""
    known = {(r["notice_id"], r["revision_id"]) for r in revisions}
    parents, orphans, seen = {}, [], set()
    for lot in lots:
        pair = (lot["notice_id"], lot["revision_id"])
        key = "%s|%s|%s" % (lot["notice_id"], lot["revision_id"], lot["lot"])
        if key in seen:
            raise Rejected("duplicate_lot_key", key)
        seen.add(key)
        if pair not in known:
            orphans.append(key)
            continue
        parents[key] = list(pair)
    return {"parents": parents, "orphans": sorted(orphans)}


def compare_parents(rebuilt, export):
    diff = sorted(k for k in set(rebuilt) | set(export) if rebuilt.get(k) != export.get(k))
    return {"ok": not diff, "differs": diff}


# R05.14 -------------------------------------------------------------------
def recover_search(bundle):
    """R05.14 Rebuild the projection from records in revision order; cached segments are never read."""
    latest = {}
    for r in sorted(bundle["records"], key=lambda r: (r["notice_id"], r["revision"])):
        latest[r["notice_id"]] = r
    index = {}
    for notice_id, r in sorted(latest.items()):
        for token in set(tokens(r["title"])):
            index.setdefault(token, set()).add(notice_id)
    frozen = {t: sorted(ids) for t, ids in sorted(index.items())}
    return {"index": frozen, "digest": digest(frozen), "used_segments": 0}


def query(index, term):
    hits = None
    for token in tokens(term):
        ids = set(index["index"].get(token, []))
        hits = ids if hits is None else hits & ids
    return sorted(hits or [])


# R05.15 -------------------------------------------------------------------
def row_hashes(records):
    return {record_key(r): digest(r) for r in sorted(records, key=record_key)}


def verify_rows(original, restored):
    """R05.15 Compare counts and per-row canonical hashes sorted by primary key."""
    a, b = row_hashes(original), row_hashes(restored)
    changed = sorted(k for k in set(a) & set(b) if a[k] != b[k])
    missing, extra = sorted(set(a) - set(b)), sorted(set(b) - set(a))
    return {"ok": not (changed or missing or extra), "counts": [len(a), len(b)],
            "changed": changed, "missing": missing, "extra": extra}


# R05-3 --------------------------------------------------------------------
def import_snapshot(store_dir, name, records, allowlist, store_id_value, fail_after=None):
    """R05-3 Import into a staging file and promote atomically; an interruption keeps the last good store."""
    store_dir = Path(store_dir)
    staging = store_dir / (name + ".staging")
    if staging.exists():
        staging.unlink()
    keys = {record_key(r) for r in records}
    if keys != set(allowlist):
        raise Rejected("allowlist_mismatch")
    con = sqlite3.connect(staging)
    with con:
        for stmt in SCHEMA:
            con.execute(stmt)
        con.execute("INSERT INTO store_meta VALUES ('store_id', ?), ('schema_version', '1')", (store_id_value,))
    for n, r in enumerate(records, 1):
        with con:
            con.execute("INSERT INTO notices VALUES (:source, :notice_id, :revision, :title, :deadline)", r)
        if fail_after is not None and n >= fail_after:
            con.close()
            raise Rejected("import_interrupted", {"committed": n})
    con.close()
    current = store_dir / "current.sqlite"
    staging.replace(current)
    return current


def copy_store(src, dst):
    shutil.copyfile(src, dst)
    return Path(dst)
