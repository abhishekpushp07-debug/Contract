"""R35 exit: deterministic extraction of a ZIP bundle (PDF text, scanned PDF, XLSX) with paid AI off."""
from io import BytesIO
from zipfile import ZipFile

from workbook import inspect_sheets  # reuse the inert OOXML reader; formulas are never evaluated

from .core import Rejected
from .triage import DocumentReader, ocr_pages, route_pages

FIELDS = ("closing_date", "emd", "bid_amount")
MAX_MEMBERS = 16
MAX_BYTES = 1 << 20


def file_class(name, body):
    """R35 exit: file class from the bytes themselves (PDF digital or scan, XLSX), never from the name alone."""
    if body.startswith(b"%PDF-"):
        routes = route_pages(body)
        return ("pdf-scan" if len(ocr_pages(routes)) == len(routes) else "pdf-digital"), routes
    if body.startswith(b"PK") and name.endswith(".xlsx"):
        return "xlsx", None
    raise Rejected("unsupported_member", name=name)


def extract_bundle(data):
    """R35 exit: read every member deterministically; anything not readable stays unresolved for review."""
    out = {}
    with ZipFile(BytesIO(data)) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_MEMBERS or any(i.file_size > MAX_BYTES or i.is_dir() for i in infos):
            raise Rejected("bundle_limits")
        for info in sorted(infos, key=lambda i: i.filename):
            body = archive.read(info)
            kind, routes = file_class(info.filename, body)
            if kind == "xlsx":
                book = inspect_sheets(body)
                cell = book["sheets"][0]["cells"].get("B2")
                fields = dict(boq_rate=("INR " + cell["raw"]) if cell and not cell["formula"] else None)
                out[info.filename] = dict(file_class=kind, fields=fields, ocr_pages=[])
                continue
            reader = DocumentReader(body)
            fields = reader(FIELDS)
            out[info.filename] = dict(file_class=kind, fields=fields, ocr_pages=ocr_pages(routes),
                                      routes=[r["route"] for r in routes])
    return out
