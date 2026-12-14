"""R27.16-20 response handling: cache keys, ETags, budgets, log redaction and overload guidance."""
from .model import sha

LOG_FIELDS = ("route", "status", "code", "elapsed_ms")


def cache_key(version, query, snapshot):
    """R27.16 version, edition, normalized filters, sort, page size, cursor and the snapshot read."""
    parts = {k: query.get(k) for k in ("edition", "q", "department", "districts", "published_from",
                                       "published_to", "estimate_min", "estimate_max", "sort",
                                       "page_size", "cursor")}
    return "page-" + sha([version, snapshot, parts])[:32]


class PageCache:
    """R27.16 a private page cache; an entry is reused only under its exact key."""

    def __init__(self):
        self.entries, self.hits, self.misses = {}, 0, 0

    def get(self, key):
        if key in self.entries:
            self.hits += 1
            return self.entries[key]
        self.misses += 1
        return None

    def put(self, key, value):
        self.entries.setdefault(key, value)


def etag(body):
    """R27.17 strong validator over the exact page bytes."""
    return '"' + sha(body)[:40] + '"'


def matches_etag(header, tag):
    if not header:
        return False
    return any(t.strip() in (tag, "*") for t in header.split(","))


class RequestLog:
    """R27.19 retain route templates, status, code and timing only; no query text or exception text."""

    def __init__(self):
        self.requests, self.errors = [], []

    def record(self, route, status, code, elapsed_ms):
        entry = dict(route=route, status=status, code=code, elapsed_ms=elapsed_ms)
        if tuple(entry) != LOG_FIELDS or "?" in route:
            raise ValueError("Only route templates are retained")
        self.requests.append(entry)
        if status >= 400:
            self.errors.append({"route": route, "code": code})


class Limiter:
    """R27.20 a fixed request budget per service window; the next window gives Retry-After."""

    def __init__(self, capacity, window_s):
        self.capacity, self.window_s, self.used = capacity, window_s, {}

    def admit(self, now):
        window = now // self.window_s
        if self.used.get(window, 0) >= self.capacity:
            return False, (window + 1) * self.window_s - now
        self.used[window] = self.used.get(window, 0) + 1
        return True, 0
