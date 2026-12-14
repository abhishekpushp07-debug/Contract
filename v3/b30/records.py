"""B30 group 1 (persistent records): an append-only SQLite store, atomic notice/lot and scan commits, public projection."""
import hashlib
import json
import sqlite3
import threading

from rights import evaluate  # reuse the dated, per-action permission engine for document rights

from .common import Rejected, canon, digest

SCHEMA = """
CREATE TABLE IF NOT EXISTS observations(source TEXT NOT NULL, version TEXT NOT NULL, checksum TEXT NOT NULL,
    observed_at TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(source, version));
CREATE TABLE IF NOT EXISTS evidence_pointers(source TEXT NOT NULL, version TEXT NOT NULL, pointer TEXT NOT NULL,
    observed_at TEXT NOT NULL, PRIMARY KEY(source, version, pointer));
CREATE TABLE IF NOT EXISTS checksum_conflicts(source TEXT NOT NULL, version TEXT NOT NULL, checksum TEXT NOT NULL,
    pointer TEXT NOT NULL, observed_at TEXT NOT NULL, PRIMARY KEY(source, version, checksum, pointer));
CREATE TRIGGER IF NOT EXISTS observations_frozen BEFORE UPDATE ON observations
    BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS observations_kept BEFORE DELETE ON observations
    BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS pointers_frozen BEFORE UPDATE ON evidence_pointers
    BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER IF NOT EXISTS pointers_kept BEFORE DELETE ON evidence_pointers
    BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TABLE IF NOT EXISTS notices(notice_id TEXT PRIMARY KEY, source TEXT NOT NULL, version TEXT NOT NULL,
    lot_count INTEGER NOT NULL, body_digest TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lots(notice_id TEXT NOT NULL, lot_no TEXT NOT NULL, ref TEXT NOT NULL,
    PRIMARY KEY(notice_id, lot_no));
CREATE TABLE IF NOT EXISTS editions(edition_id TEXT PRIMARY KEY, source TEXT NOT NULL, prior_edition_id TEXT,
    accepted_at TEXT NOT NULL, manifest TEXT NOT NULL, manifest_digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cursors(source TEXT PRIMARY KEY, edition_id TEXT NOT NULL, prior_edition_id TEXT,
    page_token TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS index_events(event_id TEXT PRIMARY KEY, source TEXT NOT NULL, edition_id TEXT NOT NULL,
    state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source_state(source TEXT NOT NULL, state TEXT NOT NULL, at TEXT NOT NULL,
    reason TEXT NOT NULL, PRIMARY KEY(source, at));
"""


def checksum(body):
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


