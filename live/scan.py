"""Plan and walk one listing scan within explicit boundaries (offline, injected fetch).

Anything uncertain becomes an explicit gap or deferral; a scan is complete only
after a verification pass has re-read every confirmed page and found it unchanged.

The record seal is an unkeyed checksum. It detects corruption and accidental edits,
not a forger with write access. Keyed sealing belongs to the persistence pocket.
Raw cursors live only in memory (the caller's `cursor_book`); records keep digests.

`complete` assumes the site serves one consistent listing. Re-reads that agree with the
walk prove the pages did not move, not that every replica agrees: a stale replica or a
link that skips a page cannot be detected here (a skipped-page link is only visible as
a row appearing in a later verify pass).
"""
import asyncio
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import json
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from frontier.model import identifier, micros, parse_time, stamp

IST = timezone(timedelta(hours=5, minutes=30))  # India observes no daylight saving
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
COVERAGE = ("rows", "empty_confirmed", "unknown")
MAX_ROWS = 1000
MAX_PAGES = 200  # absolute bound on pages walked in one run
MAX_RECORD_PAGES = 500  # total confirmed pages in one record, across every resume
MAX_OVERLAP = 20
# A moved boundary cannot be repaired by resuming; the scan must restart at the base.
RESTART = ("boundary_moved", "unrecovered_shift")
_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _./()\-]{0,127}")
_SESSION = {"jsessionid", "phpsessid", "aspnetsessionid", "sessionid", "sessid", "cfid", "cftoken"}


class ScanRefused(ValueError):
    """The request is refused outright; no state was changed."""


def refuse(test, message):
    if not test:
        raise ScanRefused(message)


