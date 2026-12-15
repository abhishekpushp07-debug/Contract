"""B04 group 1 (runner): durable job store, per-route schedules, window identities, leases and restart recovery."""
from datetime import timedelta
from zoneinfo import ZoneInfo

from v3.b04.common import Rejected, connect, from_ms, iso, ms, sha, tx

SCHEMA = """
CREATE TABLE IF NOT EXISTS workers(worker TEXT PRIMARY KEY, authorised_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sources(source TEXT PRIMARY KEY, enabled INTEGER NOT NULL, access TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(job_id TEXT PRIMARY KEY, source TEXT NOT NULL, function TEXT NOT NULL,
  due INTEGER NOT NULL, state TEXT NOT NULL, reason TEXT, dispatched_by TEXT, dispatched_at INTEGER);
CREATE TABLE IF NOT EXISTS schedules(route TEXT NOT NULL, function TEXT NOT NULL, interval_s INTEGER NOT NULL,
  next_due INTEGER NOT NULL, last_complete INTEGER, PRIMARY KEY(route, function));
CREATE TABLE IF NOT EXISTS windows(window_id TEXT PRIMARY KEY, source TEXT NOT NULL, function TEXT NOT NULL,
  interval_s INTEGER NOT NULL, zone TEXT NOT NULL, start TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',
  generation INTEGER NOT NULL DEFAULT 0, owner TEXT, lease_expires INTEGER,
  UNIQUE(source, function, interval_s, zone, start));
CREATE TABLE IF NOT EXISTS checkpoints(window_id TEXT PRIMARY KEY REFERENCES windows(window_id),
  cursor TEXT NOT NULL, generation INTEGER NOT NULL, written_by TEXT);
"""


def open_store(path):
    return connect(path, SCHEMA)


# B04.01 ---------------------------------------------------------------------------------------------------------
def authorise(conn, worker, reference):
    conn.execute("INSERT OR REPLACE INTO workers VALUES (?, ?)", (worker, reference))


def set_source(conn, source, enabled=True, access="allowed"):
    conn.execute("INSERT OR REPLACE INTO sources VALUES (?, ?, ?)", (source, int(bool(enabled)), access))


def enqueue(conn, job_id, source, function, due):
    cur = conn.execute("INSERT OR IGNORE INTO jobs(job_id, source, function, due, state) VALUES (?, ?, ?, ?, 'queued')",
                       (job_id, source, function, ms(due)))
    return "queued" if cur.rowcount == 1 else "exists"


def wake(conn, worker, now):
    """B04.01 Dispatch due jobs only for an authorised worker whose source is still switched on and access-allowed."""
    if conn.execute("SELECT 1 FROM workers WHERE worker=?", (worker,)).fetchone() is None:
        raise Rejected("worker-not-authorised", worker=worker)
    out = []
    with tx(conn):
        due = conn.execute("SELECT job_id, source FROM jobs WHERE state='queued' AND due<=? ORDER BY due, job_id",
                           (ms(now),)).fetchall()
        for row in due:
            src = conn.execute("SELECT enabled, access FROM sources WHERE source=?", (row["source"],)).fetchone()
            if src is None or not src["enabled"]:
                state, reason = "held", "source-disabled"
            elif src["access"] != "allowed":
                state, reason = "held", f"access-{src['access']}"
            else:
                state, reason = "dispatched", None
            conn.execute("UPDATE jobs SET state=?, reason=?, dispatched_by=?, dispatched_at=? "
                         "WHERE job_id=? AND state='queued'", (state, reason, worker, ms(now), row["job_id"]))
            out.append({"job": row["job_id"], "state": state, "reason": reason})
    return out


def jobs(conn):
    return [{"job": r["job_id"], "source": r["source"], "function": r["function"], "due": iso(from_ms(r["due"])),
             "state": r["state"], "reason": r["reason"], "by": r["dispatched_by"]}
            for r in conn.execute("SELECT * FROM jobs ORDER BY job_id")]


# B04.02 ---------------------------------------------------------------------------------------------------------
def plan_route(conn, route, intervals, first_due):
    for function, seconds in sorted(intervals.items()):
        conn.execute("INSERT OR IGNORE INTO schedules(route, function, interval_s, next_due) VALUES (?, ?, ?, ?)",
                     (route, function, seconds, ms(first_due)))


def complete(conn, route, function, now, coverage_ok):
    """B04.02 Advance only the finished function, and only when its completeness check passed."""
    if not coverage_ok:
        return {"route": route, "function": function, "advanced": False, "reason": "completeness-failed"}
    row = conn.execute("SELECT interval_s FROM schedules WHERE route=? AND function=?", (route, function)).fetchone()
    if row is None:
        raise Rejected("unknown-schedule", route=route, function=function)
    nxt = now + timedelta(seconds=row["interval_s"])
    conn.execute("UPDATE schedules SET next_due=?, last_complete=? WHERE route=? AND function=?",
                 (ms(nxt), ms(now), route, function))
    return {"route": route, "function": function, "advanced": True, "next_due": iso(nxt)}


def overdue(conn, route, now):
    return [{"function": r["function"], "due": iso(from_ms(r["next_due"]))} for r in conn.execute(
        "SELECT function, next_due FROM schedules WHERE route=? AND next_due<=? ORDER BY function", (route, ms(now)))]


