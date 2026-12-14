"""Account for every listing row once, keyed by page and row fingerprint.

Inputs are plain data from earlier live stages: page captures from the
listing parser, the classifier's kind for each row fingerprint and an
optional independent ledger of references. Nothing here fetches, stores or
reads a clock. Keep one Book per listing scan and one writer per Book.
"""
from collections import Counter, defaultdict
from dataclasses import asdict, astuple, dataclass
import re
import unicodedata

from identity.model import _UNKNOWN, _compact, _words, comparison
from pages import evidence
from policy.model import fields, require, rows, text


ACCEPTED = ("invitation", "eoi")  # An EOI is an open opportunity.
EXCLUDED = ("award", "auction_sale", "prequalification_result", "corrigendum", "cancellation")
KINDS = (*ACCEPTED, *EXCLUDED, "unknown_review")
DISPOSITIONS = ("accepted", "excluded", "duplicate", "unresolved", "unclassified")
PLACEHOLDERS = frozenset(map(_compact, _UNKNOWN))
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


def _year(value):
    # The identity resolver's rule: consecutive years such as 2026-27.
    require(value is None or type(value) is str and re.fullmatch(r"[1-9][0-9]{3}-[0-9]{2}", value)
            and (int(value[:4]) + 1) % 100 == int(value[-2:]), "Invalid financial year")
    return value


def _facts(item):
    fields(item, "tender_id reference_number title fingerprint", "issuer financial_year")
    fingerprint = item["fingerprint"]
    require(type(fingerprint) is str and re.fullmatch("[0-9a-f]{64}", fingerprint),
            "Expected a lowercase SHA-256 row fingerprint")
    return fingerprint, dict(
        tender_id=_label(item["tender_id"], "tender_id"),
        reference_number=_optional(item["reference_number"], "reference_number"),
        title=_label(item["title"], "title", 1000),
        issuer=_optional(item.get("issuer"), "issuer"),
        financial_year=_year(item.get("financial_year")))


def _known(value):
    """Placeholders such as N/A never confirm or separate a match."""
    if value is not None and _compact(value) not in PLACEHOLDERS:
        return comparison(value)


def _ledger(value):
    if value is None:
        return None
    require(isinstance(value, (set, frozenset, list, tuple)) and len(value) <= MAX_ROWS,
            "Expected a collection of ledger references")
    references = {_label(reference, "ledger reference") for reference in value}
    require(all(map(_known, references)), "Placeholder ledger reference")
    return references


def _fold(value):
    """Identity's folding of case, punctuation and compatibility forms, with
    every Unicode decimal digit in ASCII. Leading zeros stay significant, so
    NIT-4 and NIT-04 remain different references."""
    return "".join(str(unicodedata.digit(c)) if c.isdecimal() else c for c in _compact(value))


def _printed(value):
    """The key a ledger reference shares with a row's reference: the folded
    reference, or the text itself when folding leaves no word."""
    folded = _fold(value)
    return ("fold", folded) if folded else ("text", comparison(value))


def _identity(facts):
    ref = _known(facts["reference_number"])
    return dict(tender_id=facts["tender_id"], fold=ref and _fold(ref),
                scope=(ref, _known(facts["issuer"]), facts["financial_year"]),
                words=frozenset(_words(facts["title"])))


def _similar(a, b):
    """Titles sharing at least two thirds of their combined words. A title can
    have no words, for example one written only in Arabic presentation forms."""
    shared = len(a & b)
    return shared > 0 and 3 * shared >= 2 * len(a | b)


