"""Plan and walk one listing scan within explicit boundaries (offline, injected fetch)."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import json
import re

from frontier.model import identifier, micros, stamp
from policy.model import require

IST = timezone(timedelta(hours=5, minutes=30))  # India observes no daylight saving
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class ScanRefused(ValueError):
    """The request is refused outright; no state was changed."""


def refuse(test, message):
    if not test:
        raise ScanRefused(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value):
    return sha256(canonical(value).encode("ascii")).hexdigest()


def _day(value):
    refuse(isinstance(value, str) and _DAY.fullmatch(value), "Expected an IST calendar day")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ScanRefused("Expected an IST calendar day") from None


def ist_day(instant):
    """The IST calendar day of an aware instant."""
    require(isinstance(instant, datetime) and instant.utcoffset() is not None,
            "An aware instant is required")
    return instant.astimezone(IST).date().isoformat()


def _ident(value):
    try:
        return identifier(value)
    except ValueError:
        raise ScanRefused("Expected an opaque identifier") from None


def freeze_plan(spec):
    """Freeze IST-day and category partitions; stratify offices by observed volume.

    Every declared office appears in each of its date and category groups, so an
    office with no observed invitations is still represented, in the pooled
    low-volume stratum. The plan is hashed over its canonical JSON.
    """
    refuse(isinstance(spec, dict) and set(spec) == {"dates", "categories", "offices",
           "low_volume_max", "events"}, "Incorrect plan fields")
    dates = [_day(d) for d in spec["dates"]]
    refuse(dates and len(set(dates)) == len(dates), "Dates must be distinct and non-empty")
    categories = [_ident(c) for c in spec["categories"]]
    events = [_ident(e) for e in spec["events"]]
    refuse(categories and len(set(categories)) == len(categories), "Categories must be distinct")
    refuse(events and len(set(events)) == len(events), "Events must be distinct")
    low = spec["low_volume_max"]
    refuse(type(low) is int and low >= 0, "Invalid low-volume threshold")
    offices = {}
    for entry in spec["offices"]:
        refuse(isinstance(entry, dict) and {"office", "buyer", "observed"} <= set(entry)
               <= {"office", "buyer", "observed", "categories"}, "Incorrect office fields")
        office = _ident(entry["office"])
        refuse(office not in offices, "Duplicate office")
        refuse(type(entry["observed"]) is int and entry["observed"] >= 0, "Invalid observed volume")
        own = [_ident(c) for c in entry.get("categories", categories)]
        refuse(own and set(own) <= set(categories), "Office category outside the plan")
        offices[office] = dict(buyer=_ident(entry["buyer"]), observed=entry["observed"],
                               categories=sorted(set(own)))
    refuse(offices, "A plan needs offices")
    groups = []
    for day in sorted(dates):
        start = datetime.combine(day, time(0), IST)
        for category in sorted(categories):
            members = {o: v for o, v in offices.items() if category in v["categories"]}
            groups.append(dict(
                group=f"{day.isoformat()}/{category}", date=day.isoformat(), category=category,
                start_utc=stamp(micros(start)), end_utc=stamp(micros(start + timedelta(days=1))),
                named=sorted(o for o, v in members.items() if v["observed"] > low),
                pooled=sorted(o for o, v in members.items() if v["observed"] <= low)))
    body = dict(version=1, tz="Asia/Kolkata", events=sorted(events), low_volume_max=low,
                offices={o: offices[o] for o in sorted(offices)}, groups=groups)
    return dict(body, sha256=digest(body))


def check_plan(plan, expected=None):
    """Refuse a plan whose content no longer matches its frozen hash."""
    refuse(isinstance(plan, dict) and isinstance(plan.get("sha256"), str), "Missing plan hash")
    body = {k: v for k, v in plan.items() if k != "sha256"}
    refuse(digest(body) == plan["sha256"], "Plan changed after freezing")
    refuse(expected is None or plan["sha256"] == expected, "Plan differs from the frozen plan")
    return plan


def locate(plan, instant, category, office):
    """The predetermined group of an instant, category and office, or a refusal."""
    check_plan(plan)
    day = ist_day(instant)
    found = [g for g in plan["groups"] if g["date"] == day and g["category"] == category
             and office in g["named"] + g["pooled"]]
    refuse(len(found) == 1, "No predetermined group")
    return found[0]["group"]


COVERAGE = ("rows", "empty_unproven", "unknown")
_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _./()\-]{0,127}")


@dataclass(frozen=True)
class PageView:
    """One fetched listing page: ordered references, next cursor and coverage."""
    page: int
    refs: tuple
    next_cursor: object
    coverage: str


def malformed(view):
    """Why a view cannot be trusted as a confirmed page, or None."""
    if not isinstance(view, PageView) or type(view.page) is not int or view.page < 1:
        return "malformed_page"
    if view.coverage not in COVERAGE:
        return "malformed_page"
    if view.next_cursor is not None and not (isinstance(view.next_cursor, str)
                                             and 0 < len(view.next_cursor) <= 2048):
        return "malformed_page"
    if view.coverage != "rows":
        return view.coverage
    refs = view.refs
    if not isinstance(refs, tuple) or not refs or len(set(refs)) != len(refs):
        return "malformed_page"
    if not all(isinstance(r, str) and _REF.fullmatch(r) for r in refs):
        return "malformed_page"
    return None


def boundary(view):
    """First and last visible references of a page, or None if it shows no proven rows."""
    if malformed(view):
        return None
    return dict(page=view.page, first=view.refs[0], last=view.refs[-1], count=len(view.refs))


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


MAX_PAGES = 200  # absolute bound on pages walked in one run
MAX_OVERLAP = 20


class HostBudget:
    """Requests one host may still receive. Shared by every scan of that host."""

    def __init__(self, host, limit, spent=0):
        refuse(isinstance(host, str) and host and type(limit) is int and limit >= 0
               and type(spent) is int and 0 <= spent <= limit, "Invalid host budget")
        self.host, self.limit, self.spent = host, limit, spent

    def take(self):
        if self.spent >= self.limit:
            return False
        self.spent += 1
        return True


def _seal(record):
    body = {k: v for k, v in record.items() if k != "sha256"}
    return dict(body, sha256=digest(body))


def verify_record(record):
    refuse(isinstance(record, dict) and isinstance(record.get("sha256"), str)
           and digest({k: v for k, v in record.items() if k != "sha256"}) == record["sha256"],
           "Scan record changed after sealing")
    return record


def _now(clock):
    return stamp(micros(clock()))


def _gap(record, page, cursor, reason):
    record["gaps"].append(dict(page=page, cursor=cursor, reason=reason))


def _defer(record, page, cursor, reason):
    record["deferred"].append(dict(page=page, cursor=cursor, reason=reason))
    _gap(record, page, cursor, "deferred_" + reason)


def _walk(record, cursor, number, fetch_page, budget, overlap, max_pages):
    """Confirm pages from `cursor`; stop at the first doubt. True when the last page is reached."""
    seen = set(record["refs"])
    visited = {p["cursor"] for p in record["pages"]}
    walked = 0
    while cursor is not None:
        # A cursor already confirmed (a self-loop included) can never reach new rows.
        if cursor in visited:
            _gap(record, number, cursor, "loop_detected")
            return False
        if walked >= max_pages:
            _defer(record, number, cursor, "page_limit")
            return False
        if not budget.take():
            _defer(record, number, cursor, "host_budget")
            return False
        walked += 1
        record["requests"] += 1
        try:
            view = fetch_page(cursor)
        except Exception as error:
            _gap(record, number, cursor, "fetch_failed:" + type(error).__name__)
            return False
        bad = malformed(view)
        if bad:
            _gap(record, number, cursor, bad)
            return False
        if view.page != number:
            _gap(record, number, cursor, "page_discontinuity")
            return False
        lead = 0
        while lead < len(view.refs) and view.refs[lead] in seen:
            lead += 1
        # A repeat anywhere but the head, or beyond the window, means the boundary moved.
        if lead > overlap or any(r in seen for r in view.refs[lead:]):
            _gap(record, number, cursor, "boundary_moved")
            return False
        for ref in view.refs[:lead]:
            if ref not in record["overlap"]:
                record["overlap"].append(ref)
        fresh = view.refs[lead:]
        record["refs"].extend(fresh)
        seen.update(fresh)
        record["pages"].append(dict(cursor=cursor, next=view.next_cursor, **boundary(view)))
        visited.add(cursor)
        cursor, number = view.next_cursor, number + 1
    return True


def _reconcile_head(record, fetch_page, budget):
    """Re-read the first page once: records inserted during the walk surface here."""
    head = record["pages"][0]
    if not budget.take():
        _defer(record, head["page"], head["cursor"], "host_budget")
        return
    record["requests"] += 1
    try:
        view = fetch_page(head["cursor"])
    except Exception as error:
        _gap(record, head["page"], head["cursor"], "head_fetch_failed:" + type(error).__name__)
        return
    result = compare_boundary(head, view)
    if boundary(view) is None:
        _gap(record, head["page"], head["cursor"], "head_unproven")
        return
    record["flags"].extend("head_" + f for f in result["flags"])
    seen = set(record["refs"])
    found = [r for r in view.refs if r not in seen]
    record["inserted"].extend(found)
    record["refs"].extend(found)
    record["head_reconciled"] = True


def _finish(record, terminal, clock):
    record["terminal"] = terminal
    record["complete"] = bool(terminal and not record["gaps"] and not record["deferred"]
                              and record["head_reconciled"])
    record["updated_at"] = _now(clock)
    return _seal(record)


def _scope(plan, group, office, event, overlap, max_pages, budget):
    refuse(isinstance(budget, HostBudget), "A host budget is required")
    refuse(type(overlap) is int and 0 <= overlap <= MAX_OVERLAP, "Invalid overlap window")
    refuse(type(max_pages) is int and 1 <= max_pages <= MAX_PAGES, "Invalid page bound")
    found = [g for g in plan["groups"] if g["group"] == group]
    refuse(len(found) == 1 and office in found[0]["named"] + found[0]["pooled"],
           "Scope is outside the frozen plan")
    refuse(event in plan["events"], "Event is outside the frozen plan")


def scan(plan, expected_plan, group, office, event, start_cursor, fetch_page, budget, clock,
         overlap=3, max_pages=50):
    """Walk one frozen group for one office and event; record confirmed pages and every doubt."""
    check_plan(plan, expected_plan)
    _scope(plan, group, office, event, overlap, max_pages, budget)
    refuse(isinstance(start_cursor, str) and start_cursor, "A start cursor is required")
    record = dict(version=1, plan_sha256=plan["sha256"], group=group, office=office,
                  buyer=plan["offices"][office]["buyer"], event=event, start_cursor=start_cursor,
                  started_at=_now(clock), requests=0, pages=[], refs=[], overlap=[], inserted=[],
                  deferred=[], gaps=[], flags=[], head_reconciled=False, new_refs=[], resumes=0)
    terminal = _walk(record, start_cursor, 1, fetch_page, budget, overlap, max_pages)
    if terminal:
        _reconcile_head(record, fetch_page, budget)
    record["new_refs"] = list(record["refs"])
    return _finish(record, terminal, clock)


def persist(store, record):
    """Write a sealed record once. Returns True only for a first write."""
    key = verify_record(record)["sha256"]
    if key in store:
        return False
    store[key] = canonical(record)
    return True


def resume(plan, expected_plan, previous, fetch_page, budget, clock, overlap=3, max_pages=50):
    """Re-read the last confirmed page, recover inserted records, then continue the walk.

    `new_refs` lists only references absent from the previous record. When the
    re-read cannot be trusted the confirmed state is returned unchanged plus a gap.
    """
    check_plan(plan, expected_plan)
    verify_record(previous)
    refuse(previous["plan_sha256"] == plan["sha256"], "Record belongs to a different plan")
    _scope(plan, previous["group"], previous["office"], previous["event"], overlap, max_pages, budget)
    record = deepcopy({k: v for k, v in previous.items() if k != "sha256"})
    record["resumes"] += 1
    record["new_refs"] = []
    if not record["pages"]:
        record["gaps"], record["deferred"] = [], []
        terminal = _walk(record, record["start_cursor"], 1, fetch_page, budget, overlap, max_pages)
    else:
        last = record["pages"][-1]
        if not budget.take():
            _defer(record, last["page"], last["cursor"], "host_budget")
            return _finish(record, False, clock)
        record["requests"] += 1
        try:
            view = fetch_page(last["cursor"])
        except Exception as error:
            _gap(record, last["page"], last["cursor"], "resume_fetch_failed:" + type(error).__name__)
            return _finish(record, previous["terminal"], clock)
        found = boundary(view)
        if found is None or found["page"] != last["page"]:
            _gap(record, last["page"], last["cursor"],
                 "resume_" + (malformed(view) or "page_discontinuity"))
            return _finish(record, previous["terminal"], clock)
        record["gaps"], record["deferred"], record["head_reconciled"] = [], [], False
        for flag in compare_boundary(last, view)["flags"]:
            if "resume_" + flag not in record["flags"]:
                record["flags"].append("resume_" + flag)
        seen = set(record["refs"])
        found_new = [r for r in view.refs if r not in seen]
        record["inserted"].extend(found_new)
        record["refs"].extend(found_new)
        last.update(found, next=view.next_cursor)
        terminal = _walk(record, last["next"], last["page"] + 1, fetch_page, budget, overlap,
                         max_pages)
    if terminal:
        _reconcile_head(record, fetch_page, budget)
    old = set(previous["refs"])
    record["new_refs"] = [r for r in record["refs"] if r not in old]
    return _finish(record, terminal, clock)
