"""Bihar eProcurement (eproc2) open-area parser: pure functions, no I/O (L06.01).

    token(html)            the guest "Authorization" value of the listing page
    org_id(html)           the organisation number the page sets in its script
    departments(data)      ({id: (name, parent id)}, refused counts) from loadAllDeptWithParent
    chain(depts, id)       department names from the root down
    tenders(data)          (rows, {reason: count}) from getTenderList
    detail(data, id)       the estimate, offices, documents and payments of one tender preview (L08.01, L09.01)
    documents(data)        the downloadable documents listed in one tender preview (L09.01)
    payments(data)         the EMD, tender fee and processing fee of one tender preview (L09.01)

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
MAX_DOCS = 12  # documents kept of one preview, the first in its order
DOC_NAME_LIMIT, DOC_REF_LIMIT, DOC_SIZE_MAX = 120, 600, 2 ** 31
DOC_KINDS = frozenset({"pdf", "xls", "xlsx", "doc", "docx", "zip", "rar", "dwg", "jpg", "jpeg", "png"})
PAY_TYPES = {"EMD": "emd", "Tender Fee": "fee", "Tender Processing Fee": "processing"}  # payment_type: Pay field
PAY_MAX = 10 ** 12  # rupees; a larger amount is not believed

_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff﻿]")
_INPUT = re.compile(r"<input\b[^>]*>", re.I)
_ATTR = re.compile(r"""([a-zA-Z_:][-\w:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_LISTING = re.compile(r"\borgId\s*=\s*'([0-9]{1,9})'")
_WALL = re.compile(r"captcha|type\s*=\s*[\"']password[\"']", re.I)
_B64 = re.compile(r"[A-Za-z0-9_-]{4,}")
_BEARER = re.compile(r"Bearer ([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)")
_DOC_REF = re.compile(r"[0-9]{1,12}/[0-9]{6,16}_[^|/\\]{1,300}(?:\|.*)?")  # <group>/<millis>_<stored name>[|<bytes>|<label>]
_REF_BAD = re.compile("[\x00-\x1f\x7f-\x9f\ud800-\udfff\ufeff]")  # every control character, tab and line breaks included
_DIGITS = re.compile("[0-9]+")
_AMOUNT = re.compile(r"[0-9]{1,13}(?:\.[0-9]{1,2})?")
_PAY_FIELDS = ("payment_type", "amount", "payment_currency", "exemption_flag")  # all that is read of a payment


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
class Doc:
    """One document a guest may download from a tender preview: the display name, its kind (a
    lowercased extension of DOC_KINDS, else "file"), its size in bytes (None unless the portal
    states it) and ref, the portal's stored-file reference. ref is kept for a later archive only:
    it is never exported or printed."""
    name: str
    kind: str
    size: int | None
    ref: str


@dataclass(frozen=True, slots=True)
class Pay:
    """The payments a preview publishes, in whole rupees, each None when unknown: the EMD, the
    tender fee and the processing fee; exempt is True or False only as the EMD's exemption flag
    says ("Y" or "N"), else None."""
    emd: int | None = None
    fee: int | None = None
    processing: int | None = None
    exempt: bool | None = None


@dataclass(frozen=True, slots=True)
class Detail:
    """What one tender preview is kept for: the estimated value in whole rupees (None unless the
    portal shows it), the office chain, root first, the downloadable documents and the payments
    (L09.01). Nothing else of the preview survives."""
    tender_id: int
    estimate: int | None
    offices: tuple[str, ...]
    docs: tuple[Doc, ...] = ()
    pay: Pay = Pay()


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
    duplicate-key, not-object, or detail-mismatch when its tenderid is not the one asked for. Only
    the estimate, the office chain and the attachments and payments of "templates" (documents(),
    payments()) are read; the rest of the preview, the dealing officer included, is never read."""
    top = _load(data, DETAIL_LIMIT)
    if not isinstance(top, dict):
        raise Refused("not-object")
    if type(top.get("tenderid")) is not int or top["tenderid"] != tender_id:
        raise Refused("detail-mismatch")
    return Detail(tender_id, _estimate(top), _offices(top), documents(top), payments(top))


# L09.01 Documents.

def attachment(name, ref):
    """The Doc of one attachment from its file_name and attach_file values, or None when either
    breaks a rule. The name is cleaned (_text, at most DOC_NAME_LIMIT characters) and holds no
    "/" or "\\". ref is kept whole: at most DOC_REF_LIMIT characters, no control character, and
    "<group>/<millis>_<stored name>" with an optional "|<bytes>|<label>" tail. The size is the
    second "|" field when it is a digit string in (0, DOC_SIZE_MAX], else None. A Doc that this
    gives back for its own name and ref is exactly what a preview yields, which the state
    validator relies on."""
    name = _text(name, DOC_NAME_LIMIT)
    if name is None or "/" in name or "\\" in name:
        return None
    if (not isinstance(ref, str) or len(ref) > DOC_REF_LIMIT or _REF_BAD.search(ref)
            or _DOC_REF.fullmatch(ref) is None):
        return None
    extension = name.rpartition(".")[2].lower() if "." in name else ""
    size = ref.split("|")[1] if "|" in ref else ""
    size = int(size) if _DIGITS.fullmatch(size) and 0 < int(size) <= DOC_SIZE_MAX else None
    return Doc(name, extension if extension in DOC_KINDS else "file", size, ref)


def _templates(data):
    """The preview's top-level "templates" list, or [] when it is missing or not a list. `data`
    is the decoded preview, or its bytes, which are then read as detail() reads them."""
    if isinstance(data, (bytes, bytearray)):
        data = _load(data, DETAIL_LIMIT)
    items = data.get("templates") if isinstance(data, dict) else None
    return items if isinstance(items, list) else []


def _fields(item, names):
    """{shortName: [values]} of an item's templateFieldList for the given names only: no other
    field of the item is ever looked at."""
    found = {name: [] for name in names}
    for field in item["templateFieldList"]:
        if isinstance(field, dict) and isinstance(field.get("shortName"), str) and field["shortName"] in found:
            found[field["shortName"]].append(field.get("value"))
    return found


def documents(data):
    """A tuple of at most MAX_DOCS Doc, in the order of the preview's top-level "templates", for
    its "rfqattachment" items marked isDownloadPossible exactly "Y" (an "N" one needs a sign-in or
    an NDA on the portal and is ignored entirely). `data` is the decoded preview, or its bytes,
    which are then read as detail() reads them. Of an item only shortName, isDownloadPossible and
    the shortName and value of its templateFieldList entries are read, and of those only
    file_name and attach_file, each of which must appear exactly once: no uploader or user field
    is ever looked at. An attachment that breaks a rule of attachment() is skipped alone; a missing or
    malformed templates list gives (), never a refusal."""
    found = []
    for item in _templates(data):
        if len(found) == MAX_DOCS:
            break
        if (not isinstance(item, dict) or item.get("shortName") != "rfqattachment"
                or item.get("isDownloadPossible") != "Y" or not isinstance(item.get("templateFieldList"), list)):
            continue
        values = _fields(item, ("file_name", "attach_file"))
        one = attachment(*values["file_name"], *values["attach_file"]) if len(values["file_name"]) == len(values["attach_file"]) == 1 else None
        if one is not None:
            found.append(one)
    return tuple(found)


def rupees(amount):
    """Whole rupees of an amount string ("92900", "92900.5", "92900.50"), rounded half up, or
    None: a string of 1 to 13 digits and at most 2 decimals, and at most PAY_MAX."""
    if not isinstance(amount, str) or _AMOUNT.fullmatch(amount) is None:
        return None
    whole, _, paise = amount.partition(".")
    value = int(whole) + (paise != "" and int(paise.ljust(2, "0")) >= 50)
    return value if 0 <= value <= PAY_MAX else None


def payments(data):
    """The Pay of one preview, from its top-level "templates" items of shortName "rfqpayment".
    Of an item only payment_type, amount, payment_currency and exemption_flag are read (never its
    payment mode or supporting document), each of which must appear at most once. An item counts
    only when payment_type is exactly one of PAY_TYPES; it gives an amount only when
    payment_currency is exactly "INR" and rupees() takes its amount. A type that more than one item
    names is unknown (None), never a sum. exempt is read only from the one EMD item that gave an
    amount. A missing or malformed templates list gives Pay(), never a refusal."""
    seen = {name: [] for name in PAY_TYPES.values()}
    for item in _templates(data):
        if not isinstance(item, dict) or item.get("shortName") != "rfqpayment" or not isinstance(item.get("templateFieldList"), list):
            continue
        values = _fields(item, _PAY_FIELDS)
        kind = values["payment_type"]
        if len(kind) != 1 or not isinstance(kind[0], str) or kind[0] not in PAY_TYPES:
            continue
        good = (all(len(values[name]) == 1 for name in ("amount", "payment_currency")) and len(values["exemption_flag"]) <= 1
                and values["payment_currency"][0] == "INR")
        flag = values["exemption_flag"][0] if len(values["exemption_flag"]) == 1 else None
        seen[PAY_TYPES[kind[0]]].append((rupees(values["amount"][0]) if good else None, flag))
    found = {name: items[0] if len(items) == 1 else (None, None) for name, items in seen.items()}
    emd, flag = found["emd"]
    exempt = None if emd is None else True if flag == "Y" else False if flag == "N" else None
    return Pay(emd, found["fee"][0], found["processing"][0], exempt)
