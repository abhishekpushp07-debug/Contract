"""Bounded CSV and JSON-table readers. Nothing is extracted onto disk."""
import csv
import io
import json
import re
import zlib

from adapter import Cell, Page, Row, Unreadable
from adapter.contract import MAX_BYTES
from policy.model import fields, require, rows
from rights.schema import canonical_origin
from validators.metadata import utc

from .access import ISSUER, label

V1 = ("official_id", "title", "lot", "amount", "emd", "supplier_id", "official_source",
      "issuer_tenant", "original_url", "visible_at", "deadline", "attachments", "action")
COLUMNS = {"v1": V1, "v2": V1 + ("zone",)}
MAX_ROWS = 512


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate member")
    return result


def _unsupported(value):
    raise ValueError("Non-integer JSON number")


def load_json(data):
    return json.loads(data, object_pairs_hook=_unique, parse_constant=_unsupported,
                      parse_float=_unsupported)


def roles(value):
    if value is None:
        return None
    require(len(rows(value, "roles")) <= 32, "Role limit")
    result = [label(role, "role", 64) for role in value]
    require(len(set(result)) == len(result), "Repeated role")
    return sorted(result)


def _unpack(body, compressed):
    if not compressed:
        return body
    stream = zlib.decompressobj(31)
    data = stream.decompress(body, MAX_BYTES + 1)
    require(stream.eof and not stream.unused_data and len(data) <= MAX_BYTES,
            "Incomplete, concatenated or oversized gzip member")
    return data


def _table(data, fmt, checkpoint):
    if fmt == "csv":
        table = csv.reader(io.StringIO(data, newline=""), strict=True)
        header = next(table, [])
        records = []
        for line in table:
            checkpoint()
            require(len(records) < MAX_ROWS and len(line) <= 32, "CSV limit")
            records.append(line)
        return header, records
    require(fmt == "json", "Unsupported container")
    table = load_json(data)
    fields(table, "columns rows")
    records = rows(table["rows"], "rows")
    require(len(records) <= MAX_ROWS, "JSON row limit")
    return table["columns"], records


class DeliveryReader:
    name = "supplier-table"
    release = 1
    operations = ("listing",)
    mime = "application/octet-stream"
    pagination = False

    def __init__(self, scope, item):
        self.scope = scope
        self.item = item
        self.facts = {}
        self.rows = []
        self.error = None

    def stop(self, status, code, **details):
        self.error = dict(status=status, code=code, **details)
        raise Unreadable()

    def parse(self, body, *, context, checkpoint):
        require(context.source_key == self.scope["source_key"], "Unbound reader")
        compressed = body.startswith(b"\x1f\x8b")
        self.facts.update(compression="gzip" if compressed else "none")
        try:
            data = _unpack(body, compressed)
            require(self.item["encoding"] in ("utf-8", "utf-8-sig"), "Unsupported encoding")
            header, records = _table(data.decode(self.item["encoding"]), self.item["format"], checkpoint)
            require(isinstance(header, list) and 0 < len(header) <= 32
                    and all(isinstance(k, str) and re.fullmatch("[a-z_]{1,40}", k) for k in header),
                    "Malformed header")
        except (ValueError, RecursionError, zlib.error, csv.Error):
            self.stop("quarantined", "invalid_file")
        self.facts.update(header=header, received_count=len(records))
        schema = self.item["schema"]
        missing = sorted(set(V1) - set(header))
        if schema not in self.scope["schemas"]:
            self.stop("paused", "schema_review", missing=missing)
        if tuple(header) != COLUMNS[schema]:
            self.stop("quarantined", "header_mismatch",
                      missing=sorted(set(COLUMNS[schema]) - set(header)))
        self.facts.update(mapping=schema)
        if len(records) != self.item["count"]:
            self.stop("incomplete", "trailer_count")
        projected = []
        for index, line in enumerate(records, 1):
            checkpoint()
            if not isinstance(line, list) or len(line) != len(header):
                self.stop("rejected", "row_width", row=index)
            record = dict(zip(header, line))
            self._validate(record, index)
            # The common fields occupy the first five columns in both formats.
            cells = tuple(Cell(k, "" if record[k] is None else str(record[k]),
                               "raw_id" if k == "official_id" else k) for k in header[:5])
            projected.append(Row(index, cells))
            self.rows.append(record)
        return Page(tuple(projected), "supplier-" + schema, empty=not records)

    def _validate(self, record, index):
        for key, value in record.items():
            try:
                if self.item["format"] == "csv":
                    if key in ("amount", "emd", "deadline", "original_url", "attachments") and value == "":
                        value = None
                    elif key == "attachments":
                        value = load_json(value)
                if key in ("amount", "emd"):
                    require(value is None or (type(value) in (int, str)
                            and re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,2})?", str(value))),
                            "Expected INR decimal or null")
                elif key == "original_url":
                    require(value is None or (isinstance(value, str) and len(value) <= 2048
                            and canonical_origin(value) == self.scope["issuer_origin"]),
                            "Unexpected issuer URL")
                elif key == "attachments":
                    value = roles(value)
                elif key in ("deadline", "visible_at"):
                    if key == "visible_at":
                        require(utc(value) <= utc(self.item["observed_at"]), "Future observation")
                    elif value is not None:
                        utc(value)
                elif key == "action":
                    require(value in ("upsert", "withdraw", "restore"), "Unsupported action")
                elif key in ISSUER.split():
                    require(value == self.scope[key], "Wrong issuer")
                else:
                    label(value, key, 1024 if key == "title" else 128)
                record[key] = value
            except (ValueError, RecursionError):
                self.stop("rejected", "invalid_field", row=index, field=key,
                          expected="INR decimal or null" if key in ("amount", "emd") else key)
