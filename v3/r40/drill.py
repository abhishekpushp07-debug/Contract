"""R40 group 4 controls: recovery drill (staged commits, edition restore, index rebuild, durable cursor, run comparison)."""
from collections import Counter
import json
import os
from pathlib import Path
import sqlite3

from identity.model import encode

from .core import Rejected, Stopped


class _Db:
    def __init__(self, path, schema):
        self.db = sqlite3.connect(path)
        self.db.executescript(schema)

    def close(self):
        self.db.close()

    def __del__(self):
        try:
            self.db.close()
        except Exception:
            pass


# R40.16 ------------------------------------------------------------------------------------------------------------
class StagedPipeline(_Db):
    """R40.16 Observation and pending-work rows commit together before acknowledgement; indexing resumes from pending."""

    def __init__(self, path):
        super().__init__(path, "CREATE TABLE IF NOT EXISTS observations (id TEXT PRIMARY KEY, body TEXT NOT NULL);"
                               "CREATE TABLE IF NOT EXISTS pending (id TEXT PRIMARY KEY);"
                               "CREATE TABLE IF NOT EXISTS indexed (id TEXT PRIMARY KEY, revision TEXT NOT NULL);"
                               "CREATE TABLE IF NOT EXISTS acks (id TEXT PRIMARY KEY);")

    def collect(self, observation):
        with self.db:
            new = self.db.execute("INSERT OR IGNORE INTO observations VALUES (?, ?)",
                                  (observation["id"], encode(observation))).rowcount
            if new:
                self.db.execute("INSERT OR IGNORE INTO pending VALUES (?)", (observation["id"],))
        with self.db:  # acknowledged only after the observation and its pending work are durable
            self.db.execute("INSERT OR IGNORE INTO acks VALUES (?)", (observation["id"],))

    def index_pending(self):
        done = []
        for (oid,) in self.db.execute("SELECT id FROM pending ORDER BY id").fetchall():
            body = json.loads(self.db.execute("SELECT body FROM observations WHERE id = ?", (oid,)).fetchone()[0])
            with self.db:
                self.db.execute("INSERT OR IGNORE INTO indexed VALUES (?, ?)", (oid, body["revision"]))
                self.db.execute("DELETE FROM pending WHERE id = ?", (oid,))
            done.append(oid)
        return done

    def run(self, observation, stop=None):
        self.collect(observation)
        if stop == "after_observation":
            raise Stopped("stopped after observation commit, before indexing")
        return self.index_pending()

    def state(self):
        def ids(table):
            return [r[0] for r in self.db.execute(f"SELECT id FROM {table} ORDER BY id")]
        return {t: ids(t) for t in ("observations", "pending", "indexed", "acks")}


# R40.17 ------------------------------------------------------------------------------------------------------------
class Editions:
    """R40.17 One shared read-edition pointer serves both website and API; it may only point at a verified snapshot."""

    def __init__(self, root, snapshots):
        self.root = Path(root)
        (self.root / "snapshots").mkdir(parents=True, exist_ok=True)
        self.snapshots = {}
        for sid, snap in snapshots.items():
            self.snapshots[sid] = snap
            path = self.root / "snapshots" / f"{sid}.json"
            if not path.exists():
                path.write_text(encode(snap))

    def point(self, snapshot_id):
        snap = self.snapshots.get(snapshot_id)
        if snap is None:
            raise Rejected("unknown_snapshot", snapshot=snapshot_id)
        if not snap.get("verified"):
            raise Rejected("unverified_snapshot", snapshot=snapshot_id)
        tmp = self.root / "current.tmp"
        tmp.write_text(snapshot_id)
        os.replace(tmp, self.root / "current")

    def pointer(self):
        return (self.root / "current").read_text()

    def read(self, reader, pins=None):
        sid = (pins or {}).get(reader) or self.pointer()
        return {"reader": reader, "snapshot": sid,
                "revisions": json.loads((self.root / "snapshots" / f"{sid}.json").read_text())["revisions"]}


def restore(editions, snapshot_id, pins=None):
    """R40.17 Point the shared edition at a verified snapshot and require website and API to name the same revisions."""
    editions.point(snapshot_id)
    site, api = editions.read("website", pins), editions.read("api", pins)
    same = site["revisions"] == api["revisions"]
    return {"pointer": editions.pointer(), "website": site, "api": api,
            "status": "restored" if same and site["snapshot"] == snapshot_id else "edition_mismatch"}


