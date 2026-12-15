"""B04 group 4 (failure handling): durable Retry-After gates, backoff, attempt caps, incidents and recovery scans."""
from datetime import timedelta

from district.reader import _CHALLENGE
from retry.response import retry_after
from retry.rules import backoff
from v3.b04.common import at, connect, from_ms, iso, ms, tx

SCHEMA = """
CREATE TABLE IF NOT EXISTS gates(route TEXT PRIMARY KEY, earliest INTEGER NOT NULL, basis TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS review(route TEXT PRIMARY KEY, reason TEXT NOT NULL, since INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS attempts(window_id TEXT PRIMARY KEY, route TEXT NOT NULL, count INTEGER NOT NULL,
  max_attempts INTEGER NOT NULL, outcome TEXT, last_reason TEXT);
CREATE TABLE IF NOT EXISTS success(route TEXT PRIMARY KEY, run_id TEXT NOT NULL, checkpoint TEXT NOT NULL,
  at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS incidents(route TEXT NOT NULL, missed_from INTEGER NOT NULL, missed_to INTEGER NOT NULL,
  source TEXT NOT NULL, last_success TEXT, reason TEXT NOT NULL, occurrences INTEGER NOT NULL,
  PRIMARY KEY(route, missed_from, missed_to));
"""


def open_failures(path):
    return connect(path, SCHEMA)


# B04.16 ---------------------------------------------------------------------------------------------------------
def note_retry_after(conn, route, header, now, limits=()):
    """B04.16 Store the latest of a valid publisher retry time and other limits as one absolute instant."""
    candidates = [(when, name) for name, when in limits]
    try:
        candidates.append((retry_after(header, now), "retry-after"))
        valid = True
    except ValueError:
        valid = False
    row = conn.execute("SELECT earliest, basis FROM gates WHERE route=?", (route,)).fetchone()
    if row is not None:
        candidates.append((from_ms(row["earliest"]), row["basis"]))
    if not candidates:
        return {"route": route, "valid_header": valid, "earliest": None, "basis": None}
    earliest, basis = max(candidates, key=lambda c: (c[0], c[1]))
    conn.execute("INSERT OR REPLACE INTO gates VALUES (?, ?, ?)", (route, ms(earliest), basis))
    return {"route": route, "valid_header": valid, "earliest": iso(earliest), "basis": basis}


def may_request(conn, route, now):
    """B04.16 No request before the stored instant; an open access review blocks regardless of time."""
    held = conn.execute("SELECT reason FROM review WHERE route=?", (route,)).fetchone()
    if held is not None:
        return {"route": route, "allowed": False, "basis": f"review:{held['reason']}"}
    row = conn.execute("SELECT earliest, basis FROM gates WHERE route=?", (route,)).fetchone()
    if row is not None and ms(now) < row["earliest"]:
        return {"route": route, "allowed": False, "basis": row["basis"], "earliest": iso(from_ms(row["earliest"]))}
    return {"route": route, "allowed": True}


# B04.17 ---------------------------------------------------------------------------------------------------------
TEMPORARY = {429, 500, 502, 503, 504}
POLICY = {"limits": {"base_seconds": 30, "minimum_seconds": 1, "jitter_seconds": 15}, "seed": "b04-synthetic"}


def classify(response):
    """B04.17 A challenge page is recognised before status, so an HTTP 200 challenge is not success."""
    if response.get("error") in ("timeout", "reset"):
        return "temporary"
    found = _CHALLENGE.search(response.get("body", ""))
    if found and "maintenance" not in found.group(0).casefold():
        return "challenge"
    if response["status"] in TEMPORARY:
        return "temporary"
    return "ok" if response["status"] == 200 else "permanent"


def retry_run(route, responses, start, cap_s=1800):
    """B04.17 Capped exponential backoff with seeded jitter on temporary failures; halt at a challenge."""
    now, log = start, []
    for number, response in enumerate(responses, 1):
        kind = classify(response)
        entry = {"attempt": number, "at": iso(now), "class": kind}
        log.append(entry)
        if kind != "temporary":
            state = {"challenge": "review", "ok": "done"}.get(kind, "failed")
            return {"route": route, "attempts": log, "state": state, "next_retry": None}
        when, _ = backoff(POLICY, route, number, now, {})
        nxt = min(at(when), now + timedelta(seconds=cap_s))
        entry.update(retry_at=iso(nxt), delay_s=int((nxt - now).total_seconds()))
        now = nxt
    return {"route": route, "attempts": log, "state": "waiting", "next_retry": iso(now)}


def enter_review(conn, route, reason, now):
    conn.execute("INSERT OR IGNORE INTO review VALUES (?, ?, ?)", (route, reason, ms(now)))


def clear_review(conn, route):
    conn.execute("DELETE FROM review WHERE route=?", (route,))


