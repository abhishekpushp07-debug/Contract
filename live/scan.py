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
