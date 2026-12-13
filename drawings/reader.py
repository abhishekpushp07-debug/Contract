"""Private archive inventory, selective verification and resumable offline replay."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from unicodedata import normalize
import zlib

from budget.model import fields, number
from identity.cli import _write
from identity.model import MAX_INPUT, encode, key
from inspection.archive import _expand, _safe, directory
from inspection.limits import CEILINGS, Hold, check
from inspection.pdf import read_pdf
from inspection.report import _kind
from inspection.workbook import _parse, read_workbook
from policy.model import require
from transfers import verify
from transfers.stream import CAP, _blocks, unpack
from .formats import DXF, PNG, link, raster, read_dxf, read_index

MAXIMA = dict(members=100, depth=2, ratio=100, expanded_bytes=20_000_000,
              pixels=4_000_000, pages=256, canvas=16_000_000)
RAR = (b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")


def _source(archive):
    """Replay the same transfer contract as C046 without eagerly opening members."""
    transfer = archive["transfer"]
    receipt = verify(transfer)
    require(receipt["state"] == "verified" and receipt["manifest"], "Unavailable transfer")
    latest, attempt = receipt["manifest"][-1], receipt["attempts"][-1]
    require(attempt["reference"] == latest["reference"] and attempt["access"] == "private"
            and attempt["streaming_sha256"] == latest["sha256"], "Unbound transfer")
    if "body_b64" in archive:
        body = unpack(archive["body_b64"], CAP)
    else:
        require(attempt["status"] == 200, "Whole object required")
        chunks = transfer["steps"][-1]["response"]["chunks"]
        body = b"".join(chunk for _, chunk in _blocks(chunks))
    require(len(body) == latest["bytes"] and sha256(body).hexdigest() == latest["sha256"],
            "Wrong archive")
    source = {k: receipt[k] for k in ("route", "binding", "grant_id")}
    source.update(transfer_reference=latest["reference"], captured_at=latest["captured_at"],
                  transfer_mime=latest["mime"])
    return body, source


def _large_digest(data, entry):
    """Hash large deflated objects in bounded chunks. Never hand them to a parser."""
    check(entry.method == 8, "invalid_size")
    decoder = zlib.decompressobj(-15)
    data_in = memoryview(data)[entry.start:entry.stop]
    digest, crc, remaining = sha256(), 0, entry.size
    try:
        while remaining:
            output = decoder.decompress(data_in, min(65536, remaining))
            check(output, "invalid_deflate_size")
            remaining -= len(output)
            data_in = decoder.unconsumed_tail
            digest.update(output)
            crc = zlib.crc32(output, crc)
    except zlib.error:
        raise Hold("invalid_deflate") from None
    check(decoder.eof and not decoder.unused_data and not data_in, "invalid_deflate_size")
    check(crc == entry.crc, "invalid_crc")
    return digest.hexdigest()


def _eligible(entry, ratio):
    check(_safe(entry.path) and _safe(normalize("NFKC", entry.path)), "unsafe_path", "rejected")
    check(entry.mode in (0, stat.S_IFREG, stat.S_IFDIR) and
          (not entry.mode or (entry.mode == stat.S_IFDIR) == entry.path.endswith("/")),
          "special_entry", "skipped")
    check(not entry.flags & 1, "password_protected", "gated")
    check(entry.method in (0, 8), "compression", "unsupported")
    check(not entry.path.endswith("/") or not entry.size, "directory_payload", "rejected")
    check(entry.size <= ratio * (entry.stop-entry.start), "ratio_limit", "limited")


def _check_sheets(parts):
    # Narrow OOXML subset. The workbook names alone cannot establish that
    # even one worksheet is present in this member.
    files = {row["path"]: data for row, data in parts}
    required = {"[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
                "xl/_rels/workbook.xml.rels"}
    check(required <= files.keys(), "missing_workbook_parts")
    ns = "http://schemas.openxmlformats.org/"
    rel = ns + "officeDocument/2006/relationships"
    main = "{" + ns + "spreadsheetml/2006/main}"
    package = "{" + ns + "package/2006/relationships}"
    types = _parse(files["[Content_Types].xml"])
    check(types.tag == "{" + ns + "package/2006/content-types}Types", "invalid_content_types")

    def relationships(path):
        root = _parse(files[path])
        check(root.tag == package+"Relationships", "invalid_relationships")
        records = root.findall(package+"Relationship")
        targets = {r.get("Id"): r for r in records}
        check(len(targets) == len(records) and all(targets), "ambiguous_relationship")
        return targets

    root = relationships("_rels/.rels")
    office = [r for r in root.values() if r.get("Type") == rel + "/officeDocument"]
    check(len(office) == 1 and office[0].get("Target") in ("xl/workbook.xml", "/xl/workbook.xml") and
          office[0].get("TargetMode", "Internal") == "Internal", "invalid_workbook_target")
    links = relationships("xl/_rels/workbook.xml.rels")
    sheets = _parse(files["xl/workbook.xml"]).findall(main+"sheets/"+main+"sheet")
    seen = set()
    for sheet in sheets:
        target = links.get(sheet.get("{" + rel + "}id"))
        check(target is not None and target.get("Type") == rel + "/worksheet" and
              target.get("TargetMode", "Internal") == "Internal", "unknown_sheet")
        # A single leading slash denotes the package root. Otherwise resolve
        # relative to xl/workbook.xml. Never decode escapes or collapse paths.
        raw = target.get("Target", "")
        name = raw[1:] if raw.startswith("/") else "xl/" + raw
        check(re.fullmatch(r"xl/worksheets/[A-Za-z0-9._~/-]+\.xml", name) and _safe(name),
              "invalid_sheet_target")
        check(name in files and name not in seen, "missing_or_duplicate_sheet")
        seen.add(name)


def _inventory(rows):
    files = [r for r in rows if r["state"] != "directory"]
    return dict(entries=len(rows), files=len(files),
                available=sum(r["state"] == "available" for r in files),
                gated=sum(r["state"] == "gated" for r in files),
                inventory_only=sum(r["state"] == "inventory_only" for r in files),
                individually_verified=sum(r["verified"] for r in files),
                verified_workbooks=sum(r["kind"] == "workbook" and r["state"] == "available"
                                       for r in files))


class _Job:
    def __init__(self, limits, lot):
        fields(limits, "", " ".join(MAXIMA))
        self.limits = {k: number(limits.get(k, v), v) for k, v in MAXIMA.items()}
        self.used = dict(members=0, expanded_bytes=0, pages=0)
        self.lot = lot

    def charge(self, resource, amount):
        check(0 <= amount <= self.limits[resource] - self.used[resource],
              resource + "_limit", "limited")
        self.used[resource] += amount

    def _book(self, data, entries, report):
        # C046 passive part reader. Both the package and the parts count
        # against this job, even on failure. No workbook success on partials.
        parts, rows = [], []
        report.update(members=rows, warnings=[])
        check(sum(item.size for item in entries) <= CEILINGS["expanded_bytes"],
              "workbook_size_limit", "limited")
        for item in entries:
            _eligible(item, self.limits["ratio"])
            row = dict(path=item.path, ordinal=item.ordinal, offset=item.offset,
                       state="inspected", events=["check"])
            payload = _expand(data, item, self, row)
            rows.append(row)
            if not item.path.endswith("/"):
                parts.append((row, payload))
        read_workbook(parts, report)
        _check_sheets(parts)
        report["kind"] = "workbook"
        return report

    def _identify(self, row, payload, depth, recursive):
        kind = _kind(payload)
        row["kind"] = kind
        if kind == "zip":
            row["directory_opened"] = False
            check(depth < self.limits["depth"], "depth_limit", "deferred")
            report = {}
            entries = directory(payload, report, self)
            row["directory_opened"] = True
            if any(e.path == "xl/workbook.xml" for e in entries):
                book = self._book(payload, entries, report)
                row.update(kind="workbook", workbook=book)
                row["warnings"].extend(book["warnings"])
            else:
                report["members"] = [self.member(payload, e, row, depth+1, recursive, recursive)
                                     for e in entries]
                row["archive"] = report
                _finish(report)
                check(report["state"] == "available", "nested_hold", "partial")
        elif kind == "pdf":
            report = dict(warnings=[])
            read_pdf(payload, report, self)
            row.update(pages=report["page_count"])
            row["warnings"].extend(report["warnings"])
        elif kind == "dwg":
            row.update(vector=True, signature=payload[:6].decode())
            row["warnings"].append("signature_only")
        elif payload.startswith(RAR):
            row.update(kind="rar", preview=None)
            raise Hold("decoder_unavailable", "unsupported")
        elif payload.startswith(PNG):
            row.update(kind="png", raster=raster(payload, self.limits["pixels"]))
            row["warnings"].append("header_only")
        elif DXF.match(payload[:64]):
            row.update(kind="dxf", vector=True, candidate="DXF")
            row["drawing"] = read_dxf(payload, row["reference"])
            row["warnings"].append("labels_only")
        elif payload.startswith(b"DRAWING INDEX\n"):
            row.update(kind="drawing_index", citations=read_index(payload))
        else:
            raise Hold("unsupported_format", "unsupported")
        row["state"] = "available"

    def member(self, data, item, parent, depth, selected, recursive):
        reference = key("member", parent["reference"], parent["sha256"], item.ordinal,
                        item.offset, item.path)
        row = dict(reference=reference, parent_reference=parent["reference"],
                   parent_sha256=parent["sha256"], lot=self.lot, ordinal=item.ordinal,
                   path=item.path, offset=item.offset, data_offset=item.start,
                   compressed_bytes=item.stop-item.start, size=item.size,
                   crc32=f"{item.crc:08x}", method=item.method, flags=item.flags,
                   depth=depth, verified=False, state="inventory_only", kind="unknown",
                   selected=selected, warnings=[], materialized=False)
        try:
            _eligible(item, self.limits["ratio"])
            if item.path.endswith("/"):
                row.update(state="directory", kind="directory")
            elif selected:
                if item.size > CEILINGS["expanded_bytes"]:
                    self.charge("expanded_bytes", item.size)
                    digest = _large_digest(data, item)
                    row.update(sha256=digest, verified=True)
                    raise Hold("hash_only", "unsupported")
                audit = dict(events=["check"])
                payload = _expand(data, item, self, audit)
                row.update(sha256=audit["sha256"], verified=True)
                self._identify(row, payload, depth, recursive)
        except Hold as err:
            state = {"encrypted": "gated", "oversized": "limited"}.get(err.state, err.state)
            if err.reason in ("invalid_crc", "invalid_size", "invalid_deflate", "invalid_deflate_size"):
                state = "upstream_integrity_failure"
            row.update(state=state)
            row["warnings"].append(err.reason)
        return row


def _finish(report):
    rows = report["members"]
    link(rows)
    inventory = _inventory(rows)
    report.update(inventory=inventory, state="partial", warnings=[])
    if report["collisions"]:
        report["warnings"].append("name_collision")
    if any(row["state"] == "upstream_integrity_failure" for row in rows):
        report["warnings"].append("upstream_integrity_failure")
    if any(edge["status"] != "listed" for row in rows for edge in row.get("citations", [])):
        report["warnings"].append("unresolved_references")
    elif not inventory["files"]:
        report["state"] = "no_listed_files"
    elif inventory["files"] == inventory["available"]:
        report["state"] = "available"
    elif inventory["files"] == inventory["inventory_only"]:
        report["state"] = "inventory_only"
    else:
        report["warnings"].append("members_held")


def _run(archive, stop=None):
    fields(archive, "transfer name", "body_b64 limits verify resume")
    name = archive["name"]
    require(isinstance(name, str) and name.strip() and len(name) <= 512 and name.isprintable(),
            "Missing name")
    resuming = "resume" in archive
    saved = archive.pop("resume", None)
    require(not resuming or stop is None and isinstance(saved, dict), "Invalid checkpoint")
    selection = archive.get("verify", [])
    recursive = selection == "all"
    require(recursive or isinstance(selection, list) and len(selection) <= 100
            and len({number(v, 100) for v in selection}) == len(selection), "Invalid selection")
    data, source = _source(archive)
    job = _Job(archive.get("limits", {}), source["route"]["scope"]["lot"])
    kind = "rar" if data.startswith(RAR) else _kind(data)
    report = dict(source=source, name=name, kind=kind, reference=source["transfer_reference"],
                  sha256=sha256(data).hexdigest(), bytes=len(data), state="unsupported",
                  inventory=None, members=None, warnings=[], preview=None, resumed=0,
                  limits=job.limits, used=job.used, network_started=False, access="private",
                  publication_allowed=False, extraction_allowed=False, download_allowed=False)
    try:
        check(kind == "zip", "decoder_unavailable" if kind == "rar" else "unsupported_archive",
              "unsupported")
        entries = directory(data, report, job)
    except Hold as err:
        require(not resuming and stop is None and (not selection or recursive), "No directory")
        report.update(state=err.state, warnings=[err.reason], retained_sha256=sha256(data).hexdigest())
        return report
    require(recursive or all(n <= len(entries) for n in selection), "Unknown ordinal")
    if resuming or stop is not None:
        after = number(saved["after"] if resuming else stop, len(entries)-1)
        checkpoint = dict(after=after, input_sha256=sha256(encode(archive).encode()).hexdigest())
    rows = []
    for entry in entries:
        rows.append(job.member(data, entry, report, 1, recursive or entry.ordinal in selection,
                               recursive))
        if (resuming or stop is not None) and entry.ordinal == after:
            # Revalidate the saved prefix before using it, restoring all counters
            # exactly once. Sibling references are resolved after the final row.
            checkpoint.update(members=rows, used=job.used)
            if not resuming:
                return checkpoint
            require(encode(saved) == encode(checkpoint), "Altered checkpoint")
            rows = saved["members"]
            report["resumed"] = after
    report.update(members=rows, retained_sha256=sha256(data).hexdigest())
    _finish(report)
    return report


def _bounded(archive, stop=None):
    try:
        raw = encode(archive).encode()
        require(len(raw) <= MAX_INPUT, "Input too large")
        return _run(json.loads(raw), stop)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError):
        pass
    raise ValueError("Invalid archive evidence")


def inspect_members(archive):
    """Inventory a verified transfer. By default do not decompress any member."""
    return _bounded(archive)


def save_checkpoint(archive, after, path):
    """Stop after a proper prefix. Publish a restart file without replacement."""
    path = Path(path)
    prefix = _bounded(archive, number(after, 99))
    require(len(encode(dict(archive, resume=prefix)).encode()) <= MAX_INPUT
            and len(json.dumps(prefix, indent=2, ensure_ascii=False).encode()) < MAX_INPUT,
            "Checkpoint too large")
    _write(path, prefix)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def validate(archive, decision):
    """Reject changed facts and unrecognized claims at a stable report coordinate."""
    def compare(wanted, actual, path):
        require(type(actual) is type(wanted), "Changed " + path)
        if isinstance(wanted, dict):
            for key in wanted:
                require(key in actual, "Changed " + path + "." + key)
                compare(wanted[key], actual[key], path + "." + key)
            require(len(wanted) == len(actual), "Changed " + path)
        elif isinstance(wanted, list):
            require(len(wanted) == len(actual), "Changed " + path)
            for i, (left, right) in enumerate(zip(wanted, actual)):
                compare(left, right, f"{path}.{i}")
        else:
            require(wanted == actual, "Changed " + path)

    compare(inspect_members(archive), decision, "archive")
    return True
