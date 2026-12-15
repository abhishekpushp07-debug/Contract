"""Bihar eProcurement (eproc2) open-area parser: pure functions, no I/O (L06.01).

    token(html)            the guest "Authorization" value of the listing page
    org_id(html)           the organisation number the page sets in its script
    departments(data)      ({id: (name, parent id)}, refused counts) from loadAllDeptWithParent
    chain(depts, id)       department names from the root down
    tenders(data)          (rows, {reason: count}) from getTenderList

Every function raises Refused(reason) for input it cannot trust and returns nothing then. A
response is refused whole when it is not what the portal sends (not JSON, wrong top-level type,
too large, a duplicate tender id, a duplicate JSON key). A single malformed tender row is refused
alone and counted under its first reason; the others survive. The organisation response carries
contact fields; they are dropped here, so nothing downstream ever sees them.
Text fields must not hold control characters, lone surrogates or the byte order mark. Tabs and
line breaks inside a title are whitespace and are collapsed with the other runs of spaces.
"""
import base64
from collections import Counter
from dataclasses import dataclass
import json
import math
import re

OPEN_STATUS = 3  # currentstatus of every row the open area lists
TENDERS_LIMIT = 16 * 1024 * 1024  # bytes of a tender list we parse at all
DEPARTMENTS_LIMIT = 4 * 1024 * 1024
MAX_DEPTH = 8  # longest organisation chain
TITLE_LIMIT, REF_LIMIT, NAME_LIMIT = 2000, 256, 512
MAX_MS = 253_000_000_000_000  # about the year 9970: every instant still converts to IST and a date
TOKEN_LIMIT = 4096
MAX_ID = 10 ** 18 - 1  # the largest tender or organisation id: the state keys have at most 18 digits
DETAIL_LIMIT = 8 * 1024 * 1024  # bytes of one tender preview we parse at all (a real one is about 200 KB)
ESTIMATE_MAX = 10 ** 12  # rupees; a larger estimate is not believed