class Store:
    """B30.01-05 One local SQLite file; every write is one IMMEDIATE transaction on its own connection."""

    def __init__(self, path):
        self.path = str(path)
        conn = self._connect()
        try:
            conn.executescript(SCHEMA)
        finally:
            conn.close()

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)

    def _write(self, work):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                result = work(conn)
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
            return result
        finally:
            conn.close()

    def _read(self, sql, args=()):
        conn = self._connect()
        try:
            return conn.execute(sql, args).fetchall()
        finally:
            conn.close()

    # ---------------------------------------------------------------- B30.01 observations
    def observe(self, obs):
        """B30.01 Append one source-version observation; a repeat keeps the first record and adds only its pointer."""
        body_sum = checksum(obs["body"])
        if obs.get("checksum") not in (None, body_sum):
            raise Rejected("checksum-mismatch", source=obs["source"], version=obs["version"])

        def work(conn):
            cur = conn.execute("INSERT OR IGNORE INTO observations VALUES (?,?,?,?,?)",
                               (obs["source"], obs["version"], body_sum, obs["observed_at"], obs["body"]))
            if cur.rowcount == 1:
                outcome = "written"
            else:
                (stored,), = conn.execute("SELECT checksum FROM observations WHERE source=? AND version=?",
                                          (obs["source"], obs["version"])).fetchall()
                outcome = "duplicate" if stored == body_sum else "conflict"
            table = "checksum_conflicts" if outcome == "conflict" else "evidence_pointers"
            if outcome == "conflict":
                conn.execute("INSERT OR IGNORE INTO checksum_conflicts VALUES (?,?,?,?,?)",
                             (obs["source"], obs["version"], body_sum, obs["pointer"], obs["observed_at"]))
            else:
                conn.execute("INSERT OR IGNORE INTO evidence_pointers VALUES (?,?,?,?)",
                             (obs["source"], obs["version"], obs["pointer"], obs["observed_at"]))
            return {"outcome": outcome, "source": obs["source"], "version": obs["version"], "checksum": body_sum,
                    "pointer_table": table}
        return self._write(work)

    def observations(self):
        """B30.01 Public-safe snapshot: records with checksums; private pointers listed apart from the records."""
        rows = self._read("SELECT source, version, checksum, observed_at FROM observations ORDER BY source, version")
        ptrs = self._read("SELECT source, version, pointer FROM evidence_pointers ORDER BY source, version, pointer")
        conflicts = self._read("SELECT source, version, checksum, pointer FROM checksum_conflicts "
                               "ORDER BY source, version, checksum, pointer")
        return {"records": [dict(zip(("source", "version", "checksum", "observed_at"), r)) for r in rows],
                "private_pointers": [dict(zip(("source", "version", "pointer"), r)) for r in ptrs],
                "conflicts": [dict(zip(("source", "version", "checksum", "pointer"), r)) for r in conflicts]}

    def tamper(self, source, version, body):
        """B30.01 Attempt an in-place overwrite (used only to prove the store refuses it)."""
        def work(conn):
            conn.execute("UPDATE observations SET body=?, checksum=? WHERE source=? AND version=?",
                         (body, checksum(body), source, version))
        try:
            self._write(work)
        except sqlite3.DatabaseError as exc:
            raise Rejected("append-only", source=source, version=version) from exc

    # ---------------------------------------------------------------- B30.02 notice and lots
    def save_notice(self, notice, lots, interrupt=None):
        """B30.02 Insert the notice and its expected lots in one transaction; verify the lot count before commit."""
        body = canon(notice).decode("utf-8")
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            found = conn.execute("SELECT body_digest FROM notices WHERE notice_id=?", (notice["id"],)).fetchall()
            if found:
                conn.execute("ROLLBACK")
                if found[0][0] == digest(notice):
                    return {"outcome": "duplicate", "notice": notice["id"]}
                raise Rejected("notice-version-conflict", notice=notice["id"])
            conn.execute("INSERT INTO notices VALUES (?,?,?,?,?,?)", (notice["id"], notice["source"],
                         notice["version"], notice["lot_count"], digest(notice), body))
            if interrupt == "after-notice":
                # Simulated crash: the connection closes with the transaction still open, so nothing commits.
                raise Rejected("interrupted-after-notice", notice=notice["id"])
            conn.executemany("INSERT INTO lots VALUES (?,?,?)", [(notice["id"], lot["lot_no"], lot["ref"])
                                                                for lot in lots])
            (count,), = conn.execute("SELECT COUNT(*) FROM lots WHERE notice_id=?", (notice["id"],)).fetchall()
            if count != notice["lot_count"]:
                conn.execute("ROLLBACK")
                raise Rejected("lot-count-mismatch", notice=notice["id"], expected=notice["lot_count"], found=count)
            conn.execute("COMMIT")
            return {"outcome": "written", "notice": notice["id"], "lots": count}
        finally:
            conn.close()

    def read_notice(self, notice_id):
        """B30.02 Reader view on a fresh connection: the notice with all its lots, or nothing."""
        conn = self._connect()
        try:
            row = conn.execute("SELECT body FROM notices WHERE notice_id=?", (notice_id,)).fetchall()
            lots = conn.execute("SELECT lot_no, ref FROM lots WHERE notice_id=? ORDER BY lot_no",
                                (notice_id,)).fetchall()
        finally:
            conn.close()
        if not row:
            return {"notice": None, "lots": [dict(lot_no=n, ref=r) for n, r in lots]}
        return {"notice": json.loads(row[0][0]), "lots": [dict(lot_no=n, ref=r) for n, r in lots]}

    # ---------------------------------------------------------------- B30.04 scans and cursors
    def commit_scan(self, scan):
        """B30.04 Validate the page manifest, then commit edition, cursor and pending index event together."""
        manifest = validate_pages(scan)
        manifest_digest = digest(manifest)

        def work(conn):
            same = conn.execute("SELECT manifest_digest FROM editions WHERE edition_id=?",
                                (scan["edition_id"],)).fetchall()
            if same:
                if same[0][0] == manifest_digest:
                    return {"outcome": "duplicate", "edition": scan["edition_id"]}
                raise Rejected("edition-conflict", edition=scan["edition_id"])
            cur = conn.execute("SELECT edition_id FROM cursors WHERE source=?", (scan["source"],)).fetchall()
            prior = cur[0][0] if cur else None
            conn.execute("INSERT INTO editions VALUES (?,?,?,?,?,?)", (scan["edition_id"], scan["source"], prior,
                         scan["scanned_at"], canon(manifest).decode("utf-8"), manifest_digest))
            conn.execute("INSERT INTO cursors VALUES (?,?,?,?) ON CONFLICT(source) DO UPDATE SET "
                         "edition_id=excluded.edition_id, prior_edition_id=excluded.prior_edition_id, "
                         "page_token=excluded.page_token", (scan["source"], scan["edition_id"], prior,
                                                             scan["pages"][-1]["page_id"]))
            conn.execute("INSERT INTO index_events VALUES (?,?,?,?)", ("index:" + scan["edition_id"],
                         scan["source"], scan["edition_id"], "pending"))
            return {"outcome": "committed", "edition": scan["edition_id"], "prior": prior,
                    "notices": len(manifest)}
        return self._write(work)

    def cursor(self, source):
        rows = self._read("SELECT edition_id, prior_edition_id, page_token FROM cursors WHERE source=?", (source,))
        return dict(zip(("edition_id", "prior_edition_id", "page_token"), rows[0])) if rows else None

    def edition(self, edition_id):
        rows = self._read("SELECT source, prior_edition_id, manifest, manifest_digest FROM editions "
                          "WHERE edition_id=?", (edition_id,))
        if not rows:
            raise Rejected("edition-unknown", edition=edition_id)
        source, prior, manifest, mdigest = rows[0]
        return {"edition_id": edition_id, "source": source, "prior_edition_id": prior,
                "notices": json.loads(manifest), "manifest_digest": mdigest}

    def index_events(self):
        rows = self._read("SELECT event_id, source, edition_id, state FROM index_events ORDER BY event_id")
        return [dict(zip(("event_id", "source", "edition_id", "state"), r)) for r in rows]

    # ---------------------------------------------------------------- B30.05 prior cursor
    def restore_prior(self, source, replayed=None):
        """B30.05 Rebuild the preceding accepted edition from its frozen manifest; a replay must match it exactly."""
        cur = self.cursor(source)
        if not cur or not cur["prior_edition_id"]:
            raise Rejected("no-prior-edition", source=source)
        frozen = self.edition(cur["prior_edition_id"])
        if replayed is not None:
            by_ref = {n["ref"]: n["revision"] for n in frozen["notices"]}
            for row in replayed:
                if row["ref"] not in by_ref:
                    raise Rejected("notice-not-in-prior", edition=frozen["edition_id"], ref=row["ref"])
                if row["revision"] != by_ref[row["ref"]]:
                    raise Rejected("revision-mismatch", edition=frozen["edition_id"], ref=row["ref"],
                                   frozen=by_ref[row["ref"]], replayed=row["revision"])
            if sorted(r["ref"] for r in replayed) != sorted(by_ref):
                raise Rejected("notice-set-mismatch", edition=frozen["edition_id"])
        if digest(frozen["notices"]) != frozen["manifest_digest"]:
            raise Rejected("manifest-digest-mismatch", edition=frozen["edition_id"])
        return {"edition_id": frozen["edition_id"], "notices": frozen["notices"],
                "manifest_digest": frozen["manifest_digest"]}

    def rollback(self, source, at, reason):
        """B30-exit Return the cursor to the preceding accepted edition and mark the source stale."""
        restored = self.restore_prior(source)
        earlier = self.edition(restored["edition_id"])["prior_edition_id"]

        def work(conn):
            conn.execute("UPDATE cursors SET edition_id=?, prior_edition_id=? WHERE source=?",
                         (restored["edition_id"], earlier, source))
            conn.execute("INSERT INTO source_state VALUES (?,?,?,?)", (source, "stale", at, reason))
        self._write(work)
        return {"source": source, "served": restored["edition_id"], "state": "stale", "reason": reason}

    def source_states(self):
        rows = self._read("SELECT source, state, at, reason FROM source_state ORDER BY source, at")
        return [dict(zip(("source", "state", "at", "reason"), r)) for r in rows]