def canonical(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    except (TypeError, ValueError):
        raise ScanRefused("Value is not canonical JSON") from None


def digest(value):
    return sha256(canonical(value).encode("ascii")).hexdigest()


def _guarded(function):
    """Malformed input must surface as ScanRefused, never as a stray built-in error."""
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except ScanRefused:
            raise
        except (KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError):
            raise ScanRefused("Malformed input") from None
    wrapper.__name__ = function.__name__
    wrapper.__doc__ = function.__doc__
    return wrapper


def _seq(value):
    refuse(isinstance(value, (list, tuple)), "Expected a list")
    return list(value)


def _day(value):
    refuse(isinstance(value, str) and _DAY.fullmatch(value), "Expected an IST calendar day")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ScanRefused("Expected an IST calendar day") from None


def _aware(value):
    refuse(isinstance(value, datetime) and value.utcoffset() is not None,
           "An aware instant is required")
    return value


def ist_day(instant):
    """The IST calendar day of an aware instant."""
    return _aware(instant).astimezone(IST).date().isoformat()


def _ident(value):
    try:
        return identifier(value)
    except ValueError:
        raise ScanRefused("Expected an opaque identifier") from None


def _utc(value):
    try:
        return stamp(parse_time(value))
    except ValueError:
        raise ScanRefused("Expected a UTC timestamp") from None


@_guarded
def _now_us(clock):
    refuse(callable(clock), "A clock is required")
    return micros(_aware(clock()))


def _now(clock):
    return stamp(_now_us(clock))


# ---- B03.01: frozen partitions -------------------------------------------------------

@_guarded
def freeze_plan(spec):
    """Freeze IST-day and category partitions; stratify offices and buyers by volume.

    Every declared office appears in each of its date and category groups, so an
    office with no observed invitations is still represented, in the pooled
    low-volume stratum, as is its buyer when the buyer is low-volume too. The plan
    binds partitions to one source, tenant, route and host and carries a validity
    range; it is hashed over its canonical JSON.
    """
    refuse(isinstance(spec, dict) and set(spec) == {
        "dates", "categories", "offices", "low_volume_max", "events", "source_key", "tenant",
        "route", "host", "valid_from", "valid_until"}, "Incorrect plan fields")
    dates = [_day(d) for d in _seq(spec["dates"])]
    refuse(dates and len(set(dates)) == len(dates), "Dates must be distinct and non-empty")
    categories = [_ident(c) for c in _seq(spec["categories"])]
    events = [_ident(e) for e in _seq(spec["events"])]
    refuse(categories and len(set(categories)) == len(categories), "Categories must be distinct")
    refuse(events and len(set(events)) == len(events), "Events must be distinct")
    low = spec["low_volume_max"]
    refuse(type(low) is int and low >= 0, "Invalid low-volume threshold")
    valid_from, valid_until = _utc(spec["valid_from"]), _utc(spec["valid_until"])
    refuse(parse_time(valid_from) < parse_time(valid_until), "Invalid validity range")
    offices = {}
    for entry in _seq(spec["offices"]):
        refuse(isinstance(entry, dict) and {"office", "buyer", "observed"} <= set(entry)
               <= {"office", "buyer", "observed", "categories"}, "Incorrect office fields")
        office = _ident(entry["office"])
        refuse(office not in offices, "Duplicate office")
        refuse(type(entry["observed"]) is int and entry["observed"] >= 0, "Invalid observed volume")
        own = [_ident(c) for c in _seq(entry.get("categories", categories))]
        refuse(own and set(own) <= set(categories), "Office category outside the plan")
        offices[office] = dict(buyer=_ident(entry["buyer"]), observed=entry["observed"],
                               categories=sorted(set(own)))
    refuse(offices, "A plan needs offices")
    buyers = {}
    for v in offices.values():
        buyers[v["buyer"]] = buyers.get(v["buyer"], 0) + v["observed"]
    groups = []
    for day in sorted(dates):
        start = datetime.combine(day, time(0), IST)
        for category in sorted(categories):
            members = {o: v for o, v in offices.items() if category in v["categories"]}
            present = sorted({v["buyer"] for v in members.values()})
            begin, end = stamp(micros(start)), stamp(micros(start + timedelta(days=1)))
            groups.append(dict(
                group=f"{day.isoformat()}/{category}", date=day.isoformat(), category=category,
                start_utc=begin, end_utc=end, window_id=f"{begin}/{end}",
                named=sorted(o for o, v in members.items() if v["observed"] > low),
                pooled=sorted(o for o, v in members.items() if v["observed"] <= low),
                named_buyers=[b for b in present if buyers[b] > low],
                pooled_buyers=[b for b in present if buyers[b] <= low]))
    body = dict(version=2, tz="Asia/Kolkata", events=sorted(events), low_volume_max=low,
                source_key=_ident(spec["source_key"]), tenant=_ident(spec["tenant"]),
                route=_ident(spec["route"]), host=_ident(spec["host"]),
                valid_from=valid_from, valid_until=valid_until,
                offices={o: offices[o] for o in sorted(offices)},
                buyers={b: buyers[b] for b in sorted(buyers)}, groups=groups)
    return dict(body, sha256=digest(body))


@_guarded
def check_plan(plan, expected):
    """Refuse a plan that changed after freezing or differs from the expected hash."""
    refuse(isinstance(expected, str) and len(expected) == 64, "An expected plan hash is required")
    refuse(isinstance(plan, dict) and isinstance(plan.get("sha256"), str), "Missing plan hash")
    body = {k: v for k, v in plan.items() if k != "sha256"}
    refuse(digest(body) == plan["sha256"], "Plan changed after freezing")
    refuse(plan["sha256"] == expected, "Plan differs from the frozen plan")
    return plan


@_guarded
def locate(plan, expected_plan, instant, category, office):
    """The predetermined group of an instant, category and office, or a refusal."""
    check_plan(plan, expected_plan)
    day = ist_day(instant)
    found = [g for g in plan["groups"] if g["date"] == day and g["category"] == category
             and office in g["named"] + g["pooled"]]
    refuse(len(found) == 1, "No predetermined group")
    return found[0]["group"]


# ---- cursors ------------------------------------------------------------------------

def _is_session(name):
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    return key in _SESSION or key.startswith("aspsessionid")


def normalise_cursor(raw):
    """Drop session parameters and sort the query so cosmetic variants compare equal."""
    refuse(isinstance(raw, str) and 0 < len(raw) <= 2048, "Invalid cursor")
    try:
        parts = urlsplit(raw)
        pairs = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                 if not _is_session(k)]
    except ValueError:
        raise ScanRefused("Invalid cursor") from None
    path = re.sub(r";jsessionid=[^;/?#]*", "", parts.path, flags=re.I)
    pairs.sort(key=lambda pair: pair[0])  # stable: equal names keep their order
    return urlunsplit((parts.scheme, parts.netloc, path, urlencode(pairs), parts.fragment))


