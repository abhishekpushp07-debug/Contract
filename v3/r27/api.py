"""R27 offline API: one handler for list and detail routes built from the R27 controls."""
from decimal import Decimal
import json
from urllib.parse import parse_qsl, unquote, urlsplit

from . import contract, handling, paging, parsing
from .model import EDITIONS, canonical


class Response:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, headers, body

    def json(self):
        return json.loads(self.body) if self.body else None


def matches(record, query):
    """R27 one predicate for rows and totals: text, department, districts, dates and rupees."""
    if "q" in query:
        words = set(parsing.tokens(" ".join([record["title"], record.get("buyer", ""), record["district"],
                                              *record.get("aliases", [])])))
        if not all(t in words for t in parsing.tokens(query["q"])):
            return False
    if "department" in query and record["department_id"] != query["department"]:
        return False
    if "districts" in query and record["district"] not in query["districts"]:
        return False
    published = record.get("published")
    for field, test in (("published_from", lambda v, b: v >= b), ("published_to", lambda v, b: v <= b)):
        if field in query and not (published and test(published, query[field])):
            return False
    value = contract.amount(record.get("estimate"))
    for field, test in (("estimate_min", lambda v, b: v >= b), ("estimate_max", lambda v, b: v <= b)):
        if field in query and not (value is not None and test(Decimal(value), Decimal(query[field]))):
            return False
    return True


