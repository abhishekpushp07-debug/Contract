"""R27.01-05 public API contract: versions, stable-ID detail, field meaning, evidence and errors."""
from decimal import Decimal
import re
from urllib.parse import urlsplit

from cards.model import _link
from indexing.model import _local

from .model import ID

VERSIONS = ("v1",)

# The documented error table: a fixed public code, HTTP status and message per failure.
ERRORS = {
    "unsupported_version": (404, "This API version is not available. Use a supported version."),
    "invalid_query": (400, "Some search fields are invalid. See the listed fields."),
    "invalid_id": (400, "Notice IDs use only letters, digits, dots, underscores and hyphens."),
    "not_found": (404, "No notice has this ID in the selected edition."),
    "unknown_edition": (400, "Choose the current edition or the archive."),
    "invalid_cursor": (400, "This page link is not valid. Start at the first page."),
    "cursor_mismatch": (400, "This page link belongs to a different search. Start at the first page."),
    "cursor_expired": (410, "This page link has expired. Restart the search with the same filters."),
    "response_too_large": (413, "This page is too large to send. Request fewer results per page."),
    "query_timeout": (503, "The search took too long. Try again or narrow the search."),
    "overloaded": (503, "The service is busy. Retry after the advised delay."),
    "unavailable": (503, "Notice details are temporarily unavailable."),
}


def error(code, **extra):
    """R27.05 build a documented error body; only the listed extras may be attached."""
    status, message = ERRORS[code]
    if not set(extra) <= {"fields", "restart", "retry_after", "supported"}:
        raise ValueError("Undocumented error field")
    return status, {"error": dict(code=code, message=message, **extra)}


class Obj:
    def __init__(self, required, optional=None):
        self.required, self.optional = required, optional or {}


class Arr:
    def __init__(self, item):
        self.item = item


class Maybe:
    def __init__(self, inner):
        self.inner = inner


class SchemaError(ValueError):
    pass


def conform(value, schema, where="$"):
    """R27-1 reject any key, type or null the public schema does not declare."""
    if isinstance(schema, Maybe):
        return None if value is None else conform(value, schema.inner, where)
    if isinstance(schema, Obj):
        if type(value) is not dict:
            raise SchemaError(where + ": object expected")
        unknown = sorted(set(value) - set(schema.required) - set(schema.optional))
        if unknown:
            raise SchemaError(where + ": undeclared field " + unknown[0])
        missing = sorted(set(schema.required) - set(value))
        if missing:
            raise SchemaError(where + ": missing field " + missing[0])
        for key, sub in {**schema.required, **schema.optional}.items():
            if key in value:
                conform(value[key], sub, where + "." + key)
        return value
    if isinstance(schema, Arr):
        if type(value) is not list:
            raise SchemaError(where + ": array expected")
        for i, item in enumerate(value):
            conform(item, schema.item, f"{where}[{i}]")
        return value
    if type(value) is not schema:
        raise SchemaError(where + ": " + schema.__name__ + " expected")
    return value


MOMENT = Obj({"value": str, "precision": str}, {"zone": str})
NOTICE = Obj({"id": str, "title": str, "department_id": str, "district": str, "state": str,
              "published": Maybe(MOMENT), "closing": Maybe(MOMENT), "estimate_inr": Maybe(str),
              "evidence": Arr(Obj({"label": str, "url": str})), "checked": str})
EDITION = Obj({"name": str, "snapshot": Maybe(str), "as_of": Maybe(str)})
WARNING = Obj({"code": str, "edition": str}, {"last_success": Maybe(str)})
QUERY = Obj({"sort": str, "page_size": int, "edition": str},
            {"q": str, "department": str, "districts": Arr(str), "published_from": str, "published_to": str,
             "estimate_min": str, "estimate_max": str})
PAGE = Obj({"api_version": str, "edition": EDITION, "query": QUERY, "items": Arr(NOTICE), "total": int,
            "next": Maybe(str), "warnings": Arr(WARNING)}, {"alternatives": Obj({}, {"archive": str})})
DETAIL = Obj({"api_version": str, "edition": EDITION, "notice": NOTICE})
ERROR = Obj({"error": Obj({"code": str, "message": str},
                          {"fields": Arr(Obj({"field": str, "code": str, "message": str})),
                           "restart": str, "retry_after": int, "supported": Arr(str)})})


def amount(value):
    """R27.03 exact rupees as a two-decimal string; an unknown amount stays null."""
    if value is None:
        return None
    if type(value) is int and value >= 0:
        exact = Decimal(value)
    elif type(value) is str and re.fullmatch(r"\d{1,13}(?:\.\d{1,2})?", value):
        exact = Decimal(value)
    else:
        raise ValueError("Amounts must be exact non-negative rupees")
    return str(exact.quantize(Decimal("0.01")))


def moment(value):
    """R27.03 keep the printed precision: a date-only deadline gains no time or zone."""
    precision, _ = _local(value)
    if precision is None:
        return None
    return {"value": value, "precision": precision, **({"zone": "IST"} if precision == "minute" else {})}


def evidence(record, approved):
    """R27.04 public links on approved publisher hosts only; storage paths and keys never pass."""
    out = []
    for item in record.get("evidence", []):
        url = item.get("url")
        if not isinstance(url, str):
            continue
        try:
            _link(url)
        except ValueError:
            continue
        if urlsplit(url).hostname in approved:
            out.append({"label": item["label"], "url": url})
    return out


def serialize(record, approved):
    """R27.01-04 project one stored record onto the declared public notice fields."""
    return {"id": record["id"], "title": record["title"], "department_id": record["department_id"],
            "district": record["district"], "state": record["state"],
            "published": moment(record.get("published")), "closing": moment(record.get("closing")),
            "estimate_inr": amount(record.get("estimate")), "evidence": evidence(record, approved),
            "checked": record["checked"]}


def by_id(records, notice_id):
    return next((r for r in records if r["id"] == notice_id), None)


def detail(records, notice_id, approved, lookup=by_id):
    """R27.02/05 resolve by stable ID, check the returned ID and keep diagnostics out of the body."""
    if not isinstance(notice_id, str) or not ID.fullmatch(notice_id):
        return error("invalid_id")
    try:
        found = lookup(records, notice_id)
    except Exception:
        return error("unavailable")
    if found is None or found.get("id") != notice_id:
        return error("not_found")
    return 200, serialize(found, approved)