def cursor_digest(raw):
    return sha256(normalise_cursor(raw).encode("utf-8")).hexdigest()


# ---- B03.02: pages and boundaries ---------------------------------------------------

@dataclass(frozen=True)
class Row:
    tender_id: object = None
    reference_number: object = None


@dataclass(frozen=True)
class PageView:
    """One fetched listing page, shaped like the B02-3 listing Outcome plus its next cursor."""
    page: int
    rows: tuple
    coverage: str
    source_key: str
    tenant: str
    route: str
    body_sha256: str
    next_cursor: object = None
    reason: object = None

    @property
    def refs(self):
        return tuple(row_key(r) for r in self.rows)


def row_key(row):
    """tender_id, falling back to ("ref", reference_number) only when tender_id is None."""
    return row.tender_id if row.tender_id is not None else "ref:" + row.reference_number


def _good(value):
    return isinstance(value, str) and bool(_REF.fullmatch(value))


def malformed(view):
    """Why a view cannot be trusted as a confirmed page, or None."""
    try:
        if not isinstance(view, PageView) or type(view.page) is not int or view.page < 1:
            return "malformed_page"
        if view.coverage not in COVERAGE or not isinstance(view.rows, tuple):
            return "malformed_page"
        if view.next_cursor is not None and not (isinstance(view.next_cursor, str)
                                                 and 0 < len(view.next_cursor) <= 2048):
            return "malformed_page"
        if view.coverage == "unknown":
            return "unknown" + (":" + view.reason if _good(view.reason) else "")
        if not all(_good(getattr(view, f)) for f in ("source_key", "tenant", "route")):
            return "malformed_page"
        if not (isinstance(view.body_sha256, str) and len(view.body_sha256) == 64):
            return "malformed_page"
        if len(view.rows) > MAX_ROWS:
            return "page_too_large"
        if (view.coverage == "empty_confirmed") != (not view.rows):
            return "malformed_page"
        for row in view.rows:
            if not isinstance(row, Row):
                return "malformed_page"
            for value in (row.tender_id, row.reference_number):
                if value is not None and not _good(value):
                    return "malformed_page"
            if row.tender_id is None and row.reference_number is None:
                return "malformed_page"
        if len(set(view.refs)) != len(view.rows):
            return "malformed_page"
    except Exception:
        return "malformed_page"
    return None


def page_view_from_outcome(outcome, page_number, next_cursor):
    """Adapt a B02-3 listing Outcome (mapping or object) and a separate next cursor."""
    def get(name):
        return outcome.get(name) if isinstance(outcome, dict) else getattr(outcome, name, None)
    try:
        rows = tuple(Row(r.get("tender_id"), r.get("reference_number")) if isinstance(r, dict)
                     else Row(getattr(r, "tender_id", None), getattr(r, "reference_number", None))
                     for r in (get("rows") or ()))
    except TypeError:
        raise ScanRefused("Malformed outcome rows") from None
    return PageView(page_number, rows, get("coverage"), get("source_key"), get("tenant"),
                    get("route"), get("body_sha256"), next_cursor, get("reason"))


def fingerprint(refs):
    return digest(list(refs))


def boundary(view):
    """First and last visible references of a page, or None if it is not a confirmed page."""
    if malformed(view):
        return None
    refs = view.refs
    return dict(page=view.page, first=refs[0] if refs else None,
                last=refs[-1] if refs else None, count=len(refs))


def compare_boundary(saved, view):
    """Flag possible movement across the saved page boundary.

    An unproven or malformed re-read is never treated as unchanged.
    """
    now = boundary(view)
    if now is None:
        return dict(flags=["boundary_unproven"], possible_movement=True)
    flags = []
    if now["page"] != saved["page"]:
        flags.append("page_changed")
    if now["first"] != saved["first"]:
        flags.append("first_changed")
    if now["last"] != saved["last"]:
        flags.append("last_changed")
    return dict(flags=flags, possible_movement=bool(flags))


# ---- records ------------------------------------------------------------------------

class HostBudget:
    """Requests one host may still receive. Shared by every scan of that host."""

    def __init__(self, host, limit, spent=0):
        refuse(isinstance(host, str) and host and type(limit) is int and limit >= 0
               and type(spent) is int and 0 <= spent <= limit, "Invalid host budget")
        self.host, self.limit, self.spent = host, limit, spent

    def take(self, host):
        if host != self.host or self.spent >= self.limit:
            return False
        self.spent += 1
        return True