class Api:
    """R27 GET handler for /api/<version>/tenders and /api/<version>/tenders/<id>."""

    def __init__(self, store, clock, key, directory, approved, *, cache=None, log=None, limiter=None,
                 max_bytes=65536, time_budget_s=2.0, slow=None, counts=None, lookup=contract.by_id):
        self.store, self.clock, self.key, self.directory, self.approved = store, clock, key, directory, approved
        self.cache, self.log, self.limiter, self.slow, self.lookup = cache, log, limiter, slow, lookup
        self.max_bytes, self.time_budget_s, self.counts = max_bytes, time_budget_s, counts

    def get(self, url, headers=None):
        started = self.clock.monotonic()
        route, status, code, response = "/api/{version}/unknown", 500, "unavailable", None
        try:
            path = urlsplit(url)
            parts = path.path.strip("/").split("/")
            if len(parts) in (3, 4) and parts[0] == "api" and parts[2] == "tenders":
                route = "/api/{version}/tenders" + ("/{id}" if len(parts) == 4 else "")
            response = self._handle(parts, path.query, headers or {}, route)
        except Exception:
            response = self._error("unavailable")
        status = response.status
        code = response.json()["error"]["code"] if status >= 400 else None
        if self.log is not None:
            self.log.record(route, status, code, int((self.clock.monotonic() - started) * 1000))
        return response

    def _error(self, code, headers=None, **extra):
        status, body = contract.error(code, **extra)
        return Response(status, {"Content-Type": "application/json", "Cache-Control": "no-store",
                                 **(headers or {})}, canonical(body))

    def _handle(self, parts, raw_query, headers, route):
        if self.limiter is not None:
            ok, wait = self.limiter.admit(self.clock.now())
            if not ok:
                return self._error("overloaded", {"Retry-After": str(wait)}, retry_after=wait)
        if route.endswith("unknown"):
            return self._error("not_found")
        # R27.01: the version allowlist runs before any query parsing.
        if parts[1] not in contract.VERSIONS:
            return self._error("unsupported_version", supported=list(contract.VERSIONS))
        pairs = parse_qsl(raw_query, keep_blank_values=True)
        if len(parts) == 4:
            return self._detail(parts[1], unquote(parts[3]), pairs)
        query, problems = parsing.parse(pairs, self.directory)
        if problems:
            return self._error("invalid_query", fields=problems)
        return self._search(parts[1], query, headers)

    def _edition(self, edition, sid):
        snap = self.store.snapshots.get(sid) if sid else None
        return {"name": edition, "snapshot": sid, "as_of": snap["as_of"] if snap else None}

    def _detail(self, version, notice_id, pairs):
        editions = [v for k, v in pairs if k == "edition"]
        if [k for k, _ in pairs if k != "edition"] or len(editions) > 1 or (editions and editions[0] not in EDITIONS):
            return self._error("invalid_query", fields=[{"field": "edition", "code": "invalid_choice",
                                                        "message": "edition must be current or archive."}])
        edition = editions[0] if editions else "current"
        state, _ = self.store.feed(edition, self.clock.now())
        sid = None if state == "unavailable" else self.store.latest.get(edition)
        records = self.store.snapshots[sid]["records"] if sid else ()
        status, body = contract.detail(records, notice_id, self.approved, self.lookup)
        if status != 200:
            return Response(status, {"Content-Type": "application/json", "Cache-Control": "no-store"},
                            canonical(body))
        return self._send({"api_version": version, "edition": self._edition(edition, sid), "notice": body}, {})

    def _search(self, version, query, headers):
        edition, now = query["edition"], self.clock.now()
        state, last = self.store.feed(edition, now)
        # R27.22/24: identity and feed warnings come from the selected edition before any row is read.
        sid = None if state == "unavailable" else self.store.latest.get(edition)
        warnings = [] if state in ("fresh", "untracked") else [
            {"code": "feed_" + state, "edition": edition, "last_success": last}]
        boundary = None
        if "cursor" in query:
            try:
                sid, boundary = paging.resume(query["cursor"], query, self.store.snapshots, now, self.key)
            except paging.CursorError as exc:
                extra = {} if exc.code == "invalid_cursor" else {
                    "restart": "/api/" + version + "/tenders?" + parsing.query_string(query)}
                return self._error(exc.code, **extra)
        key = handling.cache_key(version, query, sid)
        cached = self.cache.get(key) if self.cache is not None else None
        if cached is not None:
            return self._send(None, headers, body=cached, private="q" in query)
        started = self.clock.monotonic()
        records = self.store.snapshots[sid]["records"] if sid else ()
        rows = paging.ordered(r for r in records if matches(r, query))
        total = self._total(edition, sid, query, rows)
        if self.slow is not None:
            self.slow(query)
        if self.clock.monotonic() - started > self.time_budget_s:
            return self._error("query_timeout")
        if boundary is not None:
            rows = paging.after(rows, boundary)
        items = rows[:query["page_size"]]
        nxt = paging.issue(query, sid, items[-1], now, self.key) if len(rows) > len(items) else None
        page = {"api_version": version, "edition": self._edition(edition, sid),
                "query": {k: v for k, v in query.items() if k != "cursor"},
                "items": [contract.serialize(r, self.approved) for r in items],
                "total": total, "next": nxt, "warnings": warnings}
        if state == "unavailable":
            # R27.24: the archive stays a separate, explicit choice; nothing is substituted.
            page["alternatives"] = {"archive": "/api/" + version + "/tenders?" +
                                    parsing.query_string(dict(query, edition="archive"))}
        response = self._send(page, headers, private="q" in query)
        if self.cache is not None and response.status == 200:
            self.cache.put(key, response.body)
        return response

    def _total(self, edition, sid, query, rows):
        """R27.23 totals use the paged rows' own edition predicate, also when served from a count cache."""
        if self.counts is None:
            return len(rows)
        key = (edition, sid, paging.filters_hash(query))
        return self.counts.setdefault(key, len(rows))

    def _send(self, page, headers, body=None, private=False):
        if body is None:
            body = canonical(page)
        # R27.18: measure the encoded page before any header is chosen; never trim records to fit.
        if len(body) > self.max_bytes:
            return self._error("response_too_large")
        tag = handling.etag(body)
        # Text searches stay out of shared caches but can still revalidate in the visitor's own cache.
        scope = "private" if private else "public"
        common = {"Content-Type": "application/json", "Cache-Control": scope + ", max-age=0, must-revalidate",
                  "ETag": tag}
        if handling.matches_etag(headers.get("If-None-Match"), tag):
            return Response(304, common, b"")
        return Response(200, dict(common, **{"Content-Length": str(len(body))}), body)
