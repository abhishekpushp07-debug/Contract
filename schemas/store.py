"""Migrate an entire bounded C040 database while old clients remain usable."""
from functools import lru_cache
import json
import os
from pathlib import Path
import sqlite3
import stat

from identity.model import encode
from network.rules import identifier
from policy.model import require
from revisions import Ledger
from revisions.ledger import APP_ID
from revisions.model import digest, stream, watch_id
from validators.metadata import utc

# Components are C040 identifiers or channel names. None can contain ':'.
ROUTE = "scope||':'||event||':'||watcher||':'||channel"
EXPAND = (
    "ALTER TABLE outbox ADD COLUMN route TEXT",
    "CREATE UNIQUE INDEX alert_route ON outbox(route)",
    "CREATE TABLE rollout(singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
    "active INTEGER NOT NULL CHECK(active IN (0,1)))",
    "INSERT INTO rollout VALUES(1,0)",
    "CREATE TABLE copied(route TEXT PRIMARY KEY NOT NULL REFERENCES outbox(route), "
    "batch INTEGER NOT NULL CHECK(batch>0))",
    "CREATE TABLE checkpoints(batch INTEGER PRIMARY KEY, rows INTEGER NOT NULL)",
    # Old writers insert with explicit columns. Derive the route inside that commit.
    f"""CREATE TRIGGER dual_write AFTER INSERT ON outbox
        BEGIN UPDATE outbox SET route={ROUTE} WHERE rowid=NEW.rowid; END""",
    """CREATE TRIGGER fix_address BEFORE UPDATE OF scope,event,watcher,channel ON outbox
       BEGIN SELECT RAISE(ABORT,'Immutable address'); END""",
    """CREATE TRIGGER retain_alert BEFORE DELETE ON outbox
       BEGIN SELECT RAISE(ABORT,'Retain alert'); END""",
    """CREATE TRIGGER retain_revision BEFORE DELETE ON history
       BEGIN SELECT RAISE(ABORT,'Retain revision'); END""",
    """CREATE TRIGGER immutable_revision BEFORE UPDATE ON history
       BEGIN SELECT RAISE(ABORT,'Immutable revision'); END""",
)
REVERSE = (
    "DROP TRIGGER immutable_revision", "DROP TRIGGER retain_revision",
    "DROP TRIGGER retain_alert", "DROP TRIGGER fix_address", "DROP TRIGGER dual_write",
    "DROP TABLE checkpoints", "DROP TABLE copied", "DROP TABLE rollout",
    "DROP INDEX alert_route", "ALTER TABLE outbox DROP COLUMN route",
)
DETAILS = "state,changed_at,worker,expires,fence,attempt"
ORDER = " ORDER BY scope,event,watcher,channel"


def _checksum(db):
    rows = db.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name")
    return digest([list(row) for row in rows])


@lru_cache(maxsize=1)
def _known():
    with Ledger() as clean:
        v1 = _checksum(clean.db)
        for sql in EXPAND:
            clean.db.execute(sql)
        return v1, _checksum(clean.db)


def _scopes(scopes):
    require(isinstance(scopes, list) and 1 <= len(scopes) <= 256, "Specify every stream")
    by_id = {stream(scope): scope for scope in scopes}
    require(len(by_id) == len(scopes), "Repeated scope")
    return dict(sorted(by_id.items()))


def _check_delivery(row):
    watch_id(row["watcher"], row["channel"])
    utc(row["changed_at"])
    state = row["state"]
    require(state in ("pending", "leased", "confirmed", "ambiguous", "suppressed"),
            "Unexpected intent state")
    fence = row["fence"]
    require(type(fence) is int and fence >= 0 and (state != "pending" or not fence),
            "Unexpected fence")
    if state == "leased":
        identifier(row["worker"])
        require(fence and utc(row["expires"]) > utc(row["changed_at"]), "Invalid lease")
    else:
        require(row["worker"] is None and row["expires"] is None, "Detached lease")
    if state in ("confirmed", "ambiguous"):
        require(isinstance(row["attempt"], str), "Missing receipt")
        receipt = json.loads(row["attempt"])
        identifier(receipt["worker"])
        require(fence and encode(dict(outcome=state, worker=receipt["worker"], fence=fence,
                                      at=row["changed_at"])) == row["attempt"], "Invalid receipt")
        row["attempt"] = receipt
    else:
        require(row["attempt"] is None, "Unexpected attempt")


