"""Bind private metadata to a verified offline transfer and inspect its bytes."""
from hashlib import sha256
import json
import re

from budget.model import fields
from identity.model import MAX_INPUT, encode
from policy.model import require
from transfers import verify
from transfers.stream import CAP, _blocks, unpack as decode_body

from .archive import unpack
from .limits import Budget, Hold, check
from .pdf import read_pdf
from .workbook import read_workbook

_FORMATS = {
    "pdf": (("pdf",), ("application/pdf",)),
    "html": (("html", "htm"), ("text/html", "application/xhtml+xml")),
    "spreadsheet": (("xlsx", "xlsm"), ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                      "application/vnd.ms-excel.sheet.macroenabled.12")),
    "zip": (("zip",), ("application/zip", "application/x-zip-compressed")),
    "dwg": (("dwg",), ("image/vnd.dwg", "application/acad")),
}


def _kind(data):
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        return "zip"
    if data[:6] in (b"AC1012", b"AC1014", b"AC1015", b"AC1018", b"AC1021", b"AC1024",
                    b"AC1027", b"AC1032"):
        return "dwg"
    head = data[:512].lstrip(b"\xef\xbb\xbf \r\n\t").lower()
    if head.startswith((b"<!doctype html", b"<html", b"<head", b"<body", b"<form")):
        return "html"
    return "unknown"


def _preview(pages, limit):
    # A metadata-only worker with a bounded private output buffer. No renderer.
    output = bytearray()
    for page in pages:
        line = ("Page {page}: {width} x {height} pt, {text_layer}\n".format(**page)).encode()
        if len(line) > limit - len(output):
            raise BufferError
        output.extend(line)
    return output.decode()


def _archive(data, report, budget, depth, mimes):
    report.update(members=[], archive_opened=False, depth=depth)
    check(depth <= budget.limits["depth"], "depth_limit", "held")
    parts = unpack(data, report, budget)
    if report["collisions"]:
        report["warnings"].append("name_collision")
    if any(r["path"] == "xl/workbook.xml" for r in report["members"]):
        read_workbook(parts, report)
        return
    for row, payload in parts:
        row.update(_inspect(payload, row["path"], mimes.get(str(row["ordinal"])), budget, depth+1))
    report["preview"] = "inventory_only"
    if any(row["state"] == "encrypted" and "password_protected" in row["warnings"]
           for row in report["members"]):
        report.update(state="encrypted", preview="held")
        report["warnings"].insert(0, "protected_archive")
    elif any(row["state"] not in ("inspected", "recognized") for row in report["members"]):
        report["state"] = "partial"
        report["warnings"].append("members_held")


def _inspect(data, name, mime, budget, depth, mimes=None):
    kind = _kind(data)
    report = dict(name=name, declared_mime=mime, kind=kind, sha256=sha256(data).hexdigest(),
                  bytes=len(data), state="inspected", preview="held", warnings=[])
    try:
        if kind == "pdf":
            read_pdf(data, report, budget)
            try:
                report["preview_text"] = _preview(report["pages"], budget.limits["preview_bytes"])
                report["preview"] = "metadata"
            except BufferError:
                report["preview"] = "failed"
                report["warnings"].append("preview_byte_limit")
        elif kind == "zip":
            _archive(data, report, budget, depth, mimes or {})
        elif kind == "dwg":
            report.update(state="recognized", signature=data[:6].decode())
            report["warnings"].append("no_cad_renderer")
        else:
            raise Hold("html_document" if kind == "html" else "unsupported_format", "unsupported")
    except Hold as exc:
        report.update(state=exc.state, preview="held")
        report["warnings"].insert(0, exc.reason)
    extensions, types = _FORMATS.get(report["kind"], ((), ()))
    suffix = name.rpartition(".")[2].casefold() if "." in name else ""
    if suffix and suffix not in extensions and suffix != "bin":
        report["warnings"].append("extension_mismatch")
    if mime and mime.casefold() != "application/octet-stream" and mime.casefold() not in types:
        report["warnings"].append("mime_mismatch")
    return report


def _failures(report, path=()):
    if report["state"] not in ("inspected", "recognized", "partial"):
        yield dict(ordinals=list(path), category=report["state"], reason=report["warnings"][0])
    for row in report.get("members", []):
        yield from _failures(row, (*path, row["ordinal"]))


def _mime(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9.+-]{1,80}/[a-zA-Z0-9.+-]{1,100}", value),
            "Invalid declared type")
    return value


def _run(panel):
    fields(panel, "transfer name", "body_b64 declared_mime member_mimes limits")
    name = panel["name"]
    require(isinstance(name, str) and 0 < len(name) <= 512 and name.strip() and name.isprintable(),
            "Invalid display name")
    budget = Budget(panel.get("limits", {}))
    mimes = panel.get("member_mimes", {})
    require(isinstance(mimes, dict) and len(mimes) <= 100 and
            all(re.fullmatch("[1-9][0-9]{0,2}", k) and _mime(v) for k, v in mimes.items()),
            "Invalid member declaration")
    transfer = panel["transfer"]
    receipt = verify(transfer)
    require(receipt["state"] == "verified" and receipt["manifest"], "Unavailable transfer")
    latest = receipt["manifest"][-1]
    attempt = receipt["attempts"][-1]
    require(attempt["reference"] == latest["reference"] and attempt["access"] == "private"
            and attempt["streaming_sha256"] == latest["sha256"], "Unbound object")
    if "body_b64" in panel:
        body = decode_body(panel["body_b64"], CAP)
    else:
        require(attempt["status"] == 200, "Resumed object needs whole saved bytes")
        body = b"".join(block for _, block in _blocks(transfer["steps"][-1]["response"]["chunks"]))
    require(len(body) == latest["bytes"] and sha256(body).hexdigest() == latest["sha256"],
            "Wrong object")
    mime = _mime(panel.get("declared_mime", latest["mime"]))
    info = _inspect(body, name, mime, budget, 1, mimes)
    require(mimes.keys() <= {str(row["ordinal"]) for row in info.get("members", [])},
            "Unknown member")
    return dict(route=receipt["route"], binding=receipt["binding"], grant_id=receipt["grant_id"],
                transfer_reference=latest["reference"], captured_at=latest["captured_at"],
                transfer_mime=latest["mime"], original_sha256=sha256(body).hexdigest(),
                file=info, failures=list(_failures(info)), limits=budget.limits, used=budget.used,
                network_started=False, fetch_allowed=False, publication_allowed=False,
                download_allowed=False, extraction_allowed=False, access="private")


def inspect_document(panel):
    """Inspect one verified representation. No permissions or source authenticity inferred."""
    try:
        raw = encode(panel).encode()
        require(len(raw) <= MAX_INPUT, "Input too large")
        return _run(json.loads(raw))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError, RecursionError, OverflowError):
        pass
    raise ValueError("Invalid offline inspection evidence")


def validate(panel, decision):
    """Recompute every field including source bindings and member dispatch order."""
    def compare(expected, actual, path):
        require(type(expected) is type(actual), "Incorrect " + path)
        if isinstance(expected, dict):
            for key in expected:
                field = path + "." + key
                require(key in actual, "Incorrect " + field)
                compare(expected[key], actual[key], field)
            require(len(actual) == len(expected), "Incorrect " + path)
        elif isinstance(expected, list):
            require(len(actual) == len(expected), "Incorrect " + path)
            for index, (a, b) in enumerate(zip(expected, actual)):
                compare(a, b, path + "." + str(index))
        else:
            require(expected == actual, "Incorrect " + path)
    compare(inspect_document(panel), decision, "report")
    return True
