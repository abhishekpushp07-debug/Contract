"""B03 group 4 (field normalization): Indian amounts, fee/EMD/estimate states, milestones, dates and provenance."""
import re
from datetime import date
from decimal import Decimal

from detail.readers import key
from values.fields import normalize as read_value
from v3.b03.common import Rejected, sha


def amount(raw, locale="en-IN"):
    """B03.16 Read an Indian amount through the shared reader; the printed expression is always kept."""
    r = read_value(raw, "amount", locale)
    return {"raw": raw, "state": r["state"], "amount": r.get("amount"), "unit": r.get("unit"),
            "original": r.get("original_decimal"), "warnings": r["warnings"]}


def agree(a, b):
    """B03.16 Two readings agree only when both are numbers with equal value."""
    return a["state"] == b["state"] == "number" and Decimal(a["amount"]) == Decimal(b["amount"])


LABELS = {"tender fee": "fee", "tender fee (inr)": "fee", "document fee": "fee",
          "emd": "emd", "emd amount": "emd", "earnest money deposit": "emd",
          "estimated cost": "estimate", "tender value": "estimate", "estimated value": "estimate"}
_EXEMPT = re.compile(r"^(?:exempt(?:ed)?|waived|emd exempted|fee exempted|not applicable \(exempted\))\.?$")
KNOWN = {"number", "zero", "exempt"}


def money_fields(rows, locale="en-IN"):
    """B03.17 Map amounts by printed label; absent, blank, exempt and zero stay separate states."""
    out = {role: {"state": "absent", "amount": None, "raw": None, "label": None} for role in ("fee", "emd", "estimate")}
    unmapped = []
    for label, raw in rows:
        role = LABELS.get(key(label))
        if role is None:
            unmapped.append(label)
            continue
        if out[role]["label"] is not None:
            raise Rejected("duplicate-label", role=role, labels=[out[role]["label"], label])
        if not raw.strip():
            state, value = "blank", None
        elif role != "estimate" and _EXEMPT.match(key(raw)):
            state, value = "exempt", None
        else:
            r = read_value(raw, role, locale)
            state, value = (r["state"], r.get("amount")) if r["state"] in ("number", "zero") else ("unreadable", None)
        out[role] = {"state": state, "amount": value, "raw": raw, "label": label}
    return dict(out, unmapped=unmapped)


def known(field):
    return field["state"] in KNOWN


MILESTONES = {"published date": "published", "document download start date": "download_start",
              "bid submission start date": "submission_start", "bid submission end date": "closing",
              "bid opening date": "opening"}
_ROLES = {"published": "issue_date", "download_start": "purchase_start", "submission_start": "submission_start",
          "closing": "submission_end", "opening": "opening"}


def schedule(rows, source_format):
    """B03.18 Each milestone label is parsed into its own zoned timestamp; none fills another."""
    convention = {k: source_format[k] for k in ("date_order", "portal_zone")}
    out = {name: None for name in _ROLES}
    for label, raw in rows:
        name = MILESTONES.get(key(label))
        if name is None:
            continue
        r = read_value(raw, _ROLES[name], convention)
        out[name] = {"raw": raw, "label": label, "state": r["state"], "utc": r.get("utc"), "zone": r.get("zone")}
    checks = []
    if out["submission_start"] and out["published"] and out["submission_start"]["utc"] < out["published"]["utc"]:
        checks.append("submission-start-before-published")
    if out["submission_start"] and out["closing"] and out["submission_start"]["utc"] >= out["closing"]["utc"]:
        checks.append("submission-start-not-before-closing")
    return dict(out, checks=checks)


_NUMERIC = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def _valid(year, month, day):
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def read_date(raw, source_format=None):
    """B03.19 Resolve a numeric date only under a documented source format; otherwise keep readings for review."""
    m = _NUMERIC.match(raw.strip())
    if not m:
        raise Rejected("not-numeric-date", raw=raw)
    a, b, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    readings = sorted({r for r in (_valid(year, b, a), _valid(year, a, b)) if r})
    if source_format and source_format.get("date_order") in ("DMY", "MDY") and source_format.get("citation"):
        r = read_value(raw, "submission_end", {"date_order": source_format["date_order"]})
        if r["state"] == "local" and r["date"]:
            return {"raw": raw, "state": "resolved", "date": r["date"], "basis": source_format["citation"]}
    return {"raw": raw, "state": "unresolved", "date": None, "readings": readings,
            "reason": "no-documented-format", "review": True}


def countdown(reading, today):
    """B03.19 Days left; an unresolved date can never drive a countdown."""
    if reading["state"] != "resolved":
        raise Rejected("unresolved-date", raw=reading["raw"], readings=reading.get("readings"))
    return (date.fromisoformat(reading["date"]) - date.fromisoformat(today)).days


_DEADLINE = re.compile(r"Last date of submission:\s*(\d{2}/\d{2}/\d{4} \d{2}:\d{2})")


class SourceStore:
    """B03.20 Content-addressed copies: a citation resolves to the exact bytes it was read from."""

    def __init__(self):
        self.blobs = {}

    def capture(self, url, data, observed_at):
        version = sha(data)
        self.blobs.setdefault(version, data)
        return {"url": url, "version": version, "observed_at": observed_at}

    def text(self, version):
        return self.blobs[version].decode("utf-8").split("\f")


def cite_deadline(store, capture, revision):
    """B03.20 Attach version, page, text span and raw wording to a deadline revision."""
    for page_no, text in enumerate(store.text(capture["version"]), 1):
        m = _DEADLINE.search(text)
        if m:
            return {"revision": revision, "field": "closing", "raw": m.group(1), "url": capture["url"],
                    "version": capture["version"], "page": page_no, "span": [m.start(1), m.end(1)],
                    "observed_at": capture["observed_at"]}
    raise Rejected("deadline-not-found", version=capture["version"])


def trace(store, citation):
    """B03.20 Re-read the cited span from the cited version and confirm the original wording."""
    page = store.text(citation["version"])[citation["page"] - 1]
    excerpt = page[citation["span"][0]:citation["span"][1]]
    return {"revision": citation["revision"], "version": citation["version"], "page": citation["page"],
            "excerpt": excerpt, "matches": excerpt == citation["raw"]}