class Store(Ledger):
    """Open an existing private ledger without initializing or changing its schema."""

    def __init__(self, database, scopes):
        self.targets = _scopes(scopes)
        path = Path(database).absolute()
        require(all(not p.is_symlink() for p in (path, *path.parents)), "Use a private ledger")
        info = path.stat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
                and not info.st_mode & 0o077 and 0 < info.st_size <= 64 << 20, "Invalid ledger")
        self.db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, isolation_level=None,
                                  timeout=2)
        try:
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA trusted_schema=OFF")
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1 << 20)
            require(self.db.execute("PRAGMA application_id").fetchone()[0] == APP_ID,
                    "Expected C040 ledger")
        except BaseException:
            self.db.close()
            raise

    def version(self):
        known = _known()
        checksum = _checksum(self.db)
        require(checksum in known, "Schema checksum mismatch")
        return 1 + known.index(checksum)

    def guard(self):
        version = self.version()
        count, size = self.db.execute(
            "SELECT count(*),sum(length(cast(observation as blob))+"
            "length(cast(projection as blob))) FROM history").fetchone()
        require(0 < count <= 256 and size <= 16 << 20, "History outside migration limits")
        require(self.db.execute("SELECT count(*) FROM outbox").fetchone()[0] <= 4096,
                "Outbox outside migration limits")
        actual = {r[0] for r in self.db.execute("SELECT DISTINCT scope FROM history")}
        require(actual == set(self.targets), "Scope inventory differs")
        require(self.db.execute("PRAGMA foreign_key_check").fetchone() is None, "Orphan binding")
        if version == 2:
            row = self.db.execute("SELECT active FROM rollout WHERE singleton=1").fetchone()
            require(row is not None, "Missing rollout state")
            wrong = self.db.execute(f"SELECT 1 FROM outbox WHERE route != {ROUTE} LIMIT 1")
            require(wrong.fetchone() is None, "Changed alert address")
            if row[0]:
                require(not self.gap(), "Incomplete active projection")
        return version

    def gap(self):
        return self.db.execute("SELECT count(*) FROM outbox WHERE route IS NULL").fetchone()[0]

    def active(self):
        return bool(self.db.execute("SELECT active FROM rollout").fetchone()[0])

    def legacy(self):
        events = []
        identities = {}
        clocks = {}
        for scope in self.targets.values():
            timeline = self._rebuild(scope)
            require(timeline, "Unknown scope")
            self._check_intents(scope, timeline)
            for event in timeline:
                clocks[event["event_id"]] = event["known_at"]
                binding = (scope["source_key"], scope["tenant"], scope["selector"],
                           scope["tender_id"], event["reference"])
                require(identities.setdefault(event["identity"], binding) == binding,
                        "Conflicting identity evidence")
            events.extend(timeline)
        rows = self.db.execute("SELECT scope,event,watcher,channel," + DETAILS + " FROM outbox" + ORDER)
        alerts = [dict(row) for row in rows]
        for alert in alerts:
            _check_delivery(alert)
            issued = clocks[alert["event"]]
            require(alert["changed_at"] >= issued and
                    (alert["state"] != "pending" or alert["changed_at"] == issued),
                    "Reversed delivery time")
        return dict(events=events, alerts=alerts)

    def projected(self, use_routes):
        # The newer reader uses the stored C040 projection. The legacy reader
        # independently rebuilds all revisions from observations and prior facts.
        query = "SELECT projection FROM history ORDER BY scope,number"
        events = [json.loads(row[0]) for row in self.db.execute(query)]
        if use_routes:
            rows = self.db.execute("SELECT route," + DETAILS + " FROM outbox ORDER BY route")
            alerts = []
            for entry in rows:
                row = dict(entry)
                sid, event, watcher, channel = row.pop("route").split(":")
                alerts.append(dict(row, scope=sid, event=event, watcher=watcher, channel=channel))
            alerts.sort(key=lambda a: (a["scope"], a["event"], a["watcher"], a["channel"]))
        else:
            alerts = [dict(r) for r in self.db.execute(
                "SELECT scope,event,watcher,channel," + DETAILS + " FROM outbox" + ORDER)]
        for alert in alerts:
            if alert["attempt"] is not None:
                alert["attempt"] = json.loads(alert["attempt"])
        return dict(events=events, alerts=alerts)

    def compare(self, routes):
        old, new = self.legacy(), self.projected(routes)
        require(encode(old) == encode(new), "Reader disagreement")
        return old

    def receipts(self):
        return [dict(row) for row in self.db.execute("SELECT * FROM checkpoints ORDER BY batch")]

    def restore(self):
        """The row-level journal commits with each route. Never trust a cursor to skip work."""
        done = [dict(r) for r in self.db.execute(
            "SELECT batch,count(*) AS rows FROM copied GROUP BY batch ORDER BY batch")]
        require([r["batch"] for r in done] == list(range(1, len(done)+1)), "Journal gap")
        if done == self.receipts():
            return False
        self.db.execute("DELETE FROM checkpoints")
        self.db.executemany("INSERT INTO checkpoints VALUES(:batch,:rows)", done)
        return True

    def copy_next(self, size):
        # Another connection's commit invalidates the inventory check. Local
        # commits only fill routes, so avoid rescanning a large history for each row.
        epoch = self.db.execute("PRAGMA data_version").fetchone()[0]
        if epoch != getattr(self, "_copy_epoch", None):
            require(self.guard() == 2, "Expand before backfill")
            self._copy_epoch = epoch
        keys = self.db.execute(f"SELECT rowid,{ROUTE} FROM outbox WHERE route IS NULL"
                               + ORDER + " LIMIT ?", (size,)).fetchall()
        if not keys:
            return None
        require(not self.active(), "Missing active rows")
        batch = self.db.execute("SELECT coalesce(max(batch),0)+1 FROM checkpoints").fetchone()[0]
        self.db.executemany("UPDATE outbox SET route=? WHERE rowid=? AND route IS NULL",
                            ((route, rowid) for rowid, route in keys))
        self.db.executemany("INSERT INTO copied VALUES(?,?)", ((r, batch) for _, r in keys))
        self.db.execute("INSERT INTO checkpoints VALUES(?,?)", (batch, len(keys)))
        return dict(batch=batch, rows=len(keys))

    def status(self):
        with self._transaction(write=False):
            version = self.guard()
            expanded = version == 2
            routes = expanded and self.active()
            snapshot = self.compare(routes)
            alerts = snapshot["alerts"]
            pending = [r for r in alerts if r["state"] == "pending"]
            events = snapshot["events"]
            return dict(version=version, checksum=_checksum(self.db), served="route" if routes else "legacy",
                        checkpoint_rows=self.receipts() if expanded else [],
                        gap=self.gap() if expanded else None, readers_equal=True,
                        counts=dict(tenders=len({r["scope"]["tender_id"] for r in events}),
                                    revisions=len(events), alerts=len(alerts), pending=len(pending)),
                        snapshot_sha256=digest(snapshot), pending_sha256=digest(pending))

    def change(self, step):
        with self._transaction():
            version = self.guard()
            if step == "expand" and version == 1:
                for sql in EXPAND:
                    self.db.execute(sql)
            elif step == "reverse" and version == 2:
                self.compare(self.active())
                for sql in REVERSE:
                    self.db.execute(sql)
            elif step == "cutover":
                require(version == 2, "Expand before cutover")
                self.restore()
                if self.gap():
                    return "held"
                self.compare(True)
                self.db.execute("UPDATE rollout SET active=1")
            elif step == "lose_checkpoint":
                require(version == 2 and self.receipts(), "No checkpoint to lose")
                self.db.execute("DELETE FROM checkpoints WHERE batch=(SELECT max(batch) FROM checkpoints)")
            elif step == "restore":
                require(version == 2, "No projection")
                return "restored" if self.restore() else "unchanged"
            elif step == "retire":
                # C040 still requires all four components for primary and foreign keys.
                return "postponed"
            self.guard()
            return "ok"


def read_snapshot(database, scopes, *, reader="new"):
    """Read a complete private snapshot at a single SQLite read version."""
    require(reader in ("old", "new"), "Unexpected reader")
    with Store(database, scopes) as db, db._transaction(write=False):
        routes = db.guard() == 2 and db.active()
        if reader == "old":
            return db.legacy()
        new = db.projected(routes)
        require(encode(new) == encode(db.legacy()), "Invalid projection")
        return new
