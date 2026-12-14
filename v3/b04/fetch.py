"""B04 group 3 (efficient fetch): validators, 304 binding, attachment cursors, extraction keys and byte savings."""
from v3.b04.common import canon, connect, iso, sha, tx

SUPPORTED = {"etag": "If-None-Match", "last_modified": "If-Modified-Since"}


# B04.11 ---------------------------------------------------------------------------------------------------------
def conditional_headers(stored, supported):
    """B04.11 Send a conditional header only for a validator the route supports and we actually hold."""
    headers, omitted = {}, []
    for name, header in sorted(SUPPORTED.items()):
        if not stored.get(name):
            continue
        if name in supported:
            headers[header] = stored[name]
        else:
            omitted.append(name)
    return headers, omitted


def completeness(response):
    rows, declared = len(response["rows"]), response["declared_rows"]
    pages = sorted(response.get("pages", [1]))
    gaps = [p for p in range(1, response.get("page_count", 1) + 1) if p not in pages]
    return {"complete": rows == declared and not gaps, "rows": rows, "declared": declared, "missing_pages": gaps}


def check_route(store, key, supported, response):
    """B04.11 Build the conditional request, then run completeness on any full response before saving validators."""
    stored = store.get(key, {})
    headers, omitted = conditional_headers(stored, supported)
    out = {"route": key, "sent": headers, "omitted": omitted, "status": response["status"]}
    if response["status"] == 304:
        out["result"] = "not-modified"
        return out, store
    check = completeness(response)
    out.update(result="complete" if check["complete"] else "incomplete", completeness=check)
    if check["complete"]:
        store = dict(store)
        store[key] = {name: response["headers"][name] for name in sorted(supported) if name in response["headers"]}
    return out, store


# B04.12 ---------------------------------------------------------------------------------------------------------
def bind_304(copies, request, response, now, freshness):
    """B04.12 A 304 counts only when URL, variant and validator match a complete prior copy."""
    key = f"{request['url']}|{request['variant']}"
    copy = copies.get(key)
    etag = response["headers"].get("etag")
    if copy and copy["complete"] and etag is not None and copy["etag"] == etag:
        fresh = dict(freshness, **{key: iso(now)})
        return {"key": key, "result": "reused", "digest": copy["digest"]}, fresh
    reason = "no-prior-copy" if not copy else ("prior-incomplete" if not copy["complete"] else "validator-mismatch")
    return {"key": key, "result": "inconclusive", "reason": reason}, dict(freshness)


# B04.13 ---------------------------------------------------------------------------------------------------------
def scan_listing(state, listing, attachments):
    """B04.13 Compare the listing digest and each attachment's metadata version separately."""
    digest = sha(listing)
    cursor, queue = dict(state.get("files", {})), []
    for item in sorted(attachments, key=lambda a: a["url"]):
        version = sha(canon({k: item.get(k) for k in ("etag", "length", "last_modified")}))[:16]
        if cursor.get(item["url"]) != version:
            queue.append({"url": item["url"], "version": version})
            cursor[item["url"]] = version
    return {"listing_changed": digest != state.get("listing"), "queue": queue,
            "state": {"listing": digest, "files": cursor}}


# B04.14 ---------------------------------------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS extraction(job_key TEXT PRIMARY KEY, doc_digest TEXT NOT NULL, schema_v TEXT NOT NULL,
  parser TEXT NOT NULL, queued_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS charges(seq INTEGER PRIMARY KEY AUTOINCREMENT, job_key TEXT NOT NULL, units INTEGER NOT NULL);
"""


def open_jobs(path):
    return connect(path, SCHEMA)


def job_key(doc_digest, schema, parser):
    return "X-" + sha(f"{doc_digest}|{schema}|{parser}")[:20]


def peek(conn, doc_digest, schema, parser):
    return conn.execute("SELECT queued_by FROM extraction WHERE job_key=?",
                        (job_key(doc_digest, schema, parser),)).fetchone() is not None


def request_extraction(conn, doc_digest, schema, parser, worker, units=1):
    """B04.14 Insert the version key before any paid work; only the inserting caller is charged."""
    key = job_key(doc_digest, schema, parser)
    with tx(conn):
        cur = conn.execute("INSERT OR IGNORE INTO extraction VALUES (?, ?, ?, ?, ?)",
                           (key, doc_digest, schema, parser, worker))
        if cur.rowcount == 1:
            conn.execute("INSERT INTO charges(job_key, units) VALUES (?, ?)", (key, units))
            return {"job": key, "state": "queued", "charged": units, "by": worker}
    return {"job": key, "state": "exists", "charged": 0, "by": worker}


def ledger(conn):
    jobs = [dict(r) for r in conn.execute("SELECT * FROM extraction ORDER BY job_key")]
    charges = [dict(r) for r in conn.execute("SELECT job_key, units FROM charges ORDER BY seq")]
    return {"jobs": jobs, "charges": charges, "units": sum(c["units"] for c in charges)}


# B04.15 ---------------------------------------------------------------------------------------------------------
def byte_savings(checks, baselines):
    """B04.15 Savings are comparable full-response bytes minus every byte moved, failed attempts included."""
    rows, excluded = [], []
    for check in checks:
        base = baselines.get(check["representation"])
        if base is None:
            excluded.append(check["id"])
            continue
        rows.append({"id": check["id"], "full": base, "actual": sum(a["bytes"] for a in check["attempts"]),
                     "attempts": len(check["attempts"])})
    full, actual = sum(r["full"] for r in rows), sum(r["actual"] for r in rows)
    return {"rows": rows, "excluded": excluded, "full_equivalent": full, "transferred": actual, "saved": full - actual}


# B04-3 ----------------------------------------------------------------------------------------------------------
def process(state, conn, page, now, schema="notice-v3", parser="listing-1.2"):
    """B04-3 Parse and queue AI work only for a new body digest; a valid 304 or identical body does neither."""
    key = f"{page['request']['url']}|{page['request']['variant']}"
    if page["status"] == 304:
        bound, state["freshness"] = bind_304(state["copies"], page["request"], page, now, state["freshness"])
        return {"page": page["id"], "result": bound["result"], "parsed": False, "job": None}
    body = sha(page["body"])
    if state["copies"].get(key, {}).get("digest") == body:
        state["freshness"] = dict(state["freshness"], **{key: iso(now)})
        state["copies"] = dict(state["copies"], **{key: dict(state["copies"][key], etag=page["headers"].get("etag"))})
        return {"page": page["id"], "result": "unchanged-body", "parsed": False, "job": None}
    state["parses"] += 1
    state["copies"] = dict(state["copies"], **{key: {"etag": page["headers"].get("etag"), "complete": True,
                                                     "digest": body}})
    job = request_extraction(conn, body, schema, parser, "worker-1")
    return {"page": page["id"], "result": "parsed", "parsed": True, "job": job["state"]}
