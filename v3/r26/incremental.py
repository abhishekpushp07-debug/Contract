"""R26 group 4: incremental index updates from committed revisions, kept in one SQLite store."""
import json
import sqlite3

from v3.r26.core import Rejected, digest

SCHEMA = """
CREATE TABLE IF NOT EXISTS docs (doc_key TEXT PRIMARY KEY, notice_id TEXT, lot_id TEXT, seq INTEGER,
  revision_id TEXT, status TEXT, fields TEXT, writes INTEGER);
CREATE TABLE IF NOT EXISTS applied (revision_id TEXT PRIMARY KEY, doc_key TEXT, seq INTEGER,
  channel TEXT, commit_seq INTEGER, outcome TEXT);
CREATE TABLE IF NOT EXISTS history (doc_key TEXT, seq INTEGER, revision_id TEXT, status TEXT,
  fields TEXT, PRIMARY KEY (doc_key, revision_id));
"""
STATUS = {"invitation": "active", "correction": "active", "cancellation": "cancelled"}


class SimulatedCrash(RuntimeError):
    """R26.17 Raised between the projection write and the applied-revision record."""


def _key(event):
    return f"{event['notice_id']}/{event['lot_id']}"


def _canon(fields):
    return json.dumps(fields, ensure_ascii=False, sort_keys=True)


class IndexStore:
    """R26.16-R26.20 Projection, applied revisions and history in one database file."""

    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def apply(self, event, crash=False):
        """R26.16/R26.17 Apply only a newer source sequence; record it in the same transaction."""
        if event.get("committed") is not True:
            raise Rejected("uncommitted_event", revision_id=event["revision_id"])
        key, status = _key(event), STATUS[event["kind"]]
        with self.db:
            if self.db.execute("SELECT 1 FROM applied WHERE revision_id=?", (event["revision_id"],)).fetchone():
                return {"outcome": "duplicate", "doc_key": key}
            row = self.db.execute("SELECT seq, fields FROM docs WHERE doc_key=?", (key,)).fetchone()
            fields = dict(json.loads(row[1]) if row else {}, **event.get("fields", {}))
            outcome = "stale" if row and event["seq"] <= row[0] else "applied"
            self.db.execute("INSERT INTO history VALUES (?,?,?,?,?)",
                            (key, event["seq"], event["revision_id"], status, _canon(event.get("fields", {}))))
            if outcome == "applied":
                self.db.execute(
                    "INSERT INTO docs VALUES (?,?,?,?,?,?,?,1) ON CONFLICT(doc_key) DO UPDATE SET "
                    "seq=excluded.seq, revision_id=excluded.revision_id, status=excluded.status, "
                    "fields=excluded.fields, writes=docs.writes+1",
                    (key, event["notice_id"], event["lot_id"], event["seq"], event["revision_id"], status,
                     _canon(fields)))
            if crash:
                raise SimulatedCrash(event["revision_id"])
            self.db.execute("INSERT INTO applied VALUES (?,?,?,?,?,?)",
                            (event["revision_id"], key, event["seq"], event["channel"], event["commit_seq"], outcome))
        return {"outcome": outcome, "doc_key": key}

    def doc(self, key):
        row = self.db.execute("SELECT seq, revision_id, status, fields, writes FROM docs WHERE doc_key=?",
                              (key,)).fetchone()
        if row is None:
            return None
        return {"seq": row[0], "revision_id": row[1], "status": row[2], "fields": json.loads(row[3]), "writes": row[4]}

    def active(self):
        """R26.18 Active search shows only documents whose latest marker is not a cancellation."""
        return [k for (k,) in self.db.execute("SELECT doc_key FROM docs WHERE status='active' ORDER BY doc_key")]

    def history(self, key):
        return [(s, r, st) for s, r, st in self.db.execute(
            "SELECT seq, revision_id, status FROM history WHERE doc_key=? ORDER BY seq, revision_id", (key,))]

    def counts(self):
        return {t: self.db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("docs", "applied", "history")}

    def state_digest(self):
        rows = self.db.execute("SELECT doc_key, seq, revision_id, status, fields FROM docs ORDER BY doc_key").fetchall()
        return digest([list(r) for r in rows])

    def checkpoints(self, committed):
        """R26.19 Per channel: committed head, highest contiguous applied sequence and missing sequences."""
        applied = {}
        for channel, seq in self.db.execute("SELECT channel, commit_seq FROM applied"):
            applied.setdefault(channel, set()).add(seq)
        report = {}
        for channel in sorted({c for c, _ in committed}):
            seqs = sorted(s for c, s in committed if c == channel)
            done = applied.get(channel, set())
            contiguous = seqs[0] - 1
            while contiguous + 1 in done:
                contiguous += 1
            report[channel] = {"committed": seqs[-1], "contiguous": contiguous,
                               "missing": [s for s in seqs if s not in done]}
        return report

    def reconcile(self, canonical):
        """R26.20 Compare stored fields with canonical revisions by notice and lot; rebuild only mismatches."""
        expected = {}
        for event in sorted(canonical, key=lambda e: e["seq"]):
            key = _key(event)
            prior = expected.get(key, {"fields": {}})
            expected[key] = {"seq": event["seq"], "revision_id": event["revision_id"],
                             "status": STATUS[event["kind"]], "event": event,
                             "fields": dict(prior["fields"], **event.get("fields", {}))}
        rebuilt = []
        with self.db:
            for key in sorted(expected):
                want = expected[key]
                have = self.doc(key)
                want_hash = digest([want["seq"], want["revision_id"], want["status"], want["fields"]])
                have_hash = have and digest([have["seq"], have["revision_id"], have["status"], have["fields"]])
                if want_hash == have_hash:
                    continue
                event = want["event"]
                self.db.execute(
                    "INSERT INTO docs VALUES (?,?,?,?,?,?,?,1) ON CONFLICT(doc_key) DO UPDATE SET "
                    "seq=excluded.seq, revision_id=excluded.revision_id, status=excluded.status, "
                    "fields=excluded.fields, writes=docs.writes+1",
                    (key, event["notice_id"], event["lot_id"], want["seq"], want["revision_id"], want["status"],
                     _canon(want["fields"])))
                rebuilt.append(key)
        return {"checked": len(expected), "rebuilt": rebuilt}