RECORD_KEYS = {"version", "plan_sha256", "window_id", "group", "office", "buyer", "event",
               "source_key", "tenant", "route", "start_cursor_sha256", "started_at",
               "updated_at", "requests", "pages", "refs", "overlap", "inserted", "deferred",
               "gaps", "flags", "new_refs", "resumes", "terminal", "complete", "sha256"}
PAGE_KEYS = {"page", "cursor_sha256", "next_sha256", "first", "last", "count", "fingerprint",
             "body_sha256", "rows"}
_HEX = re.compile(r"[0-9a-f]{64}")


def _seal(record):
    body = {k: v for k, v in record.items() if k != "sha256"}
    return dict(body, sha256=digest(body))


def _strings(values):
    return isinstance(values, list) and all(isinstance(v, str) for v in values)


@_guarded
def verify_record(record):
    """Refuse a record that is corrupt, malformed or internally inconsistent."""
    refuse(isinstance(record, dict) and set(record) == RECORD_KEYS, "Incorrect record fields")
    refuse(isinstance(record["sha256"], str) and digest(
        {k: v for k, v in record.items() if k != "sha256"}) == record["sha256"],
        "Scan record changed after sealing")
    refuse(record["version"] == 2, "Unknown record version")
    for name in ("plan_sha256", "window_id", "group", "office", "buyer", "event", "source_key",
                 "tenant", "route", "started_at", "updated_at"):
        refuse(isinstance(record[name], str), "Incorrect record fields")
    refuse(isinstance(record["start_cursor_sha256"], str)
           and _HEX.fullmatch(record["start_cursor_sha256"]), "Incorrect record fields")
    for name in ("requests", "resumes"):
        refuse(type(record[name]) is int and record[name] >= 0, "Incorrect record fields")
    refuse(isinstance(record["terminal"], bool) and isinstance(record["complete"], bool),
           "Incorrect record fields")
    for name in ("refs", "overlap", "inserted", "new_refs", "flags"):
        refuse(_strings(record[name]), "Incorrect record fields")
    refs = set(record["refs"])
    refuse(len(refs) == len(record["refs"]), "Duplicate references")
    refuse(all(set(record[n]) <= refs for n in ("overlap", "inserted", "new_refs")),
           "Unknown references")
    refuse(isinstance(record["pages"], list), "Incorrect page entries")
    for index, page in enumerate(record["pages"], 1):
        refuse(isinstance(page, dict) and set(page) == PAGE_KEYS, "Incorrect page entries")
        refuse(page["page"] == index and type(page["page"]) is int, "Incorrect page entries")
        refuse(isinstance(page["cursor_sha256"], str) and _HEX.fullmatch(page["cursor_sha256"])
               and (page["next_sha256"] is None or (isinstance(page["next_sha256"], str)
                                                    and _HEX.fullmatch(page["next_sha256"]))),
               "Incorrect page entries")
        rows = page["rows"]
        refuse(_strings(rows) and len(set(rows)) == len(rows) and set(rows) <= refs
               and page["count"] == len(rows) and type(page["count"]) is int
               and page["first"] == (rows[0] if rows else None)
               and page["last"] == (rows[-1] if rows else None)
               and page["fingerprint"] == fingerprint(rows) and isinstance(page["body_sha256"], str),
               "Incorrect page entries")
    for name, keys in (("gaps", {"page", "cursor_sha256", "reason"}),
                       ("deferred", {"page", "cursor_sha256", "reason", "stage"})):
        refuse(isinstance(record[name], list), "Incorrect gap entries")
        for entry in record[name]:
            refuse(isinstance(entry, dict) and set(entry) == keys and type(entry["page"]) is int
                   and isinstance(entry["reason"], str)
                   and (entry["cursor_sha256"] is None or isinstance(entry["cursor_sha256"], str)),
                   "Incorrect gap entries")
    return record


def persist(store, record):
    """Write a sealed record once. Returns True only for a first write.

    An existing entry must hold identical bytes; anything else, a partial write
    included, is refused rather than overwritten or trusted.
    """
    key = verify_record(record)["sha256"]
    text = canonical(record)
    if key in store:
        refuse(store[key] == text, "stored record differs")
        return False
    store[key] = text
    return True