# R40.18 ------------------------------------------------------------------------------------------------------------
ORDER = {"notice": 0, "amendment": 1, "cancellation": 2}


def rebuild(events):
    """R40.18 Fold retained events into an empty index in issuer order; cancelled lots leave the open set."""
    index = {}
    for e in sorted(events, key=lambda e: (e["tender"], e["sequence"], ORDER[e["kind"]], e["id"])):
        keys = [f"{e['tender']}/{lot}" for lot in e["lots"]]
        if e["kind"] == "notice":
            for k, lot in zip(keys, e["lots"]):
                index.setdefault(k, {"open": True, "deadline": e["deadline"], "events": []})
        for k in keys:
            if k not in index:
                raise Rejected("event_before_notice", event=e["id"], lot=k)
            index[k]["events"].append(e["id"])
            if e["kind"] == "amendment":
                index[k]["deadline"] = e["deadline"]
            elif e["kind"] == "cancellation":
                index[k]["open"] = False
    return index


def verify_rebuild(events, reference_open):
    """R40.18 Compare open lot IDs of a rebuilt index with the reference set."""
    index = rebuild(events)
    opened = sorted(k for k, v in index.items() if v["open"])
    extra, missing = sorted(set(opened) - set(reference_open)), sorted(set(reference_open) - set(opened))
    return {"open": opened, "cancelled": sorted(k for k, v in index.items() if not v["open"]),
            "deadlines": {k: v["deadline"] for k, v in sorted(index.items()) if v["open"]},
            "unexpected_open": extra, "missing_open": missing,
            "status": "matches_reference" if not (extra or missing) else "rebuild_mismatch"}


# R40.19 ------------------------------------------------------------------------------------------------------------
class DurableQueue(_Db):
    """R40.19 The cursor moves in the same commit as a batch's results; unacknowledged observations replay idempotently."""

    def __init__(self, path):
        super().__init__(path, "CREATE TABLE IF NOT EXISTS inbox (seq INTEGER PRIMARY KEY, id TEXT UNIQUE, body TEXT);"
                               "CREATE TABLE IF NOT EXISTS results (id TEXT PRIMARY KEY, revision TEXT, batch INTEGER);"
                               "CREATE TABLE IF NOT EXISTS cursor (name TEXT PRIMARY KEY, pos INTEGER);"
                               "INSERT OR IGNORE INTO cursor VALUES ('main', 0);")
        self.db.commit()

    def enqueue(self, observations):
        with self.db:
            for o in observations:
                self.db.execute("INSERT OR IGNORE INTO inbox (id, body) VALUES (?, ?)", (o["id"], encode(o)))

    def position(self):
        return self.db.execute("SELECT pos FROM cursor WHERE name = 'main'").fetchone()[0]

    def work(self, batch=2, stop_after_read=None):
        batches = 0
        while True:
            rows = self.db.execute("SELECT seq, id, body FROM inbox WHERE seq > ? ORDER BY seq LIMIT ?",
                                   (self.position(), batch)).fetchall()
            if not rows:
                return batches
            batches += 1
            if stop_after_read == batches:
                raise Stopped("stopped after reading a batch, before committing it")
            with self.db:
                for seq, oid, body in rows:
                    self.db.execute("INSERT OR IGNORE INTO results VALUES (?, ?, ?)",
                                    (oid, json.loads(body)["revision"], seq))
                self.db.execute("UPDATE cursor SET pos = ? WHERE name = 'main'", (rows[-1][0],))

    def state(self):
        return {"cursor": self.position(),
                "results": [list(r) for r in self.db.execute("SELECT id, revision, batch FROM results ORDER BY batch")]}


# R40.20 ------------------------------------------------------------------------------------------------------------
def compare_runs(recovered, uninterrupted):
    """R40.20 Sorted histories and distinct (saved query, revision) pairs must match, with one update per pair."""
    def pairs(run):
        return Counter((u["query"], u["revision"]) for u in run["updates"])
    got, want = pairs(recovered), pairs(uninterrupted)
    duplicates = sorted([list(p) for p, n in got.items() if n > 1])
    history_equal = sorted(map(encode, recovered["history"])) == sorted(map(encode, uninterrupted["history"]))
    missing = sorted([list(p) for p in set(want) - set(got)])
    extra = sorted([list(p) for p in set(got) - set(want)])
    return {"history_equal": history_equal, "duplicates": duplicates, "missing": missing, "extra": extra,
            "distinct_pairs": len(got), "match": history_equal and not (duplicates or missing or extra)}
