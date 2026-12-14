"""R35 group 1: exception triage (structured first, native text before OCR, page reuse, review queue, paid gate)."""
from decimal import Decimal
import json
import re

from inspection.limits import Budget
from inspection.pdf import read_pdf  # page inventory and text-layer presence, no rendering
from pdftext.syntax import Document  # per-page text spans and image records
from values import normalize  # existing amount and date grammar (lakh, crore, Devanagari digits)

from .core import Rejected, connect, digest, dispatch, sha

REPLACEMENT = "�"
MIN_VISIBLE = 8  # fewer visible characters is not a usable text layer
MAX_BAD_SHARE = 0.02  # more than 2% replacement characters is a decoding failure
MATERIAL = {"bid_amount": "amount", "emd": "amount", "tender_fee": "amount", "closing_date": "deadline"}
LABELS = {"bid_amount": "Estimated cost", "emd": "EMD", "tender_fee": "Tender fee", "closing_date": "Closing date"}


def canonical(kind, raw, locale="en-IN"):
    """R35 Lossless canonical form of an amount or date reading, or None when the grammar cannot read it exactly."""
    if not isinstance(raw, str) or not raw.strip() or REPLACEMENT in raw:
        return None
    if kind == "amount":
        read = normalize(raw, "amount", locale)
        if (read["state"] != "number" or read.get("currency_origin") != "stated" or read.get("approximate")
                or read.get("tax_basis") or read["warnings"]):
            return None
        return read["currency"] + " " + format(Decimal(read["amount"]).normalize(), "f")
    if kind in ("deadline", "date"):
        read = normalize(raw.replace(" IST", ""), "submission_end", locale)
        if read["state"] != "local" or read.get("tentative") or not read.get("date"):
            return None
        return read["date"] if kind == "date" or not read.get("time") else read["date"] + "T" + read["time"]
    raise Rejected("unknown_kind", kind=kind)


# R35.02 ---------------------------------------------------------------------------------------------------

def _pages(body, page_cap=64):
    inventory = dict(warnings=[])
    read_pdf(body, inventory, Budget({"pages": page_cap}))
    return inventory["pages"], Document(body, inventory["pages"])


def route_pages(body):
    """R35.02 Route each page on its own: a reliable native text layer is read directly, only weak pages go to OCR."""
    inventory, document = _pages(body)
    routes = []
    for item in inventory:
        record = document.read(item["page"])
        text = "\n".join(span["text"] for span in record["spans"])
        visible = sum(1 for c in text if not c.isspace())
        bad = text.count(REPLACEMENT)
        reasons = []
        if record["status"] in ("failed", "partial"):
            reasons.append("parser_warning")
        if visible < MIN_VISIBLE:
            reasons.append("sparse_text")
        elif bad / visible > MAX_BAD_SHARE:
            reasons.append("corrupt_characters")
        if not reasons:
            route = "native"
        elif record["images"]:
            route = "ocr"
        else:
            route = "review"
        routes.append(dict(page=item["page"], route=route, reasons=reasons, text_layer=item["text_layer"],
                           text=text if route == "native" else None,
                           text_sha256=sha(text.encode()) if route == "native" else None))
    return routes


def ocr_pages(routes):
    return [r["page"] for r in routes if r["route"] == "ocr"]


# R35.01 ---------------------------------------------------------------------------------------------------

class DocumentReader:
    """R35.01 Deterministic field reader over native page text; counts every invocation."""

    def __init__(self, body):
        self.body = body
        self.calls = []

    def __call__(self, fields):
        self.calls.append(tuple(fields))
        text = "\n".join(r["text"] for r in route_pages(self.body) if r["route"] == "native")
        found = {}
        for field in fields:
            match = re.search(r"^" + re.escape(LABELS[field]) + r": (.+)$", text, re.M)
            found[field] = match.group(1) if match else None
        return found