_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff﻿]")
_INPUT = re.compile(r"<input\b[^>]*>", re.I)
_ATTR = re.compile(r"""([a-zA-Z_:][-\w:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_LISTING = re.compile(r"\borgId\s*=\s*'([0-9]{1,9})'")
_WALL = re.compile(r"captcha|type\s*=\s*[\"']password[\"']", re.I)
_B64 = re.compile(r"[A-Za-z0-9_-]{4,}")
_BEARER = re.compile(r"Bearer ([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)")


class Refused(Exception):
    """Input that must not be used; args[0] is a short reason."""


@dataclass(frozen=True, slots=True)
class Row:
    """The needed fields of one open tender. Instants are epoch milliseconds (UTC)."""
    id: int
    ref: str
    title: str
    dept: int
    published: int
    end: int
    status: int
    cancelled: bool


# L06.01 Page.

def _wall(html):
    return _LISTING.search(html) is None and _WALL.search(html) is not None


def _json_part(part):
    try:
        value = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except (ValueError, UnicodeDecodeError):
        return False
    return isinstance(value, dict)


def token(html):
    """The guest Authorization value ("Bearer " and a three-part JWT), or Refused. A page with a
    login form or captcha and no listing script is a wall and is refused as such."""
    if not isinstance(html, str):
        raise Refused("no-guest-token")
    if _wall(html):
        raise Refused("login-wall")
    values = set()
    for tag in _INPUT.findall(html):
        attrs = {m[0].lower(): m[1] or m[2] for m in _ATTR.findall(tag)}
        if attrs.get("name") == "Authorization" and attrs.get("value"):
            values.add(attrs["value"])
    if len(values) != 1:
        raise Refused("no-guest-token")
    value, = values
    found = _BEARER.fullmatch(value)
    if (found is None or len(value) > TOKEN_LIMIT or not all(map(_json_part, found.groups()[:2]))
            or _B64.fullmatch(found.group(3)) is None):
        raise Refused("no-guest-token")
    return value


def org_id(html):
    """The orgId of the page's script as text, or Refused."""
    found = _LISTING.search(html) if isinstance(html, str) else None
    if found is None:
        raise Refused("no-org-id")
    return found.group(1)


@dataclass(frozen=True, slots=True)
class Detail:
    """What one tender preview is kept for: the estimated value in whole rupees (None unless the
    portal shows it) and the office chain, root first. Nothing else of the preview survives."""
    tender_id: int
    estimate: int | None
    offices: tuple[str, ...]


# L06.01 JSON.

class _Duplicate(ValueError):
    pass


def _pairs(items):
    keys = [key for key, _ in items]
    if len(set(keys)) != len(keys):
        raise _Duplicate("duplicate key")
    return dict(items)


def _load(data, cap):
    if not isinstance(data, (bytes, bytearray)):
        raise Refused("not-json")
    if len(data) > cap:
        raise Refused("too-large")
    try:
        # NaN and Infinity parse to a float, which no field accepts, so such a row is refused alone.
        return json.loads(bytes(data).decode("utf-8"), object_pairs_hook=_pairs, parse_constant=float)
    except _Duplicate:
        raise Refused("duplicate-key") from None
    except (ValueError, RecursionError):
        raise Refused("not-json") from None


def _int(value, low=0):
    """A whole number above `low` and of at most 18 digits, so every id fits the state's keys."""
    return type(value) is int and low < value <= MAX_ID


def _text(value, limit):
    """The text with its whitespace collapsed, or None when it is not a clean, non-empty string."""
    if not isinstance(value, str) or _BAD.search(value):
        return None
    value = " ".join(value.split())
    return value if value and len(value) <= limit else None


def _ms(value):
    return type(value) is int and 0 < value <= MAX_MS


# L06.01 Departments.

def departments(data):
    """({id: (name, parent id)}, {reason: count}); parent 0 marks the root. A response that is
    not a non-empty array, repeats an organisation id or a JSON key, or has no usable
    organisation is refused whole. One malformed organisation is refused alone and counted as
    dept-<reason>: a tender of that department then has no chain and is excluded by the exporter.
    Every field but id, name and parent is dropped."""
    items = _load(data, DEPARTMENTS_LIMIT)
    if not isinstance(items, list) or not items:
        raise Refused("not-array")
    ids = [i["organizationId"] for i in items if isinstance(i, dict) and _int(i.get("organizationId"))]
    if len(set(ids)) != len(ids):
        raise Refused("duplicate-id")
    found, refused = {}, Counter()
    for item in items:
        if not isinstance(item, dict):
            refused["dept-not-object"] += 1
            continue
        ident, parent, name = item.get("organizationId"), item.get("parentId"), _text(item.get("organizationName"), NAME_LIMIT)
        for reason, good in (("dept-bad-id", _int(ident)), ("dept-bad-parent", type(parent) is int and parent >= 0),
                             ("dept-bad-name", name is not None)):
            if not good:
                refused[reason] += 1
                break
        else:
            found[ident] = (name, parent)
    if not found:
        raise Refused("no-valid-department")
    return found, dict(sorted(refused.items()))


def chain(depts, ident):
    """The names from the root down to `ident`. A missing link, a cycle or more than MAX_DEPTH
    levels is Refused("bad-chain")."""
    names, seen = [], set()
    while True:
        if type(ident) is not int or ident in seen or len(names) >= MAX_DEPTH or ident not in depts:
            raise Refused("bad-chain")
        seen.add(ident)
        name, parent = depts[ident]
        names.append(name)
        if parent == 0:
            return names[::-1]
        ident = parent


# L06.01 Tenders.

CANCEL_KEYS = ("currentTenderCancelDate", "currentTenderCancelReason", "currentTenderCancelAttachment",
               "currentTenderCancelAttachmentPath")


def _row(raw):
    """(Row, None) or (None, reason) for one element of the array. Any non-null cancel field, of
    any type, marks the row cancelled. The deadline is the bid end, or the earlier document
    submission end when the portal gives a valid one."""
    if not isinstance(raw, dict):
        return None, "not-object"
    ref, title = _text(raw.get("currenttenderrefno"), REF_LIMIT), _text(raw.get("currentdescription"), TITLE_LIMIT)
    checks = (
        ("bad-id", _int(raw.get("currenttenderid"))), ("bad-ref", ref is not None),
        ("bad-title", title is not None), ("bad-dept", _int(raw.get("currentdeptid"))),
        ("bad-published", _ms(raw.get("currentTenderPublishDate"))), ("bad-end", _ms(raw.get("currentbidEndDate"))),
        ("bad-status", type(raw.get("currentstatus")) is int))
    for reason, good in checks:
        if not good:
            return None, reason
    end, docs = raw["currentbidEndDate"], raw.get("currentDocSubmissionEndDate")
    if _ms(docs):
        end = min(end, docs)
    cancelled = any(raw.get(key) is not None for key in CANCEL_KEYS)
    return Row(raw["currenttenderid"], ref, title, raw["currentdeptid"], raw["currentTenderPublishDate"], end,
               raw["currentstatus"], cancelled), None


def tenders(data):
    """(rows in response order, {reason: count} of rows refused). The whole response is Refused
    when it is not an array, too large, has a duplicate currenttenderid, or repeats a JSON key."""
    items = _load(data, TENDERS_LIMIT)
    if not isinstance(items, list):
        raise Refused("not-array")
    ids = [i["currenttenderid"] for i in items if isinstance(i, dict) and _int(i.get("currenttenderid"))]
    if len(set(ids)) != len(ids):
        raise Refused("duplicate-id")
    rows, refused = [], Counter()
    for item in items:
        row, reason = _row(item)
        if row is None:
            refused[reason] += 1
        else:
            rows.append(row)
    return rows, dict(sorted(refused.items()))


# L08.01 Detail.

def _estimate(top):
    """Whole rupees, only when the portal says the amount is visible ("Y") and it is a finite number
    in (0, ESTIMATE_MAX]; a bool, a string, NaN, infinity, zero or a negative amount is None."""
    value = top.get("pacamt")
    if top.get("pacVisibilityFlag") != "Y" or type(value) not in (int, float):
        return None
    # the range first: math.isfinite(10 ** 400) raises OverflowError; NaN fails every comparison
    return round(value) if 0 < value <= ESTIMATE_MAX and math.isfinite(value) and round(value) > 0 else None


def _offices(top):
    """The OrgHirarchy values ordered by their integer keys, which must be exactly 1..n (n <=
    MAX_DEPTH), each a clean single-line name; () for anything else, a missing map included."""
    found = top.get("tenderPreviewMap")
    found = found.get("creatorDetail") if isinstance(found, dict) else None
    found = found.get("OrgHirarchy") if isinstance(found, dict) else None
    if not isinstance(found, dict) or not 0 < len(found) <= MAX_DEPTH:
        return ()
    if sorted(found, key=lambda k: (len(k), k)) != [str(i) for i in range(1, len(found) + 1)]:
        return ()
    names = tuple(_text(found[str(i)], NAME_LIMIT) for i in range(1, len(found) + 1))
    return () if None in names else names


def detail(data, tender_id):
    """Detail of one previewTenderByTenderId response, or Refused: not-json, too-large,
    duplicate-key, not-object, or detail-mismatch when its tenderid is not the one asked for. The
    rest of the preview, the dealing officer included, is never read."""
    top = _load(data, DETAIL_LIMIT)
    if not isinstance(top, dict):
        raise Refused("not-object")
    if type(top.get("tenderid")) is not int or top["tenderid"] != tender_id:
        raise Refused("detail-mismatch")
    return Detail(tender_id, _estimate(top), _offices(top))
