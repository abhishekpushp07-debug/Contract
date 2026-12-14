"""R31 group 4 controls: manual redirects, bounded reads, validator-bound resume, locator refresh, staged storage."""
from hashlib import sha256
import os
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from v3.r31.core import Rejected


class FakeClock:
    """R31 Injected monotonic clock for deterministic deadlines."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class Transport:
    """R31 Offline transport that never follows redirects and logs every contacted URL."""

    def __init__(self, routes):
        self.routes = routes
        self.contacts = []

    def open(self, url):
        self.contacts.append(url)
        return self.routes[url]


def approved(url, routes):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.username or parts.password or parts.port or parts.query or parts.fragment:
        return False
    return any(f"https://{parts.hostname}" == origin and parts.path.startswith(prefix) for origin, prefix in routes)


def follow(url, transport, routes, max_hops=4):
    """R31.16 Check each destination against the approved routes before contacting it."""
    current = url
    for hop in range(max_hops + 1):
        if not approved(current, routes):
            return {"state": "stopped", "reason": "destination_not_approved" if hop == 0 else "redirect_not_approved",
                    "stopped_before": current, "hops": hop}
        response = transport.open(current)
        if 300 <= response["status"] < 400:
            current = urljoin(current, response["headers"]["location"])
            continue
        return {"state": "response", "url": current, "status": response["status"], "hops": hop}
    raise Rejected("too_many_redirects")


class Stream:
    """R31 Offline body: (delay seconds, bytes) chunks; a read waits at most `timeout` on the injected clock."""

    def __init__(self, chunks, clock):
        self.chunks, self.clock, self.waited = list(chunks), clock, 0.0

    def read(self, timeout):
        if not self.chunks:
            return b""
        delay, data = self.chunks[0]
        remaining = delay - self.waited
        if remaining > timeout:
            self.clock.advance(timeout)
            self.waited += timeout
            raise TimeoutError
        self.clock.advance(remaining)
        self.chunks.pop(0)
        self.waited = 0.0
        return data


def bounded_read(stream, max_bytes, deadline_s, clock):
    """R31.17 Count streamed bytes and cancel a blocked read at a monotonic deadline; no length header needed."""
    start, total, parts = clock.monotonic(), 0, []
    while True:
        remaining = deadline_s - (clock.monotonic() - start)
        if remaining <= 0:
            return {"state": "stopped", "reason": "deadline_exceeded", "bytes": total,
                    "elapsed": clock.monotonic() - start}
        try:
            chunk = stream.read(timeout=remaining)
        except TimeoutError:
            return {"state": "stopped", "reason": "deadline_exceeded", "bytes": total,
                    "elapsed": clock.monotonic() - start}
        if not chunk:
            body = b"".join(parts)
            return {"state": "complete", "reason": None, "bytes": total, "elapsed": clock.monotonic() - start,
                    "sha256": sha256(body).hexdigest(), "body": body}
        total += len(chunk)
        if total > max_bytes:
            return {"state": "stopped", "reason": "size_exceeded", "bytes": total,
                    "elapsed": clock.monotonic() - start}
        parts.append(chunk)


class RangeServer:
    """R31 Offline server holding one current (ETag, bytes) per URL; it may ignore If-Range like a faulty host."""

    def __init__(self, versions, honour_if_range=False):
        self.versions, self.honour, self.requests = dict(versions), honour_if_range, []

    def get(self, url, start=None, if_range=None):
        self.requests.append((url, start, if_range))
        tag, body = self.versions[url]
        if start is None or (self.honour and if_range != tag):
            return {"status": 200, "headers": {"etag": tag, "content-length": str(len(body))}, "body": body}
        return {"status": 206, "headers": {"etag": tag, "content-range": f"bytes {start}-{len(body)-1}/{len(body)}"},
                "body": body[start:]}


def resume(partial, server):
    """R31.18 Resume only when the strong validator and byte offset both match; otherwise discard and restart."""
    if partial["etag"].startswith("W/"):
        raise Rejected("weak_validator")
    response = server.get(partial["url"], start=partial["offset"], if_range=partial["etag"])
    tag = response["headers"]["etag"]
    reason = None
    if response["status"] == 206:
        first = int(response["headers"]["content-range"].split()[1].split("-")[0])
        if tag != partial["etag"]:
            reason = "validator_changed"
        elif first != partial["offset"]:
            reason = "range_mismatch"
        else:
            return {"state": "resumed", "reason": None, "restarted": False, "etag": tag,
                    "body": partial["bytes"] + response["body"]}
    else:
        reason = "validator_changed" if tag != partial["etag"] else "full_response"
    partial["bytes"], partial["offset"] = b"", 0  # partial bytes are invalid before anything is appended
    if response["status"] != 200:
        response = server.get(partial["url"])
    return {"state": "restarted", "reason": reason, "restarted": True, "etag": response["headers"]["etag"],
            "body": response["body"]}


def refresh_locator(expired, listing):
    """R31.19 Replace an expired URL only from a current-listing row with the same notice, lot and file reference."""
    matches = [i for i in listing["items"] if (i["notice"], i["lot"], i["ref"]) ==
               (expired["notice"], expired["lot"], expired["ref"])]
    if len(matches) != 1:
        raise Rejected("no_matching_reference" if not matches else "ambiguous_reference", ref=expired["ref"])
    if not matches[0]["url"]:
        raise Rejected("listed_without_link", ref=expired["ref"])
    return dict(expired, url=matches[0]["url"], refreshed_from=matches[0]["locator"])


def stage_and_store(fid, response, staging_dir, store_dir):
    """R31.20 Stage the body; promote it only when the counted length equals the declared length on a clean close."""
    staging = Path(staging_dir) / f"{fid}.part"
    h, count = sha256(), 0
    try:
        with staging.open("xb") as out:
            for chunk in response["chunks"]:
                out.write(chunk)
                h.update(chunk)
                count += len(chunk)
    except BaseException:
        staging.unlink(missing_ok=True)
        raise
    declared = response["headers"].get("content-length")
    reason = None
    if response["status"] != 200:
        reason = "http_status"
    elif response.get("closed") != "clean":
        reason = "stream_interrupted"
    elif declared is None:
        reason = "no_declared_length"
    elif count != int(declared):
        reason = "length_mismatch"
    if reason:
        staging.unlink()
        return {"file": fid, "state": "rejected", "reason": reason, "counted": count,
                "declared": None if declared is None else int(declared)}
    final = Path(store_dir) / h.hexdigest()
    if final.exists():
        staging.unlink()
        return {"file": fid, "state": "stored", "reason": None, "sha256": h.hexdigest(), "written": False}
    os.replace(staging, final)
    return {"file": fid, "state": "stored", "reason": None, "sha256": h.hexdigest(), "written": True}
