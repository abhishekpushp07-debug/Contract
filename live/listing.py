"""Read one captured NIC listing response into a coverage outcome. Offline, stdlib only.

Parsing is delegated to nic.reader.ListingReader. Every doubt resolves to "unknown".
"""
from dataclasses import dataclass
import re

from adapter import Context, UnexpectedContent, Unreadable
from nic.reader import _NAMES, ListingReader, _key

ROUTES = ("active", "latest", "corrigendum", "archive", "search")
MAX_BODY = 4 * 1024 * 1024
_PASSWORD = re.compile(r"""type\s*=\s*["']?password""")


@dataclass(frozen=True)
class Capture:
    """One captured listing response. The caller supplies facts; nothing is fetched."""
    source_key: str
    tenant: str
    route: str
    status: int
    body: bytes


@dataclass(frozen=True)
class ListingRow:
    reference: str
    title: str
    detail: dict  # {"url": ...} or {"unresolved": True, "reason": ...}


@dataclass(frozen=True)
class Outcome:
    coverage: str  # "rows" | "empty_confirmed" | "unknown"
    reasons: tuple
    rows: tuple = ()


def _unknown(*reasons):
    return Outcome("unknown", tuple(reasons))


def _text(value, name):
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError("Invalid " + name)


def _validate(capture):
    if not isinstance(capture, Capture):
        raise ValueError("Invalid capture")
    for name in ("source_key", "tenant", "route"):
        _text(getattr(capture, name), name)
    if capture.route not in ROUTES:
        raise ValueError("Invalid route")
    if type(capture.status) is not int or not 100 <= capture.status <= 599:
        raise ValueError("Invalid HTTP status")
    if not isinstance(capture.body, bytes):
        raise ValueError("Invalid body")


def _prompt_reason(reader, markup):
    """Give each access prompt its own code; the reader only says stale or limited."""
    if reader.reason == "stale_session":
        return "session_expired"
    low = markup.lower()
    if _PASSWORD.search(low):
        return "login_form"
    if "captcha" in low:
        return "captcha_prompt"
    return "access_limited"


def _rows(page):
    """Take text verbatim from the labelled cells: no case, script or Unicode normalisation."""
    rows = []
    for row in page.rows:
        by_name = {}
        for cell in row.cells:
            by_name.setdefault(_NAMES.get(_key(cell.label)), cell)
        source = by_name.get("raw_id") or by_name.get("tender_reference")
        rows.append(ListingRow(source.raw.strip(), by_name["title"].raw.strip(),
                               {"unresolved": True, "reason": "not_resolved"}))
    return tuple(rows)


def read_listing(capture):
    """Return an Outcome. A failed observation can never prove zero results."""
    _validate(capture)
    if capture.status != 200:
        return _unknown("http_status")
    if len(capture.body) > MAX_BODY:
        return _unknown("oversize")
    reader = ListingReader(capture.route, capture.status)
    context = Context("listing", None, capture.source_key, capture.tenant, capture.tenant, "")
    try:
        page = reader.parse(capture.body, context=context, checkpoint=lambda: None)
    except UnexpectedContent:
        markup = capture.body.decode("utf-8-sig", errors="replace")
        return _unknown(_prompt_reason(reader, markup))
    except Unreadable:
        return _unknown("unreadable")
    if page.rows:
        return Outcome("rows", (), _rows(page))
    if page.empty:
        return _unknown("empty_unproven")
    return _unknown("empty_shell")