def resolve_fields(requested, structured, reader):
    """R35.01 Use verified structured values first; pass only missing or unverified fields to the document reader."""
    resolved, to_parse = {}, []
    for field in requested:
        item = structured.get(field) or {}
        if item.get("verified") is True and item.get("value") and item.get("evidence"):
            resolved[field] = dict(value=item["value"], via="structured", evidence=item["evidence"])
        else:
            to_parse.append(field)
    readings = reader(tuple(to_parse)) if to_parse else {}
    for field in to_parse:
        value = readings.get(field)
        resolved[field] = dict(value=value, via="document" if value else "unresolved", evidence=None)
    return dict(resolved=resolved, parsed_fields=to_parse)


# R35.03 ---------------------------------------------------------------------------------------------------

class ParserError(Exception):
    """R35.03 A page parser could not produce an extract."""


def page_records(body):
    """R35.03 Page number, content fingerprint and parsed record for every physical page."""
    inventory, document = _pages(body)
    out = []
    for item in inventory:
        record = document.read(item["page"])
        info = document.objects[item["object_id"]][0]
        content = info.get(b"/Contents")
        stream = document.get(content)[1] if content is not None else b""
        images = sorted(i["sha256"] for i in record["images"])
        out.append(dict(page=item["page"], fingerprint=digest(dict(stream=sha(stream), images=images)),
                        record=record))
    return out


def native_parser(page, record):
    """R35.03 Default deterministic page parser: the text spans in content order."""
    return dict(page=page, text="\n".join(s["text"] for s in record["spans"]), images=len(record["images"]))


class PageStore:
    """R35.03 Completed page extracts keyed by page fingerprint and parser version; failures stay re-queued."""

    def __init__(self, path, parser_version):
        self.path, self.version = path, parser_version
        with connect(path) as con:
            con.execute("CREATE TABLE IF NOT EXISTS extracts (fingerprint TEXT, parser TEXT, status TEXT NOT NULL,"
                        " extract TEXT, error TEXT, PRIMARY KEY (fingerprint, parser))")

    def _row(self, con, fingerprint):
        return con.execute("SELECT status, extract FROM extracts WHERE fingerprint=? AND parser=?",
                           (fingerprint, self.version)).fetchone()

    def pending(self, body):
        """R35.03 Pages whose fingerprint has no successful extract for this parser version."""
        with connect(self.path) as con:
            return [p["page"] for p in page_records(body)
                    if (self._row(con, p["fingerprint"]) or ("missing",))[0] != "ok"]

    def run(self, body, parser=native_parser):
        parsed, reused, failed, extracts = [], [], [], {}
        with connect(self.path) as con:
            for page in page_records(body):
                row = self._row(con, page["fingerprint"])
                if row and row[0] == "ok":
                    reused.append(page["page"])
                    extracts[page["page"]] = json.loads(row[1])
                    continue
                parsed.append(page["page"])
                try:
                    extract = parser(page["page"], page["record"])
                except ParserError as error:
                    failed.append(page["page"])
                    con.execute("INSERT OR REPLACE INTO extracts VALUES (?, ?, 'failed', NULL, ?)",
                                (page["fingerprint"], self.version, str(error)))
                    continue
                extracts[page["page"]] = extract
                con.execute("INSERT OR REPLACE INTO extracts VALUES (?, ?, 'ok', ?, NULL)",
                            (page["fingerprint"], self.version, json.dumps(extract, sort_keys=True)))
        return dict(parsed=parsed, reused=reused, failed=failed, queue=failed, extracts=extracts)

    def rows(self):
        with connect(self.path) as con:
            return con.execute("SELECT fingerprint, parser, status FROM extracts ORDER BY fingerprint").fetchall()


# R35.04 ---------------------------------------------------------------------------------------------------

