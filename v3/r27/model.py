"""R27 shared read model: frozen edition snapshots, feed history and canonical bytes."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import re

from indexing.model import digest
from policy.model import require

ID = re.compile(r"[A-Za-z0-9._-]{1,128}")
EDITIONS = ("current", "archive")


def canonical(value):
    """R27 byte-stable JSON used for bodies, ETags, cache keys and digests."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode()


def sha(data):
    return sha256(data if isinstance(data, bytes) else canonical(data)).hexdigest()


def epoch(stamp):
    """R27 seconds since 1970 for a UTC stamp such as 2026-12-14T09:00:00Z."""
    require(isinstance(stamp, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", stamp), "UTC stamp")
    return int(datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp())


def utc(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace("+00:00", "Z")


class Clock:
    """R27 injected server clock; tests move it explicitly, never wall time."""

    def __init__(self, start):
        self.t = start

    def now(self):
        return int(self.t)

    def monotonic(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


class Store:
    """R27 per-edition snapshots that never change once published."""

    def __init__(self, keep=4):
        self.snapshots, self.latest, self.feeds, self.keep = {}, {}, {}, keep

    def publish(self, edition, records, as_of):
        require(edition in EDITIONS, "Unknown edition")
        rows = deepcopy(list(records))
        ids = [r.get("id") for r in rows]
        require(all(isinstance(i, str) and ID.fullmatch(i) for i in ids) and len(set(ids)) == len(ids),
                "Invalid or duplicate notice ID")
        sid = "snap-" + digest([edition, as_of, rows])[:20]
        if sid not in self.snapshots:
            self.snapshots[sid] = dict(edition=edition, as_of=as_of, records=tuple(rows))
            mine = [s for s, snap in self.snapshots.items() if snap["edition"] == edition]
            for old in mine[:max(0, len(mine) - self.keep)]:
                del self.snapshots[old]
        self.latest[edition] = sid
        return sid

    def observe(self, edition, last_success, max_age_s):
        """R27.24 record the last successful feed observation (None when there never was one)."""
        require(edition in EDITIONS and type(max_age_s) is int and max_age_s > 0, "Feed policy")
        if last_success is not None:
            epoch(last_success)
        self.feeds[edition] = dict(last_success=last_success, max_age_s=max_age_s)

    def feed(self, edition, now):
        """R27.24 state of the requested edition's feed: fresh, stale, unavailable or untracked."""
        policy = self.feeds.get(edition)
        if policy is None:
            return "untracked", None
        last = policy["last_success"]
        if last is None:
            return "unavailable", None
        return ("stale" if now - epoch(last) > policy["max_age_s"] else "fresh"), last
