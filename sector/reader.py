"""Read approved UTF-8 sector registers through the shared offline adapter."""
import csv
from io import StringIO
import re

from adapter import Cell, Page, Row, UnexpectedContent, Unreadable
from rights.schema import canonical_origin

from .stations import within_limit

# A publisher role is chosen for one reviewed route, never inferred from the host.
CHANNELS = {
    "railway": {"ireps": "notice", "zonal": "notice"},
    "psu": {"hq": "notice", "unit": "notice"},
    "gem": {"bids": "original_bid"},
    "airport": {"aai": "notice", "airport": "notice"},
    "roads": {"state": "notice", "scheme": "notice"},
    "infrastructure": {"notices": "notice", "results": "outcome"},
    "other": {"notices": "notice"},
}
REQUIRED = {"Tender No", "Work Description", "Tenant"}
DESTINATIONS = {"Drawing List": "drawing_list", "Submission Portal": "submission"}
COMMON = {
    "Family", "Channel", "Access", "Transaction", "Status", "Category", "Notice Type",
    "Document Reference", "Ministry", "Issuing Agency", "Office", "Unit Code",
    *REQUIRED, *DESTINATIONS,
}
SPECIFIC = {
    "railway": {"Buyer Division", "Zone", "Zone Code"},
    "psu": {"PSU", "Plant", "GeM Bid", "GeM Source Key"},
    "airport": {"Airport"},
    "roads": {"State", "Scheme", "Package"},
    "infrastructure": {"NIT No", "NIT Source Key", "Award"},
}
_LIMITED = re.compile(
    r"\b(log[ -]?in (?:required|to continue)|sign[ -]?in (?:required|to continue)|"
    r"bidder[ -]only|captcha|access denied|authentication required)\b|"
    r"\b(password|authorization|access_token|api_key|cookie) *[:=]", re.I)


class RegisterReader:
    name, release, mime = "sector-register", 1, "text/csv"
    operations, pagination = ("listing", "detail"), False

    def __init__(self, family, channel, detail_scope):
        self.family = family
        self.channel = channel
        self.detail_scope = detail_scope
        self.labels = COMMON | SPECIFIC.get(family, set())

    def _cells(self, labels, values, context):
        if len(values) != len(labels):
            raise Unreadable()
        data = dict(zip(labels, values))
        if (data["Tenant"] != context.tenant or data.get("Family", self.family) != self.family
                or data.get("Channel", self.channel) != self.channel):
            raise Unreadable()
        if data.get("Access", "public") != "public" or any(_LIMITED.search(v) for v in values):
            raise UnexpectedContent()
        for key, expected in self.detail_scope.items():
            if data.get(key) != expected:
                raise Unreadable()
        cells = []
        for label, raw in data.items():
            if not raw.isprintable() or len(raw) > (8192 if label == "Work Description" else 2048):
                raise Unreadable()
            if label in DESTINATIONS and raw.strip():
                canonical_origin(raw)
            elif "://" in raw or raw.startswith("//"):
                # A signed URL must not reappear in a plain-text evidence field.
                raise Unreadable()
            name = {"Tender No": "raw_id", "Work Description": "title"}.get(label)
            cells.append(Cell(label, raw, name))
        if self.family == "railway" and not within_limit(data["Work Description"]):
            raise Unreadable()
        return tuple(cells)

    def parse(self, body, *, context, checkpoint):
        checkpoint()
        try:
            lines = csv.reader(StringIO(body.decode("utf-8-sig"), newline=""), strict=True)
            labels = next(lines, [])
            if not (REQUIRED <= set(labels) and len(set(labels)) == len(labels) <= 48
                    and all(re.fullmatch(r"[\w .()-]{1,64}", name) and name.strip() == name
                            for name in labels)):
                raise Unreadable()
            # A misspelled scope header must not silently turn into absent context.
            reserved = {"tenant", "access", "family", "channel"}
            if any(name.casefold() in reserved and name not in COMMON for name in labels):
                raise Unreadable()
            rows = []
            for index, values in enumerate(lines, 2):
                checkpoint()
                if index > 257:
                    raise Unreadable()
                rows.append(Row(index, self._cells(labels, values, context)))
            return Page(tuple(rows), "sector")
        except (UnexpectedContent, Unreadable):
            raise
        except (csv.Error, ValueError) as exc:
            raise Unreadable() from exc
