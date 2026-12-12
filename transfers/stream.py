"""Reconstruct saved identity-encoded responses into private temporary files."""
from base64 import b64decode, b64encode
from dataclasses import dataclass
from datetime import timedelta
from hashlib import file_digest, sha256
import os
from pathlib import Path
import re
from threading import Lock

from budget.model import fields, number
from identity.model import key
from policy.model import require
from validators.metadata import headers, stamp

CHUNK = 65536
CAP = 4 * 1024 * 1024
ALLOWED = {"content-length", "content-range", "content-type", "etag",
           "accept-ranges", "content-encoding", "retry-after"}


def unpack(value, limit):
    require(isinstance(value, str) and 0 < len(value) <= 4 * ((limit + 2) // 3), "Invalid block")
    data = b64decode(value, validate=True)
    require(len(data) <= limit and b64encode(data).decode() == value, "Invalid base64")
    return data


def _blocks(chunks):
    for chunk in chunks:
        fields(chunk, "data_b64 ms", "repeat")
        data = unpack(chunk["data_b64"], CHUNK)
        repeat = number(chunk.get("repeat", 1), CHUNK // len(data))
        yield number(chunk["ms"], 3600000, minimum=0), data * repeat


def _integer(value):
    require(re.fullmatch(r"[0-9]{1,12}", value), "Invalid length")
    return int(value)


def _html(head, mime):
    sample = head.replace(b"\x00", b"").lstrip(b"\xef\xbb\xbf\xff\xfe \t\r\n")
    return mime.split(";", 1)[0].strip() in ("text/html", "application/xhtml+xml") or sample.startswith(b"<")


def _inspect(path, suffix, mime):
    """Check minimal local envelopes in addition to a reviewed whole-file hash."""
    with path.open("rb") as source:
        head = source.read(4096)
        if _html(head, mime):
            return "restricted"
        if suffix == "pdf" and mime == "application/pdf" and head.startswith(b"%PDF-"):
            source.seek(max(0, path.stat().st_size - 4096))
            if source.read().rstrip().endswith(b"%%EOF"):
                return "pdf"
        if head.startswith(b"PK\x03\x04"):
            if suffix == "zip" and mime == "application/zip":
                return "zip"
            if suffix == "xlsx" and mime == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
                return "zip"
        if suffix == "bin" and mime == "application/octet-stream":
            return "binary"
    return "invalid"


@dataclass(frozen=True)
class Partial:
    path: Path
    length: int
    digest: str
    etag: str
    total: int
    expected: str
    mime: str


def _rehash(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256")


def restore(partial, step, row):
    """Verify the actual staged bytes before even planning an If-Range request."""
    if "restored_b64" in step:
        require(partial is not None, "No checkpoint to restore")
        restored = unpack(step["restored_b64"], CAP)
        if len(restored) <= partial.length:
            partial.path.write_bytes(restored)
        else:
            partial.path.write_bytes(b"")
    if partial is None:
        return None
    if partial.path.stat().st_size != partial.length or _rehash(partial.path).hexdigest() != partial.digest:
        partial.path.unlink()
        row.update(invalid_partial_removed=True)
        row["events"].append("corrupt_partial_removed")
        return None
    row.update(request_offset=partial.length, if_range_sha256=sha256(partial.etag.encode()).hexdigest())
    row["events"].append("resume_eligible")
    return partial


class Archive:
    """One document scope per replay. One history entry per revision transition."""
    def __init__(self, directory, scope_id):
        self.directory = directory
        self.scope_id = scope_id
        self._lock = Lock()
        self.history = []
        self.objects = {}

    def promote(self, path, digest, mime, detected, captured_at):
        # Hard links provide create-if-absent. Compare existing content even on a race.
        target = self.directory / digest
        os.chmod(path, 0o400)
        try:
            os.link(path, target)
        except FileExistsError:
            require(_rehash(target).hexdigest() == digest, "Object collision")
        path.unlink()
        with self._lock:
            obj = self.objects.setdefault(digest, dict(sha256=digest, bytes=target.stat().st_size))
            if not self.history or self.history[-1]["sha256"] != digest:
                previous = self.history[-1]["reference"] if self.history else None
                ref = key("transfer", self.scope_id, digest, captured_at, previous)
                self.history.append(dict(**obj, reference=ref, predecessor=previous,
                                         captured_at=captured_at, mime=mime, detected=detected))
            return self.history[-1]["reference"]


def receive(saved, row, archive, partial, start, deadline, expiry, limits, suffix):
    """Consume one bounded observation. Discard a temporary file unless explicitly retained."""
    fields(saved, "status headers chunks end_ms eof", "expected_sha256")
    status = number(saved["status"], 599, minimum=100)
    chunks = saved["chunks"]
    require(type(saved["eof"]) is bool and isinstance(chunks, list) and len(chunks) <= 1024,
            "Invalid body events")
    end = number(saved["end_ms"], 3600000, minimum=0)
    h = headers(saved["headers"], ALLOWED)
    events = row["events"]
    row.update(status=status, end_ms=end, read_bytes=0, staged_bytes=0, resumable=False,
               concatenated=False, chunks=0, disposition="discarded")
    path = partial.path if partial else None

    def stop(reason):
        if path is not None:
            path.unlink(missing_ok=True)
        row.update(reason=reason, state="failed", plan="clean_fetch")
        events.append("discarded")
        if reason in ("grant_expired", "total_deadline"):
            row["plan"] = "stop"
        if reason == "restricted":
            row.update(access="restricted", plan="stop")
        return None

    def timing(ms, last):
        require(last <= ms <= end, "Inconsistent saved clocks")
        now = start + timedelta(milliseconds=ms)
        if now >= expiry:
            return "grant_expired"
        if now > deadline:
            return "total_deadline"
        if ms - last > limits["read_ms"]:
            return "read_deadline"
        return None

    if status not in (200, 206):
        require(not chunks and "expected_sha256" not in saved, "Unexpected error body")
        reason = timing(end, 0)
        if not reason and status in (429, 503) and "retry-after" in h:
            row["retry_after"] = number(_integer(h["retry-after"]), 31536000)
        return stop(reason or ("restricted" if status in (401, 403) else "http_error"))

    require("retry-after" not in h, "Conflicting status")
    expected = saved["expected_sha256"]
    require(re.fullmatch("[a-f0-9]{64}", expected), "Missing full representation checksum")
    tag = h.get("etag")
    if tag is not None:
        require(re.fullmatch(r'(?:W/)?"[!#-~]{1,256}"', tag), "Malformed ETag")
    strong = bool(tag and tag.startswith('"'))
    supports = h.get("accept-ranges", "none").lower()
    require(supports in ("bytes", "none"), "Unknown range unit")
    length = _integer(h["content-length"]) if "content-length" in h else None
    mime = h.get("content-type", "").lower()
    row.update(expected_bytes=length, expected_sha256=expected, strong_validator=strong,
               etag_sha256=sha256(tag.encode()).hexdigest() if tag else None,
               range_supported=supports == "bytes")
    if h.get("content-encoding", "identity").lower() != "identity":
        return stop("unsupported_encoding")
    if length is None:
        return stop("unknown_length")

    if status == 206:
        if not partial:
            return stop("unsolicited_range")
        if not strong or tag != partial.etag:
            return stop("validator_changed")
        if expected != partial.expected or mime != partial.mime:
            return stop("representation_changed")
        match = re.fullmatch(r"bytes ([0-9]{1,12})-([0-9]{1,12})/([0-9]{1,12})",
                             h.get("content-range", ""))
        if not match:
            return stop("invalid_range")
        first, last, total = map(int, match.groups())
        row.update(range_start=first, range_end=last, range_total=total)
        if first != partial.length:
            return stop("offset_mismatch")
        if total != partial.total or last != total - 1 or length != total - first:
            return stop("invalid_range")
        size, hasher = partial.length, _rehash(path)
        events.append("range_verified")
        row.update(staging_key=path.name)
    else:
        if "content-range" in h:
            return stop("unexpected_range")
        if partial:
            path.unlink()
            events.append("old_partial_discarded")
            row["restarted"] = True
        size, hasher, total = 0, sha256(), length
        path = archive.directory / ("stage-" + row["id"])
        path.touch(mode=0o600, exist_ok=False)
        row["staging_key"] = path.name
    events.append("staged")
    if total > limits["max_bytes"]:
        return stop("byte_limit")
    previous = 0
    failure = None
    with path.open("ab") as out:
        for ms, data in _blocks(chunks):
            failure = timing(ms, previous)
            if failure:
                break
            previous = ms
            if size + len(data) > limits["max_bytes"]:
                row["read_bytes"] += limits["max_bytes"] - size
                failure = "byte_limit"
                break
            row["read_bytes"] += len(data)
            if size + len(data) > total:
                failure = "length_exceeded"
                break
            out.write(data)
            if status == 206:
                row["concatenated"] = True
            hasher.update(data)
            size += len(data)
            row["chunks"] += 1
        out.flush()
        os.fsync(out.fileno())
    digest = hasher.hexdigest()
    row.update(staged_bytes=size, streaming_sha256=digest)
    events.append("stream_closed")
    failure = failure or timing(end, previous)
    if failure:
        return stop(failure)
    if not saved["eof"]:
        with path.open("rb") as source:
            if _html(source.read(4096), mime):
                return stop("restricted")
        if strong and supports == "bytes" and 0 < size < total and row["chunks"]:
            row.update(state="interrupted", reason="before_eof", resumable=True,
                       disposition="private_partial", plan="check_if_range")
            events.append("partial_hidden")
            return Partial(path, size, digest, tag, total, expected, mime)
        return stop("before_eof")
    if not size:
        return stop("empty")
    if size != total:
        return stop("incomplete")
    if digest != expected or _rehash(path).hexdigest() != digest:
        return stop("checksum_mismatch")
    events.append("checksum_verified")
    detected = _inspect(path, suffix, mime)
    if detected in ("invalid", "restricted"):
        return stop(detected)
    events.append("verified")
    captured_at = stamp(start + timedelta(milliseconds=end))
    ref = archive.promote(path, digest, mime, detected, captured_at)
    row.update(reference=ref, state="verified", reason=None, disposition="promoted", plan="complete")
    events.append("referenced")
    return None
