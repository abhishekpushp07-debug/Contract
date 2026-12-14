"""Account for every listing row once, keyed by page and row fingerprint.

Inputs are plain data from earlier live stages: page captures from the
listing parser and the classifier's kind for each row fingerprint. Nothing
here fetches, stores or reads a clock. Keep one Book per listing scan and
one writer per Book.
"""
from collections import Counter, defaultdict
from dataclasses import asdict, astuple, dataclass
import re

from pages import evidence
from policy.model import fields, require, rows, text


ACCEPTED = ("invitation", "eoi")  # An EOI is an open opportunity.
EXCLUDED = ("award", "auction_sale", "prequalification_result", "corrigendum", "cancellation")
KINDS = (*ACCEPTED, *EXCLUDED, "unknown_review")
DISPOSITIONS = ("accepted", "excluded", "duplicate", "unresolved", "unclassified")
MAX_ROWS = 10_000     # distinct rows in one Book
MAX_CAPTURE = 1_000   # rows in one page capture
MAX_READS = 4_096     # distinct captures in one Book


def _label(value, name, limit=256):
    text(value, name)
    require(len(value) <= limit and value.isprintable() and any(c.isalnum() for c in value),
            f"{name} must be printable text of at most {limit} characters")
    return value


def _optional(value, name):
    return None if value is None else _label(value, name)


def _facts(item):
    fields(item, "tender_id reference_number title fingerprint")
    fingerprint = item["fingerprint"]
    require(type(fingerprint) is str and re.fullmatch("[0-9a-f]{64}", fingerprint),
            "Expected a lowercase SHA-256 row fingerprint")
    return fingerprint, dict(
        tender_id=_label(item["tender_id"], "tender_id"),
        reference_number=_optional(item["reference_number"], "reference_number"),
        title=_label(item["title"], "title", 1000))


@dataclass(frozen=True)
class Row:
    """One (page, fingerprint) row and its single disposition."""
    page: str
    fingerprint: str
    tender_id: str
    reference_number: str | None
    title: str
    kind: str | None
    disposition: str
    reason: str | None


@dataclass(frozen=True)
class Tally:
    """Row counts. The five dispositions always sum to the rows."""
    rows: int
    accepted: int
    excluded: int
    duplicate: int
    unresolved: int
    unclassified: int

    def __post_init__(self):
        counts = astuple(self)
        require(all(type(n) is int and n >= 0 for n in counts) and sum(counts[1:]) == self.rows,
                "Totals do not reconcile: dispositions must sum to rows")


def _tally(items):
    counts = Counter(row.disposition for row in items)
    return Tally(len(items), *(counts[name] for name in DISPOSITIONS))


def _reasons(items):
    counts = Counter((row.disposition, row.reason) for row in items if row.reason)
    return tuple((disposition, reason, n) for (disposition, reason), n in sorted(counts.items()))


@dataclass(frozen=True)
class Page:
    """Counts for one page key. Coverage is "rows" only when every complete
    read listed exactly the rows recorded for the page, otherwise "partial"."""
    page: str
    coverage: str
    counts: Tally


@dataclass(frozen=True)
class Account:
    """Every row with its disposition, page counts, totals and a breakdown of
    (disposition, reason, rows) for each row set aside with a reason."""
    rows: tuple[Row, ...]
    pages: tuple[Page, ...]
    totals: Tally
    reasons: tuple[tuple[str, str, int], ...]

    def encode(self):
        """Canonical JSON bytes. Equal accounts give identical bytes."""
        return evidence.encode(asdict(self))


class Book:
    """Rows of one listing scan keyed by (page key, row fingerprint).

    Each call validates its whole input before changing anything. A repeated
    capture or kind that is already recorded writes nothing.
    """

    def __init__(self):
        self._rows = {}      # (page, fingerprint) -> facts, in first-seen order
        self._content = {}   # fingerprint -> facts
        self._reads = {}     # page -> {(coverage, frozenset of fingerprints)}
        self._kinds = {}     # fingerprint -> classifier kind
        self._writes = []

    @property
    def writes(self):
        """Every recorded change, in order."""
        return tuple(self._writes)

    def capture(self, page_capture):
        """Record one read of a listing page: a first read, retry or replay."""
        fields(page_capture, "page coverage rows")
        page = _label(page_capture["page"], "page")
        coverage = _label(page_capture["coverage"], "coverage", 64)
        items = rows(page_capture["rows"], "rows")
        require(len(items) <= MAX_CAPTURE, "Too many rows in one capture")
        seen = {}
        for item in items:
            fingerprint, facts = _facts(item)
            # The fingerprint hashes the canonical row. Other content under the
            # same fingerprint is corrupt input, never a newer version.
            require(seen.setdefault(fingerprint, facts) == facts
                    and self._content.get(fingerprint, facts) == facts,
                    "Fingerprint reused for different row content")
        new = [fingerprint for fingerprint in seen if (page, fingerprint) not in self._rows]
        read = (coverage, frozenset(seen))
        fresh = read not in self._reads.get(page, ())
        require(len(self._rows) + len(new) <= MAX_ROWS
                and sum(map(len, self._reads.values())) + fresh <= MAX_READS, "Scan too large")
        for fingerprint in new:
            self._rows[page, fingerprint] = self._content.setdefault(fingerprint, seen[fingerprint])
            self._writes.append(("row", page, fingerprint))
        if fresh:
            self._reads.setdefault(page, set()).add(read)
            self._writes.append(("read", page, coverage, evidence.digest(sorted(seen))))
        return dict(page=page, rows=len(seen), new=len(new), repeated=len(seen) - len(new))

    def categorize(self, kinds):
        """Record the classifier's kind for each observed row fingerprint."""
        require(isinstance(kinds, dict) and len(kinds) <= MAX_ROWS,
                "Expected classifier kinds by row fingerprint")
        new = {}
        for fingerprint, kind in kinds.items():
            require(fingerprint in self._content, "Classification for an unobserved row")
            require(kind in KINDS, "Unknown classification kind")
            require(self._kinds.get(fingerprint, kind) == kind, "Conflicting classification for a row")
            if fingerprint not in self._kinds:
                new[fingerprint] = kind
        self._kinds.update(new)
        self._writes.extend(("kind", fingerprint, kind) for fingerprint, kind in new.items())
        return dict(rows=len(kinds), new=len(new), repeated=len(kinds) - len(new))

    def account(self):
        """Give every recorded row exactly one disposition and count them."""
        clashes = Counter((page, facts["tender_id"]) for (page, _), facts in self._rows.items())
        result = []
        for (page, fingerprint), facts in self._rows.items():
            kind = self._kinds.get(fingerprint)
            if clashes[page, facts["tender_id"]] > 1:
                # A retry showed this tender with other content. Keep both versions.
                outcome = "unresolved", "conflicting_row"
            elif kind in (None, "unknown_review"):
                outcome = "unclassified", kind or "awaiting_classification"
            elif kind in EXCLUDED:
                outcome = "excluded", kind
            else:
                outcome = "accepted", None
            result.append(Row(page, fingerprint, **facts, kind=kind,
                              disposition=outcome[0], reason=outcome[1]))
        by_page = defaultdict(list)
        for row in result:
            by_page[row.page].append(row)
        pages = []
        for page, reads in self._reads.items():
            listed = frozenset(row.fingerprint for row in by_page[page])
            full = [fingerprints for coverage, fingerprints in reads if coverage == "rows"]
            coverage = "rows" if full and all(found == listed for found in full) else "partial"
            pages.append(Page(page, coverage, _tally(by_page[page])))
        return Account(tuple(result), tuple(pages), _tally(result), _reasons(result))