def _gap(record, page, sha, reason):
    gap = dict(page=page, cursor_sha256=sha, reason=reason)
    if gap not in record["gaps"]:
        record["gaps"].append(gap)


def _defer(record, page, sha, reason, stage):
    entry = dict(page=page, cursor_sha256=sha, reason=reason, stage=stage)
    if entry not in record["deferred"]:
        record["deferred"].append(entry)
    _gap(record, page, sha, "deferred_verify" if stage == "verify" else "deferred_" + reason)


def _flag(record, kind, page):
    flag = f"{kind}@{page}"
    if flag not in record["flags"]:
        record["flags"].append(flag)


class _Run:
    """In-memory state of one pass: fetcher, budget and raw cursors. Never persisted."""

    def __init__(self, plan, fetch_page, budget, cursor_book, overlap, max_pages):
        self.fetch, self.budget, self.book = fetch_page, budget, cursor_book
        self.host, self.binding = plan["host"], (plan["source_key"], plan["tenant"], plan["route"])
        self.overlap, self.max_pages = overlap, max_pages
        self.attempts, self.exhausted = {}, False
        self.shift = self.recovered = 0

    def cursor(self, sha):
        """The raw cursor for a digest, only if it still hashes to that digest."""
        raw = self.book.get(sha)
        try:
            return raw if raw is not None and cursor_digest(raw) == sha else None
        except ScanRefused:
            return None

    def remember(self, raw):
        if raw is None:
            return None
        sha = cursor_digest(raw)
        self.book.setdefault(sha, raw)
        return sha


async def _fetch(run, record, cursor, number, purpose, prefix, stage):
    """One budgeted request. A page that cannot be trusted becomes a gap and returns None."""
    sha = cursor_digest(cursor)
    if not run.budget.take(run.host):
        run.exhausted = True
        _defer(record, number, sha, "host_budget", stage)
        return None
    record["requests"] += 1
    attempt = run.attempts[(purpose, sha)] = run.attempts.get((purpose, sha), 0) + 1
    try:
        view = await run.fetch(cursor, purpose, attempt)
    except Exception as error:
        _gap(record, number, sha, prefix + "fetch_failed:" + type(error).__name__)
        return None
    bad = malformed(view)
    if bad:
        _gap(record, number, sha, prefix + bad)
        return None
    if (view.source_key, view.tenant, view.route) != run.binding:
        _gap(record, number, sha, prefix + "binding_mismatch")
        return None
    if view.page != number:
        _gap(record, number, sha, prefix + "page_discontinuity")
        return None
    return view


def _entry(run, cursor_sha, view):
    refs = view.refs
    return dict(page=view.page, cursor_sha256=cursor_sha, next_sha256=run.remember(view.next_cursor),
                first=refs[0] if refs else None, last=refs[-1] if refs else None,
                count=len(refs), fingerprint=fingerprint(refs), body_sha256=view.body_sha256,
                rows=list(refs))


async def _walk(run, record, cursor, number, tails):
    """Confirm pages from `cursor`; stop at the first doubt. True when the last page is reached.

    `tails` holds the candidate previous-page row lists a repeated head may come from.
    """
    seen = set(record["refs"])
    visited = {p["cursor_sha256"] for p in record["pages"]}
    prints = {p["fingerprint"] for p in record["pages"]}
    walked = 0
    while cursor is not None:
        sha = cursor_digest(cursor)
        # A cursor already confirmed (a self-loop or a cosmetic variant included) can
        # never reach new rows.
        if sha in visited:
            _gap(record, number, sha, "loop_detected")
            return False
        if len(record["pages"]) >= MAX_RECORD_PAGES:
            _defer(record, number, sha, "record_page_cap", "walk")
            return False
        if walked >= run.max_pages:
            _defer(record, number, sha, "page_limit", "walk")
            return False
        walked += 1
        view = await _fetch(run, record, cursor, number, "walk", "", "walk")
        if view is None:
            return False
        refs = view.refs
        if fingerprint(refs) in prints:
            _gap(record, number, sha, "repeated_page")
            return False
        lead = 0
        while lead < len(refs) and refs[lead] in seen:
            lead += 1
        # A repeated head must be the previous page's tail, within the window; any
        # other repeat means the boundary moved.
        if (lead > run.overlap or any(r in seen for r in refs[lead:])
                or (lead and not any(lead <= len(t) and refs[:lead] == t[-lead:] for t in tails))):
            _gap(record, number, sha, "boundary_moved")
            return False
        if lead == len(refs) and view.next_cursor is not None:
            _gap(record, number, sha, "no_new_rows")
            return False
        for ref in refs[:lead]:
            if ref not in record["overlap"]:
                record["overlap"].append(ref)
        record["refs"].extend(refs[lead:])
        seen.update(refs[lead:])
        run.shift += lead
        record["pages"].append(_entry(run, sha, view))
        visited.add(sha)
        prints.add(fingerprint(refs))
        tails = [refs]
        cursor = view.next_cursor
        number += 1
    return True