def schedule(conn, route):
    return {r["function"]: {"next_due": iso(from_ms(r["next_due"])), "last_complete": iso(from_ms(r["last_complete"]))}
            for r in conn.execute("SELECT * FROM schedules WHERE route=? ORDER BY function", (route,))}


# B04.03 ---------------------------------------------------------------------------------------------------------
def window_key(source, function, interval_s, zone, moment):
    """B04.03 One run identity from source, function, interval and zone-local window start."""
    local = moment.astimezone(ZoneInfo(zone))
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    start = midnight + timedelta(seconds=int((local - midnight).total_seconds() // interval_s) * interval_s)
    key = f"{source}|{function}|{interval_s}|{zone}|{start.isoformat()}"
    return "W-" + sha(key)[:16], start.isoformat()


def open_window(conn, source, function, interval_s, zone, moment, cursor):
    """B04.03 Insert the window row and its first checkpoint in one transaction; a repeat derives the same row."""
    window_id, start = window_key(source, function, interval_s, zone, moment)
    with tx(conn):
        cur = conn.execute("INSERT OR IGNORE INTO windows(window_id, source, function, interval_s, zone, start) "
                           "VALUES (?, ?, ?, ?, ?, ?)", (window_id, source, function, interval_s, zone, start))
        created = cur.rowcount == 1
        if created:
            conn.execute("INSERT INTO checkpoints(window_id, cursor, generation) VALUES (?, ?, 0)", (window_id, cursor))
    return {"window": window_id, "start": start, "created": created}


def windows(conn):
    return [dict(r) for r in conn.execute(
        "SELECT w.window_id, w.source, w.function, w.start, w.status, w.generation, w.owner, c.cursor, c.written_by "
        "FROM windows w JOIN checkpoints c USING(window_id) ORDER BY w.window_id")]


# B04.04 ---------------------------------------------------------------------------------------------------------
def claim(conn, window_id, worker, now, ttl_s):
    """B04.04 Claim a free or expired lease and bump its generation."""
    with tx(conn):
        row = conn.execute("SELECT generation, owner, lease_expires, status FROM windows WHERE window_id=?",
                           (window_id,)).fetchone()
        if row is None:
            raise Rejected("unknown-window", window=window_id)
        if row["status"] != "open":
            return {"claimed": False, "reason": "window-closed", "generation": row["generation"]}
        if row["owner"] is not None and row["lease_expires"] > ms(now):
            return {"claimed": False, "reason": "lease-held", "owner": row["owner"], "generation": row["generation"]}
        generation = row["generation"] + 1
        conn.execute("UPDATE windows SET generation=?, owner=?, lease_expires=? WHERE window_id=? AND generation=?",
                     (generation, worker, ms(now + timedelta(seconds=ttl_s)), window_id, row["generation"]))
    return {"claimed": True, "worker": worker, "generation": generation,
            "expires": iso(now + timedelta(seconds=ttl_s))}


def commit(conn, window_id, worker, generation, now, cursor, finish=False):
    """B04.04 Write a checkpoint only for the current generation of an unexpired lease."""
    with tx(conn):
        cur = conn.execute(
            "UPDATE checkpoints SET cursor=?, generation=?, written_by=? WHERE window_id=? AND EXISTS ("
            "SELECT 1 FROM windows WHERE window_id=? AND generation=? AND owner=? AND lease_expires>? AND status='open')",
            (cursor, generation, worker, window_id, window_id, generation, worker, ms(now)))
        if cur.rowcount != 1:
            raise Rejected("stale-lease", window=window_id, worker=worker, generation=generation)
        if finish:
            conn.execute("UPDATE windows SET status='done', owner=NULL, lease_expires=NULL WHERE window_id=?",
                         (window_id,))
    return {"window": window_id, "cursor": cursor, "generation": generation, "finished": finish}


# B04.05 ---------------------------------------------------------------------------------------------------------
def scan_abandoned(conn, now):
    return [{"window": r["window_id"], "generation": r["generation"], "owner": r["owner"],
             "expired": r["lease_expires"] <= ms(now)}
            for r in conn.execute("SELECT window_id, generation, owner, lease_expires FROM windows "
                                  "WHERE status='open' AND owner IS NOT NULL ORDER BY window_id")]


def take(conn, candidate, worker, now, ttl_s):
    """B04.05 Conditional claim: succeeds only if the scanned generation is still current and expired."""
    cur = conn.execute("UPDATE windows SET generation=generation+1, owner=?, lease_expires=? WHERE window_id=? "
                       "AND generation=? AND status='open' AND lease_expires<=?",
                       (worker, ms(now + timedelta(seconds=ttl_s)), candidate["window"], candidate["generation"],
                        ms(now)))
    return cur.rowcount == 1


def recover(conn, worker, now, ttl_s, candidates=None):
    """B04.05 At startup claim only expired leases of unfinished windows."""
    out = []
    for item in scan_abandoned(conn, now) if candidates is None else candidates:
        if not item["expired"]:
            out.append({"window": item["window"], "action": "wait-live-lease", "generation": item["generation"]})
        elif take(conn, item, worker, now, ttl_s):
            out.append({"window": item["window"], "action": "claimed", "generation": item["generation"] + 1})
        else:
            out.append({"window": item["window"], "action": "lost-race", "generation": item["generation"]})
    return out
