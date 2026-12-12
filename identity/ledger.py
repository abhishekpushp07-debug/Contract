"""Transactional record, alias and observation bindings for one private archive."""
import json
import os
from pathlib import Path
import sqlite3
import stat

from policy.model import require
from .model import check_review_scope, encode, key, prepare


_SCHEMA = """
CREATE TABLE IF NOT EXISTS opportunities (
    tender_id TEXT PRIMARY KEY NOT NULL, authority TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS records (
    record_id TEXT PRIMARY KEY NOT NULL, tender_id TEXT NOT NULL REFERENCES opportunities
);
CREATE TABLE IF NOT EXISTS observations (
    seq INTEGER PRIMARY KEY, observation_id TEXT UNIQUE NOT NULL,
    record_id TEXT NOT NULL REFERENCES records,
    predecessor TEXT UNIQUE REFERENCES observations(observation_id),
    event TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS record_history ON observations(record_id, seq);
CREATE TABLE IF NOT EXISTS aliases (
    kind TEXT NOT NULL, namespace TEXT NOT NULL, year TEXT NOT NULL, round TEXT NOT NULL,
    comparison TEXT NOT NULL, tender_id TEXT NOT NULL REFERENCES opportunities,
    evidence_id TEXT NOT NULL REFERENCES observations(observation_id),
    PRIMARY KEY(kind, namespace, year, round, comparison),
    UNIQUE(tender_id, kind, namespace, year, round)
);
"""
_TABLES = ("opportunities", "records", "observations", "aliases")


class BindingConflict(ValueError):
    """A previously bound key would be reassigned. No part of this batch committed."""


def _open(path):
    if path is None:
        return sqlite3.connect(":memory:")
    path = Path(path).absolute()
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and not info.st_mode & 0o077,
                "Expected a private ledger file")
        db = sqlite3.connect(path)
    finally:
        os.close(fd)
    return db


def _alias_tuple(alias):
    return (alias["kind"], encode(alias["namespace"]), alias["financial_year"] or "",
            alias["round"] or "", alias["comparison"])


def _assess(event):
    if event["kind"] == "removed":
        return "prior_record", None
    if event["approval"]:
        return "reviewed_clause", "reviewed"
    if "reference" in event["fields"]:
        return "issuer_reference", "high"
    if "portal_id" in event["fields"]:
        return "scoped_official_id", "high"
    if "publication_id" in event["fields"]:
        return "bulletin_only", "low"
    return "record_only", "low"


def history(report, tender_id):
    """Read the complete observation chain for each record in an exported tender."""
    records = [r for r in report["records"] if r["tender_id"] == tender_id]
    require(records, "Unknown tender")
    heads = {r["record_id"]: None for r in records}
    seen = set()
    result = []
    for event in report["observations"]:
        if event["tender_id"] != tender_id:
            continue
        rid = event["record_id"]
        require(rid in heads and "predecessor" in event and event["predecessor"] == heads[rid],
                "Missing predecessor binding")
        require(event["observation_id"] not in seen, "Repeated observation")
        seen.add(event["observation_id"])
        heads[rid] = event["observation_id"]
        result.append(event)
    require(all(heads[r["record_id"]] == r["latest"] for r in records), "Missing latest observation")
    return result