class ReviewQueue:
    """R35.04 Unresolved material fields keyed by revision and field; the public value stays unset."""

    def __init__(self, path):
        self.path = path
        with connect(path) as con:
            con.execute("CREATE TABLE IF NOT EXISTS review (revision TEXT, field TEXT, readings TEXT NOT NULL,"
                        " reason TEXT NOT NULL, PRIMARY KEY (revision, field))")

    def add(self, revision, field, readings, reason):
        with connect(self.path) as con:
            cursor = con.execute("INSERT OR IGNORE INTO review VALUES (?, ?, ?, ?)",
                                 (revision, field, json.dumps(readings, ensure_ascii=False), reason))
            return cursor.rowcount == 1

    def rows(self):
        with connect(self.path) as con:
            return con.execute("SELECT revision, field, readings, reason FROM review ORDER BY 1, 2").fetchall()


def settle(revision, readings, queue, locale="en-IN"):
    """R35.04 Publish a material field only when every source reading agrees exactly; otherwise queue it."""
    public, states = {}, {}
    for field in sorted(readings):
        kind = MATERIAL.get(field)
        values = readings[field]
        if kind is None:
            raise Rejected("not_material", field=field)
        forms = {canonical(kind, raw, locale) for raw in values}
        if None in forms or not values:
            reason = "unreadable_reading"
        elif len(forms) > 1:
            reason = "incompatible_readings"
        else:
            public[field], states[field] = forms.pop(), "published"
            continue
        queue.add(revision, field, list(values), reason)
        public[field], states[field] = None, "in_review:" + reason
    return dict(revision=revision, public=public, states=states)


# R35.05 ---------------------------------------------------------------------------------------------------

def _current(record, at):
    return record["start"] <= at < record["until"]


def paid_gate(excerpt, approval, grant, at, config=None):
    """R35.05 Paid use needs routing on, an explicit current approval and current processing rights for this excerpt.

    Scan difficulty, page count or OCR confidence are deliberately not inputs: none of them can authorise a call.
    """
    config = config or {}
    excerpt_id = digest(excerpt)
    reasons = []
    if config.get("model_routing") is not True:
        reasons.append("model_routing_off")
    if not approval:
        reasons.append("paid_approval_missing")
    elif approval.get("kind") != "paid_ai_use" or approval.get("excerpt") != excerpt_id:
        reasons.append("paid_approval_not_for_excerpt")
    elif not _current(approval, at):
        reasons.append("paid_approval_expired")
    if not grant:
        reasons.append("processing_rights_missing")
    elif "model_processing" not in grant.get("purposes", ()) or grant.get("excerpt") != excerpt_id:
        reasons.append("processing_rights_not_covering")
    elif not _current(grant, at):
        reasons.append("processing_rights_expired")
    return dict(excerpt=excerpt_id, may_reserve=not reasons, reasons=reasons)


def triage(body, structured, requested, *, revision, queue, approval=None, grant=None, at, config=None,
           dispatcher=None, reserve=None):
    """R35-1 Structured fields, then native text, then local routing; a model is reached only past the paid gate."""
    reader = DocumentReader(body)
    resolved = resolve_fields(requested, structured, reader)
    routes = route_pages(body)
    unresolved = sorted(f for f, v in resolved["resolved"].items() if v["via"] == "unresolved")
    for field in unresolved:
        queue.add(revision, field, [], "no_deterministic_reading")
    excerpt = dict(revision=revision, pages=ocr_pages(routes), fields=unresolved)
    if unresolved:
        gate = paid_gate(excerpt, approval, grant, at, config)
    else:
        gate = dict(excerpt=digest(excerpt), may_reserve=False, reasons=["nothing_unresolved"])
    if gate["may_reserve"] and reserve is not None and reserve(excerpt):
        dispatch(dispatcher, excerpt)  # only an offline stub is accepted; paid AI is off
    return dict(resolved=resolved["resolved"], parsed_fields=resolved["parsed_fields"],
                routes=[(r["page"], r["route"]) for r in routes], unresolved=unresolved, gate=gate,
                model_calls=len(dispatcher.calls) if dispatcher is not None else 0)
