"""R35 group 4: default-zero money ceiling, per-call cost holds, approved excerpts, privacy screen, staged suggestions."""
import re
import sqlite3

from .core import Rejected, connect, dispatch
from .triage import LABELS, canonical

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS calls (seq INTEGER PRIMARY KEY AUTOINCREMENT, call TEXT NOT NULL UNIQUE,"
    " parent TEXT, revision TEXT NOT NULL, estimate_minor INTEGER NOT NULL, state TEXT NOT NULL"
    " CHECK (state IN ('held', 'denied')), reason TEXT, outcome TEXT)",
    "CREATE TRIGGER IF NOT EXISTS calls_keep BEFORE DELETE ON calls"
    " BEGIN SELECT RAISE(ABORT, 'cost_record_append_only'); END",
    "CREATE TRIGGER IF NOT EXISTS calls_terms BEFORE UPDATE OF seq, call, parent, revision, estimate_minor, state,"
    " reason ON calls BEGIN SELECT RAISE(ABORT, 'cost_record_append_only'); END",
    "CREATE TRIGGER IF NOT EXISTS calls_outcome BEFORE UPDATE OF outcome ON calls WHEN OLD.outcome IS NOT NULL"
    " BEGIN SELECT RAISE(ABORT, 'outcome_already_recorded'); END",
)


def ceiling_minor(config):
    """R35.16 Spend ceiling in minor currency units (paise); an unset ceiling is zero."""
    value = (config or {}).get("spend_ceiling_minor")
    if value is None:
        return 0
    if type(value) is not int or value < 0:
        raise Rejected("ceiling_not_minor_units", value=value)
    return value


