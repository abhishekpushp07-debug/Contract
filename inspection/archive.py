"""Inspect a bounded subset of classic ZIP. Member names never become paths."""
from dataclasses import dataclass
from hashlib import sha256
import stat
import struct
from unicodedata import normalize
import zlib

from .limits import CEILINGS, Hold, check

_END = struct.Struct("<4s4H2IH")
_CENTRAL = struct.Struct("<4s6H3I5H2I")
_LOCAL = struct.Struct("<4s5H3I2H")


def _safe(name):
    if not name or not name.isprintable() or any(c in name for c in "\\:"):
        return False
    for part in name.removesuffix("/").split("/"):
        if not part or part.endswith((" ", ".")) or part.strip() in ("", ".", ".."):
            return False
    return True


@dataclass(frozen=True)
class Entry:
    ordinal: int
    path: str
    flags: int
    method: int
    mode: int
    offset: int
    start: int
    stop: int
    size: int
    crc: int


def directory(data, report, budget):
    # Check the directory count before constructing even one member object.
    end = len(data) - _END.size
    check(end >= 0, "short_zip")
    sig, disk, first, entries, count, size, start, comment = _END.unpack_from(data, end)
    check(sig == b"PK\x05\x06" and not (disk or first or comment) and entries == count
          and start + size == end, "invalid_directory")
    report["member_count"] = count
    budget.charge("members", count)
    cursor = start
    names, items = {}, []
    for ordinal in range(1, count + 1):
        check(cursor + _CENTRAL.size <= end, "short_directory")
        (sig, made, version, flags, method, time, date, crc, packed, raw, n, extra, note,
         disk, internal, attr, offset) = _CENTRAL.unpack_from(data, cursor)
        cursor += _CENTRAL.size
        check(sig == b"PK\x01\x02" and n and cursor + n + extra + note <= end and disk == 0,
              "invalid_entry")
        check(n <= 512 and version < 45 and flags & ~0x80F == 0, "unsupported_zip", "unsupported")
        name = data[cursor:cursor+n]
        cursor += n + extra + note
        check(offset + _LOCAL.size <= start, "invalid_offset")
        header = _LOCAL.unpack_from(data, offset)
        check(header[:6] == (b"PK\x03\x04", version, flags, method, time, date)
              and header[-2] == n, "conflicting_headers")
        sizes = (crc, packed, raw)
        check(header[6:9] == sizes or flags & 8 and header[6:9] == (0, 0, 0),
              "conflicting_sizes")
        pos = offset + _LOCAL.size
        check(data[pos:pos+n] == name, "conflicting_names")
        pos += n + header[-1]
        check(pos + packed <= start, "invalid_offset")
        if flags & 8:
            descriptor = struct.pack("<4sIII", b"PK\x07\x08", *sizes)
            check(data[pos+packed:pos+packed+16] == descriptor, "invalid_descriptor")
        try:
            path = name.decode("utf-8" if flags & 0x800 else "cp437")
        except UnicodeDecodeError:
            raise Hold("invalid_name") from None
        mode = stat.S_IFMT(attr >> 16) if made >> 8 == 3 else 0
        normalized = normalize("NFKC", path).casefold().rstrip("/")
        names.setdefault(normalized, []).append(ordinal)
        items.append(Entry(ordinal, path, flags, method, mode, offset, pos, pos+packed, raw, crc))
    check(cursor == end, "invalid_directory_size")
    # Every byte before the directory belongs to exactly one listed record.
    boundary = 0
    for item in sorted(items, key=lambda e: e.offset):
        check(item.offset == boundary, "invalid_offset")
        boundary = item.stop + (16 if item.flags & 8 else 0)
    check(boundary == start, "unlisted_content")
    report["collisions"] = [group for group in names.values() if len(group) > 1]
    return items


def _expand(data, item, budget, row):
    check(_safe(item.path) and _safe(normalize("NFKC", item.path)), "unsafe_path", "rejected")
    check(item.mode in (0, stat.S_IFREG, stat.S_IFDIR) and
          (not item.mode or (item.mode == stat.S_IFDIR) == item.path.endswith("/")),
          "special_entry", "rejected")
    check(not item.flags & 1, "password_protected", "encrypted")
    check(item.method in (0, 8), "compression", "unsupported")
    if not item.size and item.method == 8:
        check(item.stop - item.start == 2 and data[item.start:item.stop] == b"\x03\x00",
              "empty_deflate", "unsupported")
    budget.charge("expanded_bytes", item.size)
    row["decision"] = "allow"
    row["events"].append("eligible")
    return dispatch(data, item, row)


def dispatch(data, item, row):
    """Run an in-memory read only after the eligibility and reservation checks."""
    check(row.get("decision") == "allow" and row.get("events") == ["check", "eligible"],
          "dispatch_before_eligibility", "rejected")
    check(0 <= item.size <= CEILINGS["expanded_bytes"], "expanded_bytes_limit", "oversized")
    row["events"].append("dispatch")
    chunk = memoryview(data)[item.start:item.stop]
    if item.method == 8 and not item.size:
        check(chunk == b"\x03\x00", "invalid_deflate")
        payload = b""
    elif item.method == 0:
        check(len(chunk) == item.size, "invalid_size")
        payload = bytes(chunk)
    else:
        # Never let the inflater produce more than the already reserved bytes,
        # even when both headers understate the actual expanded size.
        inflater = zlib.decompressobj(-15)
        try:
            payload = inflater.decompress(chunk, item.size)
        except zlib.error:
            raise Hold("invalid_deflate") from None
        check(inflater.eof and not inflater.unused_data and len(payload) == item.size,
              "invalid_deflate_size")
    check(zlib.crc32(payload) == item.crc, "invalid_crc")
    check(not item.path.endswith("/") or not payload, "directory_payload")
    row["events"].append("verified")
    row.update(sha256=sha256(payload).hexdigest(), bytes=len(payload))
    return payload


def unpack(data, report, budget):
    entries = directory(data, report, budget)
    report["archive_opened"] = True
    payloads = []
    for item in entries:
        row = dict(decision="reject", ordinal=item.ordinal, path=item.path, offset=item.offset, size=item.size,
                   events=["check"], kind="directory" if item.path.endswith("/") else "member",
                   state="inspected", preview="held", warnings=[])
        report["members"].append(row)
        try:
            payload = _expand(data, item, budget, row)
        except Hold as exc:
            row.update(state=exc.state, warnings=[exc.reason])
            row["events"].append("held")
            continue
        if row["kind"] != "directory":
            payloads.append((row, payload))
    return payloads
