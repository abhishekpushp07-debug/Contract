"""B04 group 2 (traffic limits): shared host tokens, alias budgets, change lists, final-day plans and reserves."""
from datetime import timedelta

from v3.b04.common import Rejected, at, connect, from_ms, iso, ms, tx

SCHEMA = """
CREATE TABLE IF NOT EXISTS buckets(host TEXT PRIMARY KEY, capacity INTEGER NOT NULL, tokens INTEGER NOT NULL,
  refill_s INTEGER NOT NULL, refill_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS aliases(route TEXT PRIMARY KEY, host TEXT NOT NULL REFERENCES buckets(host));
CREATE TABLE IF NOT EXISTS spends(seq INTEGER PRIMARY KEY AUTOINCREMENT, host TEXT NOT NULL, route TEXT NOT NULL,
  purpose TEXT NOT NULL, at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS outstanding(host TEXT NOT NULL, register TEXT NOT NULL, cursor INTEGER NOT NULL,
  wait_until INTEGER NOT NULL, PRIMARY KEY(host, register));
"""


def open_budget(path):
    return connect(path, SCHEMA)


def set_host(conn, host, capacity, refill_s, now):
    conn.execute("INSERT OR REPLACE INTO buckets VALUES (?, ?, ?, ?, ?)",
                 (host, capacity, capacity, refill_s, ms(now + timedelta(seconds=refill_s))))


def alias(conn, route, host):
    conn.execute("INSERT OR REPLACE INTO aliases VALUES (?, ?)", (route, host))


def resolve(conn, route):
    """B04.07 Every channel of a portal resolves to one host budget key."""
    row = conn.execute("SELECT host FROM aliases WHERE route=?", (route,)).fetchone()
    if row is None:
        raise Rejected("unknown-route", route=route)
    return row["host"]


def tokens(conn, host):
    row = conn.execute("SELECT tokens, refill_at FROM buckets WHERE host=?", (host,)).fetchone()
    return {"tokens": row["tokens"], "refill_at": iso(from_ms(row["refill_at"]))}


def spend(conn, route, now, purpose):
    """B04.06/07 Debit one host token atomically before any request or retry; report the refill time when empty."""
    host = resolve(conn, route)
    with tx(conn):
        row = conn.execute("SELECT refill_s, refill_at FROM buckets WHERE host=?", (host,)).fetchone()
        if row["refill_at"] <= ms(now):
            steps = (ms(now) - row["refill_at"]) // (row["refill_s"] * 1000) + 1
            conn.execute("UPDATE buckets SET tokens=capacity, refill_at=refill_at+? WHERE host=?",
                         (steps * row["refill_s"] * 1000, host))
        cur = conn.execute("UPDATE buckets SET tokens=tokens-1 WHERE host=? AND tokens>=1", (host,))
        if cur.rowcount == 1:
            conn.execute("INSERT INTO spends(host, route, purpose, at) VALUES (?, ?, ?, ?)",
                         (host, route, purpose, ms(now)))
            return {"route": route, "host": host, "purpose": purpose, "served": True}
        wait = conn.execute("SELECT refill_at FROM buckets WHERE host=?", (host,)).fetchone()["refill_at"]
    return {"route": route, "host": host, "purpose": purpose, "served": False, "wait_until": iso(from_ms(wait))}


def spends(conn, host=None):
    query = "SELECT host, route, purpose, at FROM spends" + (" WHERE host=?" if host else "") + " ORDER BY seq"
    return [{"host": r["host"], "route": r["route"], "purpose": r["purpose"], "at": iso(from_ms(r["at"]))}
            for r in conn.execute(query, (host,) if host else ())]


def fetch_register(conn, route, register, pages, now):
    """B04.06 Page through a register one token per page; persist the unserved cursor when the host is empty."""
    host = resolve(conn, route)
    row = conn.execute("SELECT cursor FROM outstanding WHERE host=? AND register=?", (host, register)).fetchone()
    served = []
    for page in range(row["cursor"] if row else 1, pages + 1):
        result = spend(conn, route, now, f"{register}:p{page}")
        if not result["served"]:
            conn.execute("INSERT OR REPLACE INTO outstanding VALUES (?, ?, ?, ?)",
                         (host, register, page, ms(at(result["wait_until"]))))
            return {"register": register, "served": served,
                    "outstanding": {"cursor": page, "wait_until": result["wait_until"]}}
        served.append(page)
    conn.execute("DELETE FROM outstanding WHERE host=? AND register=?", (host, register))
    return {"register": register, "served": served, "outstanding": None}


