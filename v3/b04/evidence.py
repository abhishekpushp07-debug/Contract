"""B04 group 5 (run evidence): separate timestamps, freshness, window coverage, restart replay and lag metrics."""
from datetime import timedelta

from v3.b04.common import Rejected, at, connect, iso, minutes_between, sha, tx

TIMES = ("planned", "publisher", "fetched", "indexed", "searchable", "public")
DOWNSTREAM = ("indexed", "searchable", "public")


# B04.21 ---------------------------------------------------------------------------------------------------------
def new_record(notice):
    return {"notice": notice, **{name: None for name in TIMES}}


def apply_event(record, event):
    """B04.21 Each time comes from its own event; downstream times only from a confirmed transition."""
    kind = event["kind"]
    if kind not in TIMES:
        raise Rejected("unknown-time", kind=kind)
    if kind in DOWNSTREAM and not event.get("confirmed"):
        return record, "ignored-unconfirmed"
    if record[kind] is not None:
        return record, "already-set"
    return dict(record, **{kind: event["at"]}), "set"


def timeline(notice, events):
    record, log = new_record(notice), []
    for event in events:
        record, result = apply_event(record, event)
        log.append((event["kind"], result))
    lag = (minutes_between(at(record["publisher"]), at(record["fetched"]))
           if record["publisher"] and record["fetched"] else None)
    return {"record": record, "log": log, "publication_to_fetch_minutes": lag}


# B04.22 ---------------------------------------------------------------------------------------------------------
def finish_run(state, run, now):
    """B04.22 Record completion on every exit; move last-complete only when pages and controls all pass."""
    missing = [p for p in range(1, run["page_count"] + 1) if p not in run["pages"]]
    ok = run["http_ok"] and not missing and run["controls_ok"]
    out = dict(state, attempt_completed=iso(now), last_outcome="complete" if ok else "incomplete", gaps=missing,
               last_run=run["run_id"])
    if ok:
        out["last_complete"] = iso(now)
    return out


# B04.23 ---------------------------------------------------------------------------------------------------------
def coverage(source, starts, interval_s, runs, as_of, needed=3, span_hours=24):
    """B04.23 Match planned windows with finished runs; qualify only when 3 full windows cover a day or more, keeping misses."""
    windows, done_times = [], []
    for text in starts:
        start = at(text)
        end = start + timedelta(seconds=interval_s)
        hit = [r for r in runs if r["complete"] and start <= at(r["started"]) < end]
        if hit:
            windows.append({"window": text, "status": "complete", "run": hit[0]["run_id"]})
            done_times.append(at(hit[0]["completed"]))
        elif end <= as_of:
            windows.append({"window": text, "status": "missed", "run": None})
        else:
            windows.append({"window": text, "status": "open", "run": None})
    span = round((max(done_times) - min(done_times)).total_seconds() / 3600, 3) if len(done_times) > 1 else 0
    return {"source": source, "windows": windows, "complete": len(done_times), "span_hours": span,
            "missed": [w["window"] for w in windows if w["status"] == "missed"],
            "qualifies": len(done_times) >= needed and span >= span_hours}