async def _verify(run, record):
    """Re-read every confirmed page in order; any difference is a gap, never silent success."""
    seen = set(record["refs"])
    for index, saved in enumerate(record["pages"]):
        cursor = run.cursor(saved["cursor_sha256"])
        if cursor is None:
            _gap(record, saved["page"], saved["cursor_sha256"], "verify_failed:cursor_unavailable")
            continue
        view = await _fetch(run, record, cursor, saved["page"],
                            "head" if index == 0 else "verify", "verify_failed:", "verify")
        if view is None:
            if run.exhausted:
                return
            continue
        found = [r for r in view.refs if r not in seen]
        seen.update(found)
        record["inserted"].extend(found)
        record["refs"].extend(found)
        run.recovered += len(found)
        if index == 0:
            for flag in compare_boundary(saved, view)["flags"]:
                _flag(record, "head_" + flag, saved["page"])
        now = _entry(run, saved["cursor_sha256"], view)
        if any(now[k] != saved[k] for k in ("first", "last", "count", "fingerprint")):
            _gap(record, saved["page"], saved["cursor_sha256"], "boundary_moved")
        if (now["next_sha256"] is None) != (saved["next_sha256"] is None):
            # The listing grew or shrank past this page; the new tail was never read.
            _gap(record, saved["page"], saved["cursor_sha256"], "next_link_changed")
    # Rows repeated at a page head mean an insertion before that page; the re-reads must
    # have recovered at least as many rows, or something moved unseen.
    if run.shift > run.recovered:
        last = record["pages"][-1]
        _gap(record, last["page"], last["cursor_sha256"], "unrecovered_shift")


def _finish(record, terminal, clock):
    record["terminal"] = terminal
    record["complete"] = bool(terminal and not record["gaps"] and not record["deferred"]
                              and not record["flags"])
    record["updated_at"] = _now(clock)
    return _seal(record)


@_guarded
def _prepare(plan, expected_plan, group, office, event, budget, clock, overlap, max_pages,
             fetch_page, cursor_book):
    check_plan(plan, expected_plan)
    refuse(callable(getattr(budget, "take", None)), "A host budget is required")
    refuse(type(overlap) is int and 0 <= overlap <= MAX_OVERLAP, "Invalid overlap window")
    refuse(type(max_pages) is int and 1 <= max_pages <= MAX_PAGES, "Invalid page bound")
    found = [g for g in plan["groups"] if g["group"] == group]
    refuse(len(found) == 1 and office in found[0]["named"] + found[0]["pooled"],
           "Scope is outside the frozen plan")
    refuse(event in plan["events"], "Event is outside the frozen plan")
    now = _now_us(clock)
    refuse(parse_time(plan["valid_from"]) <= now < parse_time(plan["valid_until"]),
           "Plan is outside its validity range")
    refuse(isinstance(cursor_book, dict) and callable(fetch_page), "Invalid scan inputs")
    return found[0]


async def scan(plan, expected_plan, group, office, event, start_cursor, fetch_page, budget, clock,
               overlap=3, max_pages=50, cursor_book=None):
    """Walk one frozen group for one office and event, then verify every confirmed page.

    `fetch_page(cursor, purpose, attempt)` is awaited with purpose walk, head or verify.
    Raw cursors are stored only in `cursor_book` (caller-owned memory).
    """
    book = {} if cursor_book is None else cursor_book
    row = _prepare(plan, expected_plan, group, office, event, budget, clock, overlap, max_pages,
                   fetch_page, book)
    refuse(isinstance(start_cursor, str) and start_cursor, "A start cursor is required")
    run = _Run(plan, fetch_page, budget, book, overlap, max_pages)
    start = run.remember(start_cursor)
    record = dict(version=2, plan_sha256=plan["sha256"], window_id=row["window_id"], group=group,
                  office=office, buyer=plan["offices"][office]["buyer"], event=event,
                  source_key=plan["source_key"], tenant=plan["tenant"], route=plan["route"],
                  start_cursor_sha256=start, started_at=_now(clock), updated_at=None,
                  requests=0, pages=[], refs=[], overlap=[], inserted=[], deferred=[], gaps=[],
                  flags=[], new_refs=[], resumes=0, terminal=False, complete=False)
    terminal = await _walk(run, record, start_cursor, 1, [])
    if terminal:
        await _verify(run, record)
    record["new_refs"] = list(record["refs"])
    return _finish(record, terminal, clock)