# B04.08 ---------------------------------------------------------------------------------------------------------
def change_list_plan(pages, permitted, window_id, read_windows, active_ids):
    """B04.08 Read a permitted change register once per window and queue each distinct changed notice once."""
    if not permitted:
        raise Rejected("change-list-not-permitted", window=window_id)
    if window_id in read_windows:
        return {"window": window_id, "read": False, "reason": "already-read-this-window", "enqueued": [],
                "read_windows": sorted(read_windows)}
    seen, enqueued, repeats = set(), [], []
    for number, page in enumerate(pages, 1):
        for row in page:
            notice = row["notice_id"]
            if notice in seen:
                repeats.append({"notice": notice, "page": number})
                continue
            seen.add(notice)
            enqueued.append(notice)
    return {"window": window_id, "read": True, "list_requests": len(pages), "enqueued": enqueued,
            "repeats": repeats, "detail_requests": len(enqueued),
            "not_downloaded": sorted(set(active_ids) - seen),
            "unlisted_changes": sorted(seen - set(active_ids)),
            "read_windows": sorted(set(read_windows) | {window_id})}


# B04.09 ---------------------------------------------------------------------------------------------------------
def final_day_plan(close, normal_min=15, final_min=5, final_hours=2, day_hours=24, paged_from=None, extra_pages=1,
                   retries=0, host=None):
    """B04.09 Count final-day checks, then charge extra pages and retries to the same host."""
    start, switch = close - timedelta(hours=day_hours), close - timedelta(hours=final_hours)
    checks, moment = [], start
    while moment < switch:
        checks.append(moment)
        moment += timedelta(minutes=normal_min)
    normal = len(checks)
    while moment < close:
        checks.append(moment)
        moment += timedelta(minutes=final_min)
    paged = [c for c in checks if paged_from is not None and c >= paged_from]
    extra = len(paged) * extra_pages
    return {"host": host, "first": iso(checks[0]), "last": iso(checks[-1]), "checks": len(checks),
            "normal_checks": normal, "final_checks": len(checks) - normal, "base_requests": len(checks),
            "extra_pages": extra, "retries": retries, "total": len(checks) + extra + retries,
            "cadence": f"{normal_min}/{final_min}"}


# B04.10 ---------------------------------------------------------------------------------------------------------
PRIORITY = ("discovery", "urgent")


def admit(requests, capacity, reserves):
    """B04.10 Grant scheduled discovery and urgent checks from reserves; archive only takes unreserved capacity."""
    left, held, out = capacity, dict(reserves), []
    for item in requests:
        cls = item["cls"]
        free = left - sum(held.values())
        if cls in PRIORITY and held.get(cls, 0) > 0:
            held[cls] -= 1
            left -= 1
            out.append((item["id"], "granted", "reserve"))
        elif free > 0:
            left -= 1
            out.append((item["id"], "granted", "shared"))
        else:
            out.append((item["id"], "deferred", "reserved-for-priority" if cls not in PRIORITY else "host-empty"))
    summary = {}
    for (ident, state, _), item in zip(out, requests):
        summary.setdefault(item["cls"], {"granted": 0, "deferred": 0})[state] += 1
    return {"decisions": out, "summary": summary, "left": left, "reserve_left": held}


# B04-2 ----------------------------------------------------------------------------------------------------------
TIERS = ({"tier": "full", "normal": 15, "final": 5, "disclosure": None},
         {"tier": "slower-30-10", "normal": 30, "final": 10,
          "disclosure": "checks every 30 min, then every 10 min in the final two hours"},
         {"tier": "slower-60-15", "normal": 60, "final": 15,
          "disclosure": "checks every 60 min, then every 15 min in the final two hours"})


def choose_cadence(allowance, close, paged_from=None, sanctioned_feed=None, host=None):
    """B04-2 Keep full cadence within the allowance; else use a sanctioned feed or a slower disclosed tier."""
    plans = [(t, final_day_plan(close, t["normal"], t["final"], paged_from=paged_from, host=host)) for t in TIERS]
    full = plans[0][1]
    if full["total"] <= allowance:
        return {"mode": "full-cadence", "plan": full, "allowance": allowance, "disclosure": None}
    if sanctioned_feed:
        return {"mode": "sanctioned-feed", "feed": sanctioned_feed["id"], "requests": sanctioned_feed["requests"],
                "full_demand": full["total"], "allowance": allowance, "disclosure": None}
    for tier, plan in plans[1:]:
        if plan["total"] <= allowance:
            return {"mode": "slower-tier", "tier": tier["tier"], "plan": plan, "full_demand": full["total"],
                    "allowance": allowance, "disclosure": tier["disclosure"],
                    "exposure_minutes": {"before_final_two_hours": tier["normal"], "final_two_hours": tier["final"]}}
    return {"mode": "no-compliant-cadence", "full_demand": full["total"], "allowance": allowance,
            "disclosure": "host allowance too small for any disclosed tier"}