# B04.18 ---------------------------------------------------------------------------------------------------------
def record_success(conn, route, run_id, checkpoint, now):
    conn.execute("INSERT OR REPLACE INTO success VALUES (?, ?, ?, ?)", (route, run_id, checkpoint, ms(now)))


def dispatch_attempt(conn, window_id, route, max_attempts):
    """B04.18 Count the attempt in the store before sending it; refuse windows already sealed or out of attempts."""
    with tx(conn):
        conn.execute("INSERT OR IGNORE INTO attempts(window_id, route, count, max_attempts) VALUES (?, ?, 0, ?)",
                     (window_id, route, max_attempts))
        row = conn.execute("SELECT * FROM attempts WHERE window_id=?", (window_id,)).fetchone()
        if conn.execute("SELECT 1 FROM review WHERE route=?", (route,)).fetchone() is not None:
            return {"window": window_id, "dispatched": False, "reason": "access-review"}
        if row["outcome"]:
            return {"window": window_id, "dispatched": False, "reason": f"window-{row['outcome']}"}
        if row["count"] >= row["max_attempts"]:
            return {"window": window_id, "dispatched": False, "reason": "attempts-exhausted"}
        conn.execute("UPDATE attempts SET count=count+1 WHERE window_id=?", (window_id,))
    return {"window": window_id, "dispatched": True, "attempt": row["count"] + 1}


def report_attempt(conn, window_id, result, now, run_id=None, checkpoint=None):
    """B04.18 Success advances the route checkpoint; the last allowed failure seals the window as failed."""
    with tx(conn):
        row = conn.execute("SELECT * FROM attempts WHERE window_id=?", (window_id,)).fetchone()
        if result == "ok":
            conn.execute("UPDATE attempts SET outcome='complete' WHERE window_id=?", (window_id,))
            conn.execute("INSERT OR REPLACE INTO success VALUES (?, ?, ?, ?)",
                         (row["route"], run_id, checkpoint, ms(now)))
            outcome = "complete"
        else:
            outcome = "failed" if row["count"] >= row["max_attempts"] else None
            conn.execute("UPDATE attempts SET outcome=?, last_reason=? WHERE window_id=?", (outcome, result, window_id))
    return {"window": window_id, "attempt": row["count"], "result": result, "outcome": outcome}


def window_state(conn, window_id):
    row = conn.execute("SELECT * FROM attempts WHERE window_id=?", (window_id,)).fetchone()
    return None if row is None else dict(row)


def last_success(conn, route):
    row = conn.execute("SELECT run_id, checkpoint, at FROM success WHERE route=?", (route,)).fetchone()
    return None if row is None else {"run_id": row["run_id"], "checkpoint": row["checkpoint"],
                                     "at": iso(from_ms(row["at"]))}


# B04.19 ---------------------------------------------------------------------------------------------------------
def escalate(conn, route, source, missed_from, missed_to, reason):
    """B04.19 One operator incident per route and missed interval; repeats bump a counter and refresh the reason."""
    success = last_success(conn, route)
    conn.execute("INSERT INTO incidents VALUES (?, ?, ?, ?, ?, ?, 1) ON CONFLICT(route, missed_from, missed_to) "
                 "DO UPDATE SET occurrences=occurrences+1, reason=excluded.reason, last_success=excluded.last_success",
                 (route, ms(missed_from), ms(missed_to), source, success and success["run_id"], reason))
    return incidents(conn, route)


def incidents(conn, route=None):
    query = "SELECT * FROM incidents" + (" WHERE route=?" if route else "") + " ORDER BY route, missed_from"
    return [{"route": r["route"], "source": r["source"], "missed": [iso(from_ms(r["missed_from"])),
                                                                    iso(from_ms(r["missed_to"]))],
             "last_success": r["last_success"], "reason": r["reason"], "occurrences": r["occurrences"]}
            for r in conn.execute(query, (route,) if route else ())]


# B04.20 ---------------------------------------------------------------------------------------------------------
def recovery_scan(checkpoint, access_returned, overlap_s, processed, listing):
    """B04.20 Re-read from the last good observation minus overlap and apply each missed correction once."""
    last_good = at(checkpoint["at"])
    start = last_good - timedelta(seconds=overlap_s)
    applied, skipped, seen = [], [], set(processed)
    rows = sorted((r for r in listing if start <= at(r["published"]) <= access_returned),
                  key=lambda r: (r["published"], r["correction_id"]))
    for row in rows:
        if row["correction_id"] in seen:
            skipped.append(row["correction_id"])
            continue
        seen.add(row["correction_id"])
        applied.append(row["correction_id"])
    return {"checkpoint": dict(checkpoint),
            "recovery": {"from": iso(start), "to": iso(access_returned), "overlap_s": overlap_s,
                         "covers_last_good": start < last_good, "applied": applied, "skipped": skipped},
            "processed": sorted(seen)}
