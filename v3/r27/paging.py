"""R27.11-15 consistent pagination: a stable order and signed cursors bound to query and snapshot."""
import base64
from collections import Counter
import hashlib
import hmac
import json

from .model import canonical, sha

CURSOR_TTL = 900


class CursorError(ValueError):
    """R27.12-14 carries only a documented error code, never record data."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def order_key(record):
    """R27.11 closing instant then stable notice ID; date-only sorts after timed deadlines that day."""
    closing = record.get("closing")
    if not closing:
        return (1, "", "", record["id"])
    day, _, minute = closing.partition("T")
    return (0, day, minute or "24:00", record["id"])


def ordered(records):
    return sorted(records, key=order_key)


def after(rows, boundary):
    """R27.11 the next page starts strictly after the full (closing, ID) pair of the last row."""
    edge = tuple(boundary)
    return [r for r in rows if order_key(r) > edge]


def filters_hash(query):
    """R27.12 hash of the canonical filters (sort and edition included, cursor and page size excluded)."""
    return sha({k: v for k, v in query.items() if k not in ("cursor", "page_size")})[:32]


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mac(key, body):
    return _b64(hmac.new(key, body.encode(), hashlib.sha256).digest())


def seal(payload, key):
    body = _b64(canonical(payload))
    return body + "." + _mac(key, body)


def unseal(token, key):
    """R27.13 verify the signature over the complete payload text before reading any of it."""
    body, dot, mac = token.partition(".")
    if not dot or not hmac.compare_digest(mac.encode(), _mac(key, body).encode()):
        raise CursorError("invalid_cursor")
    try:
        payload = json.loads(_unb64(body))
    except ValueError:
        raise CursorError("invalid_cursor") from None
    if type(payload) is not dict or set(payload) != {"q", "s", "k", "x"}:
        raise CursorError("invalid_cursor")
    return payload


def expiry(now, ttl=CURSOR_TTL):
    """R27.14 grid-aligned expiry, at least ttl away, so an unchanged page keeps its bytes and ETag."""
    return (now // ttl + 2) * ttl


def issue(query, snapshot, last, now, key, ttl=CURSOR_TTL):
    return seal({"q": filters_hash(query), "s": snapshot, "k": list(order_key(last)), "x": expiry(now, ttl)}, key)


def resume(token, query, snapshots, now, key):
    """R27.12-14 signature, then filters, then expiry, then snapshot; returns (snapshot ID, boundary)."""
    payload = unseal(token, key)
    if payload["q"] != filters_hash(query):
        raise CursorError("cursor_mismatch")
    if now > payload["x"] or payload["s"] not in snapshots:
        raise CursorError("cursor_expired")
    return payload["s"], payload["k"]


def compare_walk(expected, pages):
    """R27.15 concatenated page IDs against the frozen snapshot list, with multiplicity and order."""
    seen = [i for page in pages for i in page]
    want, got = Counter(expected), Counter(seen)
    return {"ok": seen == list(expected),
            "duplicates": sorted(i for i, n in got.items() if n > 1),
            "missing": sorted((want - got).elements()),
            "unexpected": sorted((got - want).elements()),
            "pages": len(pages), "count": len(seen)}