class CostRecord:
    """R35.16-17 Append-only cost record: one hold or denial per call ID, retries linked to their parent."""

    def __init__(self, path):
        self.path = path
        with connect(path) as con:
            for statement in SCHEMA:
                con.execute(statement)

    def _insert(self, con, call, revision, estimate, state, reason, parent):
        con.execute("INSERT INTO calls (call, parent, revision, estimate_minor, state, reason, outcome)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (call, parent, revision, estimate, state, reason, "not_dispatched" if state == "denied" else None))

    def _existing(self, con, call, terms):
        row = con.execute("SELECT parent, revision, estimate_minor, state, reason FROM calls WHERE call=?",
                          (call,)).fetchone()
        if row is not None and (row[0], row[1], row[2]) != terms:
            raise Rejected("conflicting_call", call=call)
        return row

    def hold(self, call, revision, estimate_minor, config, *, allowance, parent=None):
        """R35.16-17 Reserve money for this call before dispatch, or log the denial; replays add nothing."""
        ceiling = ceiling_minor(config)
        if type(estimate_minor) is not int or estimate_minor <= 0:
            raise Rejected("estimate_not_minor_units", estimate=estimate_minor)
        con = sqlite3.connect(self.path, isolation_level=None)
        try:
            con.execute("BEGIN IMMEDIATE")
            row = self._existing(con, call, (parent, revision, estimate_minor))
            if row is not None:
                con.execute("COMMIT")
                return dict(call=call, state=row[3], reason=row[4], new=False)
            if parent is not None and not con.execute("SELECT 1 FROM calls WHERE call=?", (parent,)).fetchone():
                con.execute("ROLLBACK")
                raise Rejected("unknown_parent", parent=parent)
            held = con.execute("SELECT COALESCE(SUM(estimate_minor), 0) FROM calls WHERE state='held'").fetchone()[0]
            if not allowance:
                reason = "revision_allowance_unavailable"
            elif ceiling == 0:
                reason = "spend_ceiling_zero"
            elif held + estimate_minor > ceiling:
                reason = "insufficient_unreserved_funds"
            else:
                reason = None
            state = "denied" if reason else "held"
            self._insert(con, call, revision, estimate_minor, state, reason, parent)
            con.execute("COMMIT")
            return dict(call=call, state=state, reason=reason, new=True)
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    def deny(self, call, revision, reason, *, parent=None):
        """R35-4 Log a call refused by another gate (privacy, approval) before any dispatch."""
        with connect(self.path) as con:
            row = self._existing(con, call, (parent, revision, 0))
            if row is None:
                self._insert(con, call, revision, 0, "denied", reason, parent)
        return dict(call=call, state="denied", reason=reason, new=row is None)

    def dispatch(self, call, dispatcher, request):
        """R35.17 Dispatch only a held call that has no outcome yet; the outcome is written once."""
        with connect(self.path) as con:
            row = con.execute("SELECT state, outcome FROM calls WHERE call=?", (call,)).fetchone()
        if row is None or row[0] != "held":
            raise Rejected("no_cost_hold", call=call)
        if row[1] is not None:
            raise Rejected("already_dispatched", call=call)
        try:
            outcome = dispatch(dispatcher, request)
        except Rejected as refused:
            outcome = "refused:" + refused.reason  # still written: a refused call is never omitted
        with connect(self.path) as con:
            con.execute("UPDATE calls SET outcome=? WHERE call=?", (outcome, call))
        return outcome

    def rows(self):
        with connect(self.path) as con:
            return con.execute("SELECT call, parent, revision, estimate_minor, state, reason, outcome FROM calls"
                               " ORDER BY seq").fetchall()

    def totals(self):
        rows = self.rows()
        return dict(calls=len(rows), held_minor=sum(r[3] for r in rows if r[4] == "held"),
                    denied=sum(r[4] == "denied" for r in rows),
                    failed=sum(r[6] not in (None, "ok", "not_dispatched") for r in rows),
                    succeeded=sum(r[6] == "ok" for r in rows))


# R35.18 ---------------------------------------------------------------------------------------------------

def clause_span(pages, page, text):
    """R35.18 Approved span (page, start, end) of an exact clause text on one page."""
    start = pages[page].find(text)
    if start < 0 or pages[page].find(text, start + 1) >= 0:
        raise Rejected("clause_not_unique", page=page)
    return dict(page=page, start=start, end=start + len(text))


def _inside(span, approved):
    return any(a["page"] == span["page"] and a["start"] <= span["start"] < span["end"] <= a["end"] for a in approved)


def _text(pages, spans):
    return "\n".join(pages[s["page"]][s["start"]:s["end"]] for s in spans)


def build_request(pages, approved, requested):
    """R35.18 Build request text from approved page and character spans only, then validate it."""
    for span in requested:
        if span["page"] not in pages or not 0 <= span["start"] < span["end"] <= len(pages[span["page"]]):
            raise Rejected("span_out_of_range", span=span)
        if not _inside(span, approved):
            raise Rejected("span_outside_approval", span=span)
    request = dict(spans=[dict(s) for s in requested], text=_text(pages, requested))
    validate_request(request, pages, approved)
    return request


def validate_request(request, pages, approved):
    """R35.18 The final text must equal the approved spans it names, character for character."""
    if not all(_inside(s, approved) for s in request["spans"]) or request["text"] != _text(pages, request["spans"]):
        raise Rejected("payload_text_mismatch")
    return True


# R35.19 ---------------------------------------------------------------------------------------------------

REVIEWED_FIELDS = ("revision", "clause_id", "clause_text")
PRIVATE = {
    "bank_account": re.compile(r"(?i)\b(?:a/c|account)\b[^0-9]{0,16}\d{9,18}\b"),
    "ifsc": re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b"),
    "pan": re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "phone": re.compile(r"(?<![\d,])(?:\+91[ -]?)?[6-9]\d{9}(?![\d,])"),
    "credential": re.compile(r"(?i)\b(?:password|passcode|otp|api[ _-]?key|secret|bearer|token)\b\s*[:=]"),
    "long_digits": re.compile(r"(?<![\d,])\d{11,18}(?![\d,])"),
}


def screen(payload):
    """R35.19 Allow only reviewed public clause fields and block the whole excerpt if private content is found."""
    extra = sorted(set(payload) - set(REVIEWED_FIELDS))
    if extra:
        raise Rejected("field_not_reviewed", fields=extra)
    found = sorted(kind for kind, pattern in PRIVATE.items()
                   if any(pattern.search(str(value)) for value in payload.values()))
    if found:
        raise Rejected("private_content_detected", kinds=found)
    return payload


def model_payload(pages, approved, requested, revision, clause_id):
    """R35.18-19 Approved spans first, then the privacy screen; nothing partial is ever returned."""
    request = build_request(pages, approved, requested)
    return screen(dict(revision=revision, clause_id=clause_id, clause_text=request["text"]))


# R35.20 ---------------------------------------------------------------------------------------------------

PATTERNS = {"deadline": re.compile(r"\b\d{2}/\d{2}/\d{4}(?: \d{2}:\d{2})?"),
            "amount": re.compile(r"\bINR [0-9][0-9,]*(?:\.[0-9]+)?(?: (?:lakh|crore))?")}
KINDS = {"closing_date": "deadline", "opening_date": "deadline", "emd": "amount", "bid_amount": "amount"}


class Staging:
    """R35.20 Suggested values wait in staging until a reviewer matches them to the cited official passage."""

    def __init__(self, path):
        self.path = path
        with connect(path) as con:
            con.execute("CREATE TABLE IF NOT EXISTS staged (revision TEXT, field TEXT, value TEXT NOT NULL,"
                        " citation TEXT NOT NULL, state TEXT NOT NULL, reason TEXT, PRIMARY KEY (revision, field))")

    def stage(self, revision, field, value, citation):
        with connect(self.path) as con:
            con.execute("INSERT OR IGNORE INTO staged VALUES (?, ?, ?, ?, 'staged', 'awaiting_review')",
                        (revision, field, value, citation))

    def review(self, revision, field, passage):
        """R35.20 Confirm only when the passage is the cited clause of the same revision and states the value."""
        with connect(self.path) as con:
            row = con.execute("SELECT value, citation, state FROM staged WHERE revision=? AND field=?",
                              (revision, field)).fetchone()
            if row is None:
                raise Rejected("not_staged", field=field)
            value, citation, state = row
            if state == "confirmed":
                return dict(field=field, state=state, reason=None)
            kind = KINDS[field]
            text = passage["text"]
            if field in LABELS:  # read only what the passage states for this field's own label
                text = "\n".join(re.findall(r"^" + re.escape(LABELS[field]) + r": (.+)$", text, re.M))
            stated = {canonical(kind, raw) for raw in PATTERNS[kind].findall(text)} - {None}
            if (passage["revision"], passage["clause"]) != (revision, citation):
                state, reason = "withheld", "citation_mismatch"
            elif canonical(kind, value) not in stated:
                state, reason = "withheld", "suggestion_not_in_source"
            else:
                state, reason = "confirmed", None
            con.execute("UPDATE staged SET state=?, reason=? WHERE revision=? AND field=?",
                        (state, reason, revision, field))
        return dict(field=field, state=state, reason=reason)

    def public(self, revision):
        with connect(self.path) as con:
            return dict(con.execute("SELECT field, value FROM staged WHERE revision=? AND state='confirmed'"
                                    " ORDER BY field", (revision,)).fetchall())

    def rows(self):
        with connect(self.path) as con:
            return con.execute("SELECT revision, field, value, state, reason FROM staged ORDER BY 1, 2").fetchall()