class Ledger:
    """Own one SQLite connection per writer. Apply each complete batch atomically."""

    def __init__(self, path=None):
        self._db = db = _open(path)
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA recursive_triggers = ON")
            db.execute("PRAGMA trusted_schema = OFF")
            with db:
                db.execute("BEGIN IMMEDIATE")
                tables = {row[0] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'")}
                version = db.execute("PRAGMA user_version").fetchone()[0]
                require((not tables and version == 0) or
                        (tables == set(_TABLES) and version == 1), "Unexpected ledger schema")
                if not tables:
                    for sql in _SCHEMA.strip().split(";"):
                        if sql.strip():
                            db.execute(sql)
                    for table in _TABLES:
                        for action in ("UPDATE", "DELETE"):
                            db.execute(f"""
                                CREATE TRIGGER deny_{action}_{table} BEFORE {action} ON {table}
                                BEGIN SELECT RAISE(ABORT, 'Immutable binding'); END
                            """)
                    db.execute("PRAGMA user_version = 1")
        except BaseException:
            db.close()
            raise

    def close(self):
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _review_target(self, event):
        approval = event["approval"]
        if not approval:
            return None
        prior = self._db.execute("""
            SELECT event FROM observations WHERE observation_id=?
        """, (approval["target_observation"],)).fetchone()
        require(prior, "Unknown review target")
        target = json.loads(prior[0])
        require(target["metadata"]["processed_at"] <= approval["approved_at"]
                and target["profile"]["buyer"] == event["profile"]["buyer"]
                and target["financial_year"] == event["financial_year"]
                and target["round"] == event["round"]
                and any(a["raw"] == approval["cited_alias"] for a in target["aliases"]),
                "Review target or cited evidence does not match")
        return target["tender_id"]

    def _choose(self, event, previous):
        existing = previous["tender_id"] if previous else None
        approved = self._review_target(event)
        if existing and approved and approved != existing:
            raise BindingConflict("record_reassignment")
        if existing or approved:
            return existing or approved
        for alias in event["aliases"]:
            prior = self._db.execute("""
                SELECT tender_id FROM aliases
                WHERE kind=? AND namespace=? AND year=? AND round=? AND comparison=?
            """, _alias_tuple(alias)).fetchone()
            if prior:
                return prior[0]
        # The founding key is immutable. New evidence never renumbers a stable link.
        anchor = (_alias_tuple(event["aliases"][0]) if event["aliases"]
                  else ("record", event["record_id"]))
        return key("tender", anchor)

    def _insert(self, event):
        db = self._db
        oid, rid = event["observation_id"], event["record_id"]
        prior = db.execute("SELECT event FROM observations WHERE observation_id=?", (oid,)).fetchone()
        if prior:
            stored = json.loads(prior[0])
            if encode({k: stored[k] for k in event}) != encode(event):
                raise BindingConflict("envelope_reused_with_different_content")
            return dict(observation_id=oid, tender_id=stored["tender_id"], result="retry")
        last = db.execute("""
            SELECT event FROM observations WHERE record_id=? ORDER BY seq DESC LIMIT 1
        """, (rid,)).fetchone()
        previous = json.loads(last[0]) if last else None
        if previous:
            require(previous["metadata"]["observed_at"] <= event["metadata"]["observed_at"],
                    "Out-of-order record history")
        else:
            require(event["kind"] != "removed", "No source record to remove")
        tender = self._choose(event, previous)
        authority = event["profile"]["buyer"]
        owner = db.execute("SELECT authority FROM opportunities WHERE tender_id=?", (tender,)).fetchone()
        if owner and owner[0] != authority:
            raise BindingConflict("authority_conflict")
        if not owner:
            db.execute("INSERT INTO opportunities VALUES (?,?)", (tender, authority))
        if not previous:
            db.execute("INSERT INTO records VALUES (?,?)", (rid, tender))
        basis, confidence = _assess(event)
        predecessor = previous["observation_id"] if previous else None
        row = dict(event, tender_id=tender, basis=basis, confidence=confidence,
                   predecessor=predecessor)
        db.execute("""
            INSERT INTO observations (observation_id,record_id,predecessor,event) VALUES (?,?,?,?)
        """, (oid, rid, predecessor, encode(row)))
        for alias in event["aliases"]:
            binding = (*_alias_tuple(alias), tender)
            # The composite PK rejects reassignments. A repeated assertion of the
            # very same binding keeps the first citation and its full history.
            known = db.execute("""
                SELECT 1 FROM aliases WHERE kind=? AND namespace=? AND year=?
                AND round=? AND comparison=? AND tender_id=?
            """, binding).fetchone()
            if not known:
                try:
                    db.execute("INSERT INTO aliases VALUES (?,?,?,?,?,?,?)", (*binding, oid))
                except sqlite3.IntegrityError as exc:
                    if exc.sqlite_errorcode in (sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY,
                                                sqlite3.SQLITE_CONSTRAINT_UNIQUE):
                        raise BindingConflict("alias_conflict") from exc
                    raise
        return dict(observation_id=oid, tender_id=tender, result="inserted")

    def apply(self, panel):
        """Append a validated batch or roll back on any conflict, including the last row."""
        events = prepare(panel)
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            receipts = [self._insert(event) for event in events]
            # Check the complete pending register before commit. A conflicting
            # identifier later in this batch also invalidates a new approval.
            for event, receipt in zip(events, receipts):
                if event["approval"] and receipt["result"] == "inserted":
                    others = self._db.execute("""
                        SELECT comparison, year, round, namespace FROM aliases
                        JOIN opportunities USING (tender_id)
                        WHERE authority=? AND tender_id<>?
                    """, (event["profile"]["buyer"], receipt["tender_id"]))
                    check_review_scope(event, others)
            return receipts

    def snapshot(self):
        """Return a detached private export from one consistent read transaction."""
        with self._db:
            self._db.execute("BEGIN")
            events = [json.loads(row[0]) for row in self._db.execute(
                "SELECT event FROM observations ORDER BY seq")]
            aliases = self._db.execute("""
                SELECT kind,tender_id,evidence_id FROM aliases ORDER BY rowid
            """).fetchall()
        return _project(events, aliases)


def _project(events, bindings):
    by_id, records, identities, warnings = {}, {}, {}, []
    for event in events:
        oid, rid, tender = event["observation_id"], event["record_id"], event["tender_id"]
        by_id[oid] = event
        records[rid] = dict(record_id=rid, record=event["record"], tender_id=tender,
                            source_key=event["profile"]["source_key"], latest=oid,
                            removed=event["kind"] == "removed")
        identity = identities.setdefault(tender, dict(tender_id=tender, provisional=True,
                                                     review_required=True))
        if event["confidence"] in ("high", "reviewed"):
            identity.update(provisional=False, review_required=False)
        elif event["confidence"] == "low":
            warnings.append(dict(observation_id=oid, code="missing_official_id"))
        if event["kind"] == "removed":
            warnings.append(dict(observation_id=oid, code="source_row_removed"))
        deadline = event["fields"].get("deadline")
        if deadline and not deadline["source_time"]["utc"]:
            warnings.append(dict(observation_id=oid, code="unresolved_deadline"))
    aliases = []
    for kind, tender, oid in bindings:
        source = by_id[oid]
        alias, = (a for a in source["aliases"] if a["kind"] == kind)
        aliases.append(dict(alias, tender_id=tender, observation_id=oid))
    return dict(public_identity=list(identities.values()), records=list(records.values()),
                aliases=aliases, observations=events, warnings=warnings,
                fetch_allowed=False, publication_allowed=False)


def resolve(panel, *, database=None):
    """Append locally and export. Omit database for a fresh in-memory ledger."""
    with Ledger(database) as ledger:
        receipts = ledger.apply(panel)
        return dict(ledger.snapshot(), receipts=receipts)