class _Matcher:
    """Compare invitation rows in first-seen order. Only identity confirms a copy.

    Every index points at accepted rows. A duplicate adds its tender ID and
    scope as aliases of its accepted row, once per distinct value, so a long
    run of copies costs constant time per row.
    """

    def __init__(self, frequency):
        self._frequency = frequency        # title word -> rows using it
        self._order = {}                   # accepted key -> position
        self._ids = defaultdict(dict)      # tender ID -> {(ref, issuer, year, accepted key)}
        self._scopes = defaultdict(dict)   # complete (ref, issuer, year) -> {accepted key}
        self._heads = {}                   # folded reference -> (mark, first accepted key)
        self._titles = defaultdict(list)   # (index, ..., word) -> [(title words, accepted key)]

    def _prefix(self, words):
        # Prefix filtering: under one fixed word order, two titles sharing two
        # thirds of their words share a word among these. Rare words go first.
        ordered = sorted(words, key=lambda word: (self._frequency[word], word))
        return ordered[:len(ordered) - (2 * len(ordered) + 2) // 3 + 1]

    def _join(self, key, mine, canonical):
        scope = mine["scope"]
        complete = None not in scope
        self._ids[mine["tender_id"]][(*scope, canonical)] = None
        if complete:
            self._scopes[scope][canonical] = None
        if key == canonical:
            self._order[key] = len(self._order)
            if mine["fold"]:
                # A shared folded reference is uncertain unless both rows have
                # a complete scope with the same reference and issuer. A later
                # row accepted with this folded reference has the same mark.
                mark = ("scope", *scope[:2]) if complete else ("partial", key)
                self._heads.setdefault(mine["fold"], (mark, key))
            entry = mine["words"], key
            for word in self._prefix(mine["words"]):
                self._titles["title", word].append(entry)
                if not scope[0]:
                    self._titles["bare", word].append(entry)
                elif complete:
                    self._titles["script", *scope[1:], word].append(entry)
                    if not mine["fold"].isascii():
                        self._titles["odd", *scope[1:], word].append(entry)

    def _alike(self, mine):
        """The first accepted row whose title shares two thirds of the words,
        compared only where a reference is missing on one side, or where either
        reference keeps a non-ASCII character within the same issuer and year."""
        ref, issuer, year = mine["scope"]
        groups = [("bare",) if ref else ("title",)]
        if ref and issuer and year:
            groups.append(("odd" if mine["fold"].isascii() else "script", issuer, year))
        found = {canonical for group in groups for word in self._prefix(mine["words"])
                 for words, canonical in self._titles.get((*group, word), ())
                 if _similar(mine["words"], words)}
        return sorted(found, key=self._order.get)[:1]

    def decide(self, key, facts):
        mine = _identity(facts)
        scope = mine["scope"]
        conflict, same = set(), set(self._scopes.get(scope, ()))
        for *theirs, canonical in self._ids.get(mine["tender_id"], ()):
            # The same tender ID is a copy unless a known reference, issuer or year differs.
            clash = any(None not in pair and pair[0] != pair[1] for pair in zip(scope, theirs))
            (conflict if clash else same).add(canonical)
        if conflict:
            return "unresolved", "identity_conflict", min(conflict, key=self._order.get)
        if len(same) > 1:
            return "unresolved", "ambiguous_match", min(same, key=self._order.get)
        if same:
            canonical, = same
            self._join(key, mine, canonical)
            return "duplicate", None, canonical
        mark, first = self._heads.get(mine["fold"], (None, None))
        own = ("scope", *scope[:2]) if None not in scope else None
        uncertain = [first] if first and mark != own else self._alike(mine)
        if uncertain:
            return "unresolved", "uncertain_match", uncertain[0]
        self._join(key, mine, key)
        return "accepted", None, None


@dataclass(frozen=True)
class Row:
    """One (page, fingerprint) row and its single disposition."""
    page: str
    fingerprint: str
    tender_id: str
    reference_number: str | None
    title: str
    issuer: str | None
    financial_year: str | None
    kind: str | None
    disposition: str
    reason: str | None
    of: tuple[str, str] | None   # the accepted row a duplicate or unresolved match points to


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
    read listed exactly the rows recorded for the page, otherwise "partial".
    A page is complete only with "rows" coverage and no unresolved or
    unclassified row."""
    page: str
    coverage: str
    counts: Tally
    complete: bool


@dataclass(frozen=True)
class Account:
    """Every row with its disposition, page counts, totals and a breakdown of
    (disposition, reason, rows) for each row set aside with a reason.

    omissions lists ledger references found in no row, or None without a
    ledger. References match after folding case, punctuation and digit
    script, so a ledger's nit-1/2026-27 is the row's NIT-1/2026-27 but not
    NIT-01/2026-27. Omissions are never rows. An account that does not reconcile to its
    rows cannot be constructed.
    """
    rows: tuple[Row, ...]
    pages: tuple[Page, ...]
    totals: Tally
    reasons: tuple[tuple[str, str, int], ...]
    omissions: tuple[str, ...] | None

    def __post_init__(self):
        by_page = defaultdict(list)
        for row in self.rows:
            by_page[row.page].append(row)
        names = [page.page for page in self.pages]
        printed = {_printed(row.reference_number) for row in self.rows if row.reference_number}
        require(self.totals == _tally(self.rows) and self.reasons == _reasons(self.rows)
                and len({(row.page, row.fingerprint) for row in self.rows}) == len(self.rows)
                and len(set(names)) == len(names) and by_page.keys() <= set(names)
                and all(page.counts == _tally(by_page[page.page]) and page.complete == (
                    page.coverage == "rows" and not page.counts.unresolved
                    and not page.counts.unclassified) for page in self.pages)
                and (self.omissions is None or not printed & set(map(_printed, self.omissions))),
                "Account does not reconcile to its rows")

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

    def account(self, ledger=None):
        """Give every recorded row exactly one disposition, count them and list
        the references of an independent ledger that appear in no row."""
        references = _ledger(ledger)
        clashes = Counter((page, facts["tender_id"]) for (page, _), facts in self._rows.items())
        matcher = _Matcher(Counter(word for facts in self._rows.values()
                                   for word in set(_words(facts["title"]))))
        result = []
        for (page, fingerprint), facts in self._rows.items():
            kind = self._kinds.get(fingerprint)
            if clashes[page, facts["tender_id"]] > 1:
                # A retry showed this tender with other content. Keep both versions.
                outcome = "unresolved", "conflicting_row", None
            elif kind in (None, "unknown_review"):
                outcome = "unclassified", kind or "awaiting_classification", None
            elif kind in EXCLUDED:
                outcome = "excluded", kind, None
            else:
                outcome = matcher.decide((page, fingerprint), facts)
            result.append(Row(page, fingerprint, **facts, kind=kind, disposition=outcome[0],
                              reason=outcome[1], of=outcome[2]))
        by_page = defaultdict(list)
        for row in result:
            by_page[row.page].append(row)
        pages = []
        for page, reads in self._reads.items():
            listed = frozenset(row.fingerprint for row in by_page[page])
            full = [fingerprints for coverage, fingerprints in reads if coverage == "rows"]
            coverage = "rows" if full and all(found == listed for found in full) else "partial"
            counts = _tally(by_page[page])
            pages.append(Page(page, coverage, counts, coverage == "rows" and not counts.unresolved
                              and not counts.unclassified))
        omissions = None
        if references is not None:
            printed = {_printed(row.reference_number) for row in result if row.reference_number}
            omissions = tuple(sorted(ref for ref in references if _printed(ref) not in printed))
        return Account(tuple(result), tuple(pages), _tally(result), _reasons(result), omissions)