@_guarded
def _prepare_resume(plan, expected_plan, previous, fetch_page, budget, clock, overlap, max_pages,
                    book):
    """Every refusal happens here, before any budget is spent or request made."""
    verify_record(previous)
    row = _prepare(plan, expected_plan, previous["group"], previous["office"], previous["event"],
                   budget, clock, overlap, max_pages, fetch_page, book)
    refuse(previous["plan_sha256"] == plan["sha256"], "Record belongs to a different plan")
    refuse((previous["window_id"], previous["source_key"], previous["tenant"], previous["route"],
            previous["buyer"]) == (row["window_id"], plan["source_key"], plan["tenant"],
                                   plan["route"], plan["offices"][previous["office"]]["buyer"]),
           "Record does not match the plan scope")


async def resume(plan, expected_plan, previous, fetch_page, budget, clock, overlap=3,
                 max_pages=50, cursor_book=None):
    """Re-read the last confirmed page, recover inserted records, continue, then verify.

    `new_refs` lists only references absent from the previous record. When the re-read
    cannot be trusted the confirmed state is returned unchanged plus a gap. A record
    whose boundary moved must be restarted at the base, not resumed.
    """
    book = {} if cursor_book is None else cursor_book
    _prepare_resume(plan, expected_plan, previous, fetch_page, budget, clock, overlap, max_pages,
                    book)
    record = deepcopy({k: v for k, v in previous.items() if k != "sha256"})
    if any(g["reason"] in RESTART for g in record["gaps"]):
        _gap(record, record["pages"][-1]["page"] if record["pages"] else 1, None,
             "restart_required")
        record["new_refs"] = []
        return _finish(record, previous["terminal"], clock)
    run = _Run(plan, fetch_page, budget, book, overlap, max_pages)
    record["resumes"] += 1
    record["new_refs"] = []
    if not record["pages"]:
        start = run.cursor(record["start_cursor_sha256"])
        if start is None:
            _gap(record, 1, record["start_cursor_sha256"], "resume_cursor_unavailable")
            return _finish(record, previous["terminal"], clock)
        record["gaps"], record["deferred"], record["flags"] = [], [], []
        terminal = await _walk(run, record, start, 1, [])
    else:
        last = record["pages"][-1]
        cursor = run.cursor(last["cursor_sha256"])
        if cursor is None:
            _gap(record, last["page"], last["cursor_sha256"], "resume_cursor_unavailable")
            return _finish(record, previous["terminal"], clock)
        view = await _fetch(run, record, cursor, last["page"], "resume", "resume_", "resume")
        if view is None:
            return _finish(record, previous["terminal"], clock)
        record["gaps"], record["deferred"], record["flags"] = [], [], []
        for flag in compare_boundary(last, view)["flags"]:
            _flag(record, "resume_" + flag, last["page"])
        seen = set(record["refs"])
        found = [r for r in view.refs if r not in seen]
        # Rows confirmed on the old version of this page may now head the next page.
        old = tuple(last["rows"])
        record["inserted"].extend(found)
        record["refs"].extend(found)
        run.recovered += len(found)
        last.update(_entry(run, last["cursor_sha256"], view))
        terminal = await _walk(run, record, view.next_cursor, last["page"] + 1, [view.refs, old])
    if terminal:
        await _verify(run, record)
    old = set(previous["refs"])
    record["new_refs"] = [r for r in record["refs"] if r not in old]
    return _finish(record, terminal, clock)


def scan_sync(*args, **kwargs):
    """Thin wrapper for tests and offline use."""
    return asyncio.run(scan(*args, **kwargs))


def resume_sync(*args, **kwargs):
    return asyncio.run(resume(*args, **kwargs))
