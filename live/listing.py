"""Read one captured NIC listing response into a coverage outcome. Offline, stdlib only.

Parsing is delegated to nic.reader.ListingReader. Every doubt resolves to "unknown".
"""
from dataclasses import dataclass
from hashlib import sha256
import re

from adapter import Context, UnexpectedContent, Unreadable
from network.policy import Blocked, parse
from nic.reader import _NAMES, ListingReader, _key, _literal

ROUTES = ("active", "latest", "corrigendum", "archive", "search")
MAX_BODY = 4 * 1024 * 1024
_SESSION = re.compile(r"[?&;](?:session|sessionid|jsessionid|sid)=", re.I)
_PASSWORD = re.compile(r"""type\s*=\s*["']?password""")


@dataclass(frozen=True)
class Capture:
    """One captured listing response. The caller supplies facts; nothing is fetched."""
    source_key: str
    tenant: str
    route: str
    status: int
    body: bytes
    listing_url: str | None = None  # where this page was fetched; relative links start here
    tenant_directory: str | None = None  # the tenant's own directory, ending in "/"
    page: int = 1
    total_pages: int | None = None  # as the publisher prints it; None when not printed
    pages_seen: tuple = ()  # page numbers actually captured for this query
    control_reference: str | None = None  # a record known to exist for this query
    control_found: str | None = None  # the reference the control probe actually returned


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
    if (capture.listing_url is None) != (capture.tenant_directory is None):
        raise ValueError("Supply both listing_url and tenant_directory, or neither")
    if capture.listing_url is not None:
        _scope(capture)
    _paging(capture)


def _paging(capture):
    def whole(value):
        return type(value) is int and 1 <= value <= 1_000_000
    if not whole(capture.page) or not (capture.total_pages is None or whole(capture.total_pages)):
        raise ValueError("Invalid page numbers")
    if capture.total_pages is not None and capture.page > capture.total_pages:
        raise ValueError("Page beyond the declared total")
    if not isinstance(capture.pages_seen, tuple) or len(capture.pages_seen) > 10_000:
        raise ValueError("Invalid pages seen")
    if not all(whole(n) and (capture.total_pages is None or n <= capture.total_pages)
               for n in capture.pages_seen):
        raise ValueError("Invalid pages seen")
    for name in ("control_reference", "control_found"):
        value = getattr(capture, name)
        if value is not None and not isinstance(value, str):
            raise ValueError("Invalid " + name)


def _scope(capture):
    """Return (listing, directory) targets; refuse a listing that is not inside its tenant."""
    try:
        listing = parse(capture.listing_url, 2048)
        directory = parse(capture.tenant_directory, 2048)
    except Blocked as exc:
        raise ValueError("Invalid tenant locator") from exc
    if (directory.query or not directory.path.endswith("/") or listing.origin != directory.origin
            or not listing.path.startswith(directory.path)):
        raise ValueError("Listing is outside its tenant directory")
    return listing, directory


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


def _unresolved(reason, href=None):
    detail = {"unresolved": True, "reason": reason}
    if href is not None and reason == "session_link":
        detail["href_sha256"] = sha256(href.encode()).hexdigest()  # never keep a session token
    elif href is not None:
        detail["locator"] = href
    return detail


def _detail(row_links, scope):
    """Resolve the row's single detail link inside the tenant, or keep it as a locator."""
    hrefs = {link.href for link in row_links}
    if not hrefs:
        return _unresolved("no_detail_link")
    if len(hrefs) > 1:
        return _unresolved("ambiguous_detail_link")
    href = next(iter(hrefs))
    if scope is None:
        return _unresolved("no_tenant_scope", href)
    if _SESSION.search(href):
        return _unresolved("session_link", href)
    listing, directory = scope
    try:
        target = parse(href, 2048, previous=listing)
    except Blocked:
        return _unresolved("unsupported_link", href)
    if target.origin != directory.origin or not target.path.startswith(directory.path):
        return _unresolved("outside_tenant_path", href)
    return {"url": target.origin + target.resource}


def _rows(page, scope):
    """Take text verbatim from the labelled cells: no case, script or Unicode normalisation.

    The reference is the printed Tender ID, else the printed reference number, as the
    reader anchors it. The serial column is never read, so a row number cannot leak in.
    Returns None when any row has no usable reference or title.
    """
    rows = []
    for row in page.rows:
        by_name = {}
        for cell in row.cells:
            by_name.setdefault(_NAMES.get(_key(cell.label)), cell)
        source = next((by_name[n] for n in ("raw_id", "tender_reference")
                       if n in by_name and _literal(by_name[n].raw)), None)
        title = by_name["title"].raw.strip()
        if source is None or not title:
            return None
        links = [link for n in ("detail", "title", "raw_id", "tender_reference")
                 if n in by_name for link in by_name[n].files]
        rows.append(ListingRow(source.raw.strip(), title, _detail(links, scope)))
    return tuple(rows)


def _empty_proof(capture):
    """Reasons the marker alone cannot prove zero results; empty means all three hold."""
    reasons = []
    total = capture.total_pages
    if total is None:
        reasons.append("pagination_unproven")
    elif capture.page != total or set(capture.pages_seen) != set(range(1, total + 1)):
        reasons.append("pagination_incomplete")
    if not (capture.control_reference or "").strip():
        reasons.append("control_missing")
    elif capture.control_found != capture.control_reference:
        reasons.append("control_failed")
    return tuple(reasons)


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
        rows = _rows(page, _scope(capture) if capture.listing_url else None)
        return Outcome("rows", (), rows) if rows else _unknown("missing_reference_or_title")
    if page.empty:
        reasons = _empty_proof(capture)
        return _unknown(*reasons) if reasons else Outcome("empty_confirmed", ("official_marker",))
    return _unknown("empty_shell")