# B04.24 ---------------------------------------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS checkpoint(source TEXT PRIMARY KEY, page INTEGER NOT NULL, cursor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS emitted(event_id TEXT PRIMARY KEY, source TEXT NOT NULL, notice TEXT NOT NULL,
  correction TEXT NOT NULL, page INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS outbox(seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(job_id TEXT PRIMARY KEY, source TEXT NOT NULL, page INTEGER NOT NULL,
  acked INTEGER NOT NULL);
"""


class Stopped(RuntimeError):
    """Synthetic crash point: the transaction committed but the job was not acknowledged."""


def open_events(path):
    return connect(path, SCHEMA)


def event_id(source, notice, correction):
    return "EV-" + sha(f"{source}|{notice}|{correction}")[:16]


def process_page(conn, job_id, source, page, records, stop_before_ack=False):
    """B04.24 Commit public event IDs with the checkpoint; a replayed page emits nothing already emitted."""
    emitted, suppressed = [], []
    with tx(conn):
        conn.execute("INSERT OR IGNORE INTO jobs VALUES (?, ?, ?, 0)", (job_id, source, page))
        for row in records:
            ident = event_id(source, row["notice"], row["correction"])
            cur = conn.execute("INSERT OR IGNORE INTO emitted VALUES (?, ?, ?, ?, ?)",
                               (ident, source, row["notice"], row["correction"], page))
            if cur.rowcount == 1:
                conn.execute("INSERT INTO outbox(event_id) VALUES (?)", (ident,))
                emitted.append(ident)
            else:
                suppressed.append(ident)
        conn.execute("INSERT OR REPLACE INTO checkpoint VALUES (?, ?, ?)", (source, page, f"page-{page}"))
    if stop_before_ack:
        raise Stopped(job_id)
    conn.execute("UPDATE jobs SET acked=1 WHERE job_id=?", (job_id,))
    return {"job": job_id, "page": page, "emitted": emitted, "suppressed": suppressed}


def resume(conn, source, pages):
    """B04.24 On restart replay the accepted checkpoint page of each unacknowledged job."""
    cp = conn.execute("SELECT page FROM checkpoint WHERE source=?", (source,)).fetchone()
    out = []
    for job in conn.execute("SELECT job_id FROM jobs WHERE source=? AND acked=0 ORDER BY job_id", (source,)).fetchall():
        out.append(process_page(conn, job["job_id"], source, cp["page"], pages[cp["page"]]))
    return out


def event_state(conn):
    return {"checkpoints": [dict(r) for r in conn.execute("SELECT * FROM checkpoint ORDER BY source")],
            "outbox": [r["event_id"] for r in conn.execute("SELECT event_id FROM outbox ORDER BY seq")],
            "unacked": [r["job_id"] for r in conn.execute("SELECT job_id FROM jobs WHERE acked=0 ORDER BY job_id")]}


# B04.25 ---------------------------------------------------------------------------------------------------------
def amendment_metrics(event, prior_close, sightings, runs):
    """B04.25 Report lag, publication margin, requests and missed windows as separate measures."""
    published = at(event["published"])
    seen = sorted(at(s["seen"]) for s in sightings if (s["notice"], s["version"]) == (event["notice"], event["version"]))
    return {"notice": event["notice"], "version": event["version"], "published": event["published"],
            "prior_close": iso(prior_close), "first_seen": iso(seen[0]) if seen else None,
            "lag_minutes": minutes_between(published, seen[0]) if seen else None,
            "margin_minutes": minutes_between(published, prior_close),
            "requests": sum(r["requests"] for r in runs),
            "missed_windows": [r["window"] for r in runs if r["outcome"] == "missed"]}


# B04-5 ----------------------------------------------------------------------------------------------------------
def sleep_report(source, starts, interval_s, asleep_from, woke_at, runs):
    """B04-5 After a sleep, record each window that ended unrun, the gap, the last success and the catch-up."""
    cover = coverage(source, starts, interval_s, runs, woke_at)
    missed = []
    for w in cover["windows"]:
        start = at(w["window"])
        if w["status"] == "missed" and start < woke_at and start + timedelta(seconds=interval_s) > asleep_from:
            missed.append({"window": w["window"], "cause": "runner-asleep"})
    before = [r for r in runs if r["complete"] and at(r["completed"]) <= asleep_from]
    after = [r for r in runs if at(r["started"]) >= woke_at]
    return {"source": source, "gap": {"from": iso(asleep_from), "to": iso(woke_at)}, "missed": missed,
            "last_success": max(before, key=lambda r: r["completed"])["run_id"] if before else None,
            "catch_up": [{"run": r["run_id"], "complete": r["complete"], "completed": r["completed"]} for r in after]}
