"""Small, in-memory comparisons on retained copies approved for extraction."""
from datetime import date
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import re
import struct
from stat import S_IFREG, S_IFMT
from zipfile import BadZipFile, ZipFile, ZIP_STORED, ZIP_DEFLATED
import zlib

from documents.classify import _pricing_sheet, _item_table
from documents.readers import read
from policy.model import require
from transfers.stream import unpack


def _check_zip(body):
    # Validate declared sizes against bounded decompression *before* calling
    # readers that consume complete members. Only conventional local headers.
    with ZipFile(BytesIO(body)) as archive:
        parts = archive.infolist()
        require(0 < len(parts) <= 32 and sum(p.file_size for p in parts) <= 1048576,
                "Oversized archive")
        for p in parts:
            require(0 <= p.header_offset <= len(body) - 30 and p.file_size <= 524288
                    and p.compress_type in (ZIP_STORED, ZIP_DEFLATED)
                    and not p.flag_bits & 9, "Unsupported archive encoding")
            head = struct.unpack_from("<4s5H3I2H", body, p.header_offset)
            require(head[0] == b"PK\x03\x04" and head[2:4] == (p.flag_bits, p.compress_type)
                    and head[6:9] == (p.CRC, p.compress_size, p.file_size), "Inconsistent archive header")
            start = p.header_offset + 30 + head[9] + head[10]
            data = body[start:start + p.compress_size]
            require(len(data) == p.compress_size, "Truncated member")
            if p.compress_type == ZIP_DEFLATED:
                decoder = zlib.decompressobj(-15)
                data = decoder.decompress(data, p.file_size + 1)
                require(decoder.eof and not decoder.unused_data, "Incomplete or excessive inflation")
            require(len(data) == p.file_size and zlib.crc32(data) == p.CRC, "Invalid member")
            # Also check names and overlaps through the standard ZIP reader.
            require(archive.read(p) == data, "Archive mismatch")


def _manifest(body):
    # Read flat archives only. No filesystem paths or recursive archive processing.
    with ZipFile(BytesIO(body)) as archive:
        members = archive.infolist()
        seen, entries = set(), {}
        for m in members:
            name = m.filename
            require(m.orig_filename == name and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", name)
                    and S_IFMT(m.external_attr >> 16) in (0, S_IFREG)
                    and m.compress_type in (ZIP_STORED, ZIP_DEFLATED) and not m.flag_bits & 1
                    and name.casefold() not in seen and m.file_size <= 524288, "Unsupported member")
            seen.add(name.casefold())
            data = archive.read(m)
            require(len(data) == m.file_size, "Incomplete member")
            entries[name] = sha256(data).hexdigest()
        return entries


def _prices(rows):
    if not _item_table(rows):
        return {}
    header = [" ".join(cell.lower().split()) for cell in rows[0]]
    if header != ["item", "quantity", "rate"]:
        return {}
    result = {}
    for i, (item, quantity, _) in enumerate(rows[1:], 2):
        if item in result:
            return {}
        result[item] = dict(cell=f"B{i}", value=quantity)
    return result


def inspect(source, role, authorized):
    if not authorized:
        return dict(format=None, reason="extraction_withheld")
    body = unpack(source["body_b64"], 524288)
    suffix = source["name"].rsplit(".", 1)[-1].lower()
    try:
        if body.startswith(b"PK\x03\x04"):
            _check_zip(body)
        if suffix == "zip":
            return dict(format="zip", members=_manifest(body))
        kind, content = read(body)
        if kind == "pdf" and suffix == "pdf":
            result = dict(format=kind, pages=len(content))
            dates = [(i, t[8:]) for i, t in enumerate(content[0], 1) if t.startswith("Issued: ")]
            if len(dates) == 1 and date.fromisoformat(dates[0][1]).isoformat() == dates[0][1]:
                result.update(issued_on=dates[0][1], page=1, line=dates[0][0])
            return result
        if kind == "xlsx" and suffix == "xlsx":
            prices = {k: _prices(v) for k, v in content.items() if role == "boq" and _pricing_sheet(k)}
            return dict(format=kind, sheets=list(content), quantities=prices)
    except (ValueError, EOFError, OverflowError, BadZipFile, struct.error, RuntimeError,
            NotImplementedError, OSError, zlib.error):
        pass
    return dict(format=None, reason="unsupported_layout")


def compare(before, after):
    """Bind both ends to actual transfers, including restorations of earlier bytes."""
    finding = dict(evidence=[dict(transfer_id=x["transfer_id"], digest=x["digest"],
                                  ref=x["ref"]) for x in (before, after)], material=None)
    a, b = before["inspection"], after["inspection"]
    if not a["format"] or a["format"] != b["format"]:
        return dict(finding, reason="incomparable")
    if a["format"] == "pdf":
        return dict(finding, page_delta=b["pages"] - a["pages"])
    if a["format"] == "zip":
        left, right = a["members"], b["members"]
        return dict(finding, repackaged=before["digest"] != after["digest"] and left == right,
                    added=sorted(right.keys() - left.keys()), removed=sorted(left.keys() - right.keys()),
                    changed=sorted(k for k in left.keys() & right.keys() if left[k] != right[k]))
    left, right = set(a["sheets"]), set(b["sheets"])
    changed = []
    for sheet in sorted(a["quantities"].keys() & b["quantities"].keys()):
        prior, current = a["quantities"][sheet], b["quantities"][sheet]
        for item in sorted(prior.keys() & current.keys()):
            if Decimal(prior[item]["value"]) != Decimal(current[item]["value"]):
                changed.append(dict(sheet=sheet, item=item, before=prior[item], after=current[item]))
    if changed:
        finding["material"] = True
    return dict(finding, sheets_added=sorted(right - left), sheets_removed=sorted(left - right),
                quantity_changes=changed)