def validate_pages(scan):
    """B30.04 Every page the first page declares must be present, in order and well formed."""
    pages = scan["pages"]
    if not pages or pages[0].get("declared_pages") is None:
        raise Rejected("declared-total-missing", edition=scan["edition_id"])
    total = pages[0]["declared_pages"]
    expected = ["%s:p%d" % (scan["scan_id"], n) for n in range(1, total + 1)]
    seen = [p["page_id"] for p in pages]
    missing = [p for p in expected if p not in seen]
    if missing:
        raise Rejected("pages-missing", edition=scan["edition_id"], missing=missing)
    if seen != expected:
        raise Rejected("page-sequence-invalid", edition=scan["edition_id"], seen=seen)
    manifest = []
    for page in pages:
        if not isinstance(page.get("rows"), list) or any(not r.get("ref") or not r.get("revision")
                                                        for r in page["rows"]):
            raise Rejected("page-invalid", page=page["page_id"])
        manifest.extend({"ref": r["ref"], "revision": r["revision"]} for r in page["rows"])
    return sorted(manifest, key=lambda r: r["ref"])


# -------------------------------------------------------------------- B30.03 public projection
def project_public(raw, channels, terms, at):
    """B30.03 Public view: fields chosen by issuer and route; document text only where display rights allow."""
    key = (raw["issuer"], raw["route"])
    allowed = {(c["issuer"], c["route"]): c["fields"] for c in channels}
    if key not in allowed:
        return {"id": raw["id"], "fields": {}, "documents": [], "withheld": [{"id": raw["id"],
                "reason": "channel-not-approved"}]}
    fields = {f: raw["fields"][f] for f in allowed[key] if f in raw["fields"]}
    resources = [{k: d[k] for k in ("id", "url", "owner", "class", "text")} for d in raw["documents"]]
    asks = [{"id": "%s--%s" % (d["id"], action), "at": at, "resource": d["id"], "action": action}
            for d in raw["documents"] for action in ("link", "display_text")]
    decided = {d["id"]: d for d in evaluate({"snapshots": terms, "resources": resources,
                                             "requests": asks})["decisions"]}
    documents, withheld = [], []
    for doc in raw["documents"]:
        link = decided[doc["id"] + "--link"]
        text = decided[doc["id"] + "--display_text"]
        if link["status"] != "allow":
            withheld.append({"id": doc["id"], "reason": "link-" + link["reason"]})
            continue
        public = {"id": doc["id"], "citation": {"url": link["manifest"]["official_url"], "owner": doc["owner"]},
                  "rights": "text-reuse" if text["status"] == "allow" else "link-only"}
        if text["status"] == "allow":
            public["text"] = text["display"]["text"]
        documents.append(public)
    return {"id": raw["id"], "fields": fields, "documents": documents, "withheld": withheld}


def concurrently(works):
    """B30-1 Run each callable on its own thread behind one barrier so their transactions race."""
    barrier = threading.Barrier(len(works))
    results, errors = [None] * len(works), []

    def run(i):
        barrier.wait()
        try:
            results[i] = works[i]()
        except BaseException as exc:  # surfaced to the caller below
            errors.append(exc)
    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(works))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if errors:
        raise errors[0]
    return results


def ingest(store, bundle):
    """B30-1 One writer's full pass: observation, notice with lots, then the validated scan."""
    obs = store.observe(bundle["observation"])
    notice = store.save_notice(bundle["notice"], bundle["lots"])
    scan = store.commit_scan(bundle["scan"])
    return {"observation": obs["outcome"], "notice": notice["outcome"], "scan": scan["outcome"]}


def group_check(path, bundle, writers=2):
    """B30-1 Concurrent full inserts of one version leave one durable observation, notice, lot set and edition."""
    Store(path).commit_scan(bundle["prior_scan"])
    outcomes = concurrently([lambda: ingest(Store(path), bundle)] * writers)
    reopened = Store(path)  # a fresh handle proves the record is durable, not cached
    source = bundle["scan"]["source"]
    return {"outcomes": {k: sorted(o[k] for o in outcomes) for k in ("observation", "notice", "scan")},
            "observations": reopened.observations(),
            "notice": reopened.read_notice(bundle["notice"]["id"]),
            "cursor": reopened.cursor(source),
            "prior": reopened.restore_prior(source)["manifest_digest"],
            "index_events": reopened.index_events(),
            "public": project_public(bundle["raw"], bundle["channels"], bundle["terms"], bundle["at"])}
