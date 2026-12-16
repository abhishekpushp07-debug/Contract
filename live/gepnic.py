"""GePNIC public JSON source adapter.

Pure functions over captured bytes: this module never opens a socket. The planner returns
request descriptions and a job runner elsewhere performs the I/O and hands back the status
and the exact response bytes. Only four captcha-free endpoints of a portal's home service
can be described; captcha-gated paths (activesearch/, rightmenu/, captcha/, download/,
login) cannot be expressed at all.
"""
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
import re
from types import MappingProxyType

MAX_BODY = 4 * 1024 * 1024  # bytes of one captured response
MAX_ROWS = 1000  # rows of one list, and the largest page limit
MAX_TEXT = 2048  # UTF-8 bytes of one string field
MAX_COUNT = 1_000_000  # largest tendersCount or offset accepted
SPACING = 8.0  # seconds between two requests to one host
# Rows asked per organisation-list request. Probed from the India server on mptenders, tntenders and
# mahatenders (org lists of 2338, 1886 and 597 tenders): limit 50 at offset 0 answered HTTP 200 with
# exactly 50 rows, 50 distinct workItemIds and the same tendersCount; limit 100 answered HTTP 400;
# the first 10 rows of a limit-50 page were NOT the rows of a limit-10 page, so the portal's row
# order depends on the page size or is not stable. A listing therefore never mixes page sizes, and
# it completes only when its distinct rows equal tendersCount (overlaps or gaps leave it incomplete).
PAGE_LIMIT = 50

ENDPOINTS = MappingProxyType({
    "portal": ("GET", "home/get-home-page-content-by-portal-url", ()),
    "feed": ("POST", "home/get-home-page-active-tenders", ()),
    "detail": ("POST", "home/tender-details", ("workItemId",)),
    "orgwise": ("POST", "home/front-end-latest-active-tenders-orgwise",
                ("limit", "offset", "isCountRequest", "org")),
})
EMPTY = b"{}"

_ORIGIN = re.compile(r"https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
_NAME = re.compile(r"[A-Za-z0-9_-]{1,60}")
_WARNAME = re.compile(r"[A-Za-z0-9_-]{1,60}/?")
_WAR = re.compile(r'\bvar[ \t]+warName[ \t]*=[ \t]*"([^"\r\n]*)"[ \t]*;')
_ASSIGN = re.compile(r"\bwarName\s*(?:\*\*|<<|>>>?|&&|\|\||\?\?|[-+*/%&|^])?=(?!=)")
_KEY = re.compile(r"[a-z0-9][a-z0-9_.:-]{0,79}")
_CODE = re.compile(r"[a-z]{2,12}")
_WORK_ITEM = re.compile(r"[A-Za-z0-9_-]{8,64}")
_ORG = re.compile(r"[^\x00-\x1f\x7f|\ud800-\udfff]{1,300}")


class _Refused(Exception):
    """Internal: carries the reasons a capture is unknown."""


def _need(condition, reason):
    if not condition:
        raise _Refused(reason)


def _is(value, pattern):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _int(value, low, high):
    return type(value) is int and low <= value <= high


def _org(value):
    return _is(value, _ORG) and value == value.strip()


def _canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode()


def _binding(source_key, tenant):
    if not (_is(source_key, _KEY) and _is(tenant, _KEY)):
        raise ValueError("source_key and tenant must be short lowercase keys")


def _pairs(pairs):
    _need(len(dict(pairs)) == len(pairs), "json-duplicate-key")
    return dict(pairs)


def _constant(name):
    raise _Refused("json-non-finite-number")


def _parse(status, body):
    """Strict JSON from an HTTP 200 body within bounds, or _Refused with a reason."""
    if not isinstance(body, bytes):
        raise TypeError("a captured body must be bytes")
    _need(len(body) <= MAX_BODY, "body-too-large")
    _need(type(status) is int and status == 200,
          f"http-status-{status}" if type(status) is int else "http-status-invalid")
    _need(body.strip(), "empty-body")
    try:
        return json.loads(body.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
    except (ValueError, RecursionError):
        raise _Refused("json-invalid") from None


def _dig(doc, *keys):
    for key in keys:
        doc = doc.get(key) if isinstance(doc, dict) else None
    return doc


# L02.01 Find the portal's public service path.

@dataclass(frozen=True)
class Service:
    """A portal's public home service: always origin + "/" + name + "/" on the portal's origin."""
    origin: str
    name: str

    def __post_init__(self):
        if not (isinstance(self.origin, str) and len(self.origin) <= 200 and _ORIGIN.fullmatch(self.origin)):
            raise ValueError("origin must be https:// and a host name, with no port, path or slash")
        if not _is(self.name, _NAME):
            raise ValueError("a service name is 1-60 of A-Z a-z 0-9 _ -")

    base = property(lambda self: f"{self.origin}/{self.name}/")
    host = property(lambda self: self.origin[len("https://"):])


@dataclass(frozen=True)
class Discovery:
    service: Service | None
    reasons: tuple
    source_key: str
    tenant: str
    origin: str
    body_sha256: str
    code: str | None = None


def discover(body, *, origin, source_key, tenant):
    """Read `var warName = "...";` from a captured home page. Anything other than one
    well-formed literal, repeated identically, yields no service and therefore no requests."""
    _binding(source_key, tenant)
    Service(origin, "probe")  # validates the origin before anything is read
    if not isinstance(body, bytes):
        raise TypeError("a captured body must be bytes")
    found = dict(source_key=source_key, tenant=tenant, origin=origin,
                 body_sha256=sha256(body).hexdigest())
    try:
        _need(len(body) <= MAX_BODY, "body-too-large")
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            raise _Refused("not-utf8") from None
        values = _WAR.findall(text)
        _need(values, "no-service-name")
        _need(len(set(values)) == 1 and len(_ASSIGN.findall(text)) == len(values),
              "ambiguous-service-name")
        _need(_is(values[0], _WARNAME), "malformed-service-name")
    except _Refused as refused:
        return Discovery(None, refused.args, **found)
    return Discovery(Service(origin, values[0].removesuffix("/")), (), **found)


def confirm(discovery, request, status, body):
    """Keep the service only if the portal-content answer names this very origin as its URL."""
    service = discovery.service
    if service is None:
        return discovery
    if not (allowed(request) and request.endpoint == "portal"
            and (request.origin, request.name) == (service.origin, service.name)):
        raise ValueError("capture does not answer this service's portal request")
    try:
        doc = _parse(status, body)
        _need(_dig(doc, "portalUrl") == service.origin + "/", "portal-url-mismatch")
        code = _dig(doc, "code")
        _need(_is(code, _CODE), "portal-code-invalid")
    except _Refused as refused:
        return replace(discovery, service=None, reasons=refused.args)
    return replace(discovery, code=code)


@dataclass(frozen=True)
class Request:
    """One public request description. Method and path come only from ENDPOINTS; the URL is
    always on the service's origin and the Referer is always origin + "/"."""
    endpoint: str
    origin: str
    name: str
    params: tuple = ()
    not_before: float = 0.0

    def __post_init__(self):
        _check(self)

    method = property(lambda self: ENDPOINTS[self.endpoint][0])
    url = property(lambda self: f"{self.origin}/{self.name}/{ENDPOINTS[self.endpoint][1]}")
    host = property(lambda self: self.origin[len("https://"):])

    @property
    def headers(self):
        fixed = (("Accept", "application/json, text/plain, */*"), ("Referer", self.origin + "/"))
        return fixed + ((("Content-Type", "application/json"),) if self.method == "POST" else ())

    @property
    def body(self):
        if self.method == "GET":
            return None
        return json.dumps(dict(self.params), ensure_ascii=False, separators=(",", ":")).encode()

    def describe(self):
        body = self.body
        return dict(method=self.method, url=self.url, headers=[list(h) for h in self.headers],
                    body=None if body is None else body.decode(), not_before=self.not_before)


def _check(request):
    spec = ENDPOINTS.get(request.endpoint) if isinstance(request.endpoint, str) else None
    if spec is None:
        raise ValueError("endpoint is not on the public allowlist")
    Service(request.origin, request.name)
    params = request.params
    if not (isinstance(params, tuple) and all(isinstance(p, tuple) and len(p) == 2 for p in params)
            and tuple(key for key, _ in params) == spec[2]):
        raise ValueError(f"{request.endpoint} takes exactly {spec[2]}")
    values = dict(params)
    if request.endpoint == "detail" and not _is(values["workItemId"], _WORK_ITEM):
        raise ValueError("workItemId is malformed")
    if request.endpoint == "orgwise" and not (
            _int(values["limit"], 1, MAX_ROWS) and _int(values["offset"], 0, MAX_COUNT)
            and values["offset"] % values["limit"] == 0 and values["isCountRequest"] is True
            and _org(values["org"])):
        raise ValueError("orgwise needs a limit of 1-1000, an offset in steps of it and an org")
    at = request.not_before
    if not (type(at) in (int, float) and math.isfinite(at) and at >= 0):
        raise ValueError("not_before must be a finite time")


def allowed(request):
    """True only for an intact description of one of the four public endpoints."""
    try:
        _check(request)
    except (ValueError, TypeError, AttributeError):
        return False
    return isinstance(request, Request)


@dataclass(frozen=True)
class Pace:
    """Requests a job runner has sent, each with the time it left."""
    sent: tuple = ()

    def last(self, host):
        return max((at for request, at in self.sent if request.host == host), default=None)

    def record(self, request, at):
        """Add a sent request. Anything outside the allowlist, early, or closer than SPACING s
        to the host's previous request is refused and the pace is unchanged."""
        if (request, at) in self.sent:
            return self
        if not allowed(request):
            raise ValueError("request is outside the public allowlist")
        if not (type(at) in (int, float) and math.isfinite(at) and at >= request.not_before):
            raise ValueError("a request cannot leave before its planned time")
        last = self.last(request.host)
        if last is not None and at < last + SPACING:
            raise ValueError(f"requests to {request.host} must be {SPACING:g} s apart")
        return Pace(self.sent + ((request, at),))

    def to_bytes(self):
        return _canon([[request.describe(), at] for request, at in self.sent])


def plan(pace, service, endpoint, *, now, **params):
    """Describe one public request, timed at least SPACING s after the host's last request.
    No service, no request."""
    if service is None:
        return None
    if not isinstance(service, Service) or not isinstance(pace, Pace):
        raise TypeError("plan needs a Pace and a Service")
    if endpoint not in ENDPOINTS:
        raise ValueError("endpoint is not on the public allowlist")
    if endpoint == "orgwise":
        params = {"limit": PAGE_LIMIT, "offset": 0, "isCountRequest": True} | params
    names = ENDPOINTS[endpoint][2]
    if set(params) != set(names):
        raise ValueError(f"{endpoint} takes exactly {names}")
    last = pace.last(service.host)
    at = now if last is None else max(now, last + SPACING)
    return Request(endpoint, service.origin, service.name, tuple((n, params[n]) for n in names), at)


def _records(item):
    if isinstance(item, Discovery):
        service = item.service
        return [] if service is None else [(f"service {item.tenant} {service.base}", dict(
            source_key=item.source_key, origin=service.origin, name=service.name))]
    if isinstance(item, Outcome):
        return [] if item.coverage == "unknown" else [
            (f"{item.scope} {item.tenant} {row.work_item_id} {item.body_sha256}", row.to_dict())
            for row in item.rows]
    raise TypeError("only a Discovery or an Outcome can be committed")


def commit(state, item):
    """Fold the accepted records of an item into canonical JSON state bytes. A refused item or
    a replay returns the same bytes; a conflicting record raises and nothing is written."""
    records = json.loads(state)
    if not isinstance(records, dict) or _canon(records) != state:
        raise ValueError("state is not canonical")
    merged = dict(records)
    for key, value in _records(item):
        if merged.setdefault(key, value) != value:
            raise ValueError(f"conflicting record {key}")
    return _canon(merged)


# L02.02 Read the home-page latest feed as a slice.

_TENDER_ID = re.compile(r"[0-9]{4}_[A-Za-z0-9_.-]{1,60}_[0-9]{1,12}_[0-9]{1,4}")
_DATE = re.compile(r"([0-9]{2})-([A-Z][a-z]{2})-([0-9]{4}) ([0-9]{2}):([0-9]{2}) ([AP]M)")
_MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
_IST = timezone(timedelta(hours=5, minutes=30))
_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]")
_PROVENANCE = ("source_key", "tenant", "route", "body_sha256")


def ist_to_utc(value):
    """Portal wall-clock IST "22-Dec-2026 09:00 AM" as a UTC instant "2026-12-22T03:30:00Z".
    "NA" and null stay None with no reason; anything else is (None, reason)."""
    if value is None or value == "NA":
        return None, None
    if not isinstance(value, str):
        return None, "date-not-text"
    match = _DATE.fullmatch(value)
    if not (match and match[2] in _MONTHS):
        return None, "date-format"
    year, hour = int(match[3]), int(match[4])
    if not (1 <= hour <= 12 and 2000 <= year <= 2099):
        return None, "date-range"
    try:
        local = datetime(year, _MONTHS[match[2]], int(match[1]),
                         hour % 12 + (12 if match[6] == "PM" else 0), int(match[5]), tzinfo=_IST)
    except ValueError:
        return None, "date-range"
    return local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), None


def _text(value):
    if not isinstance(value, str):
        return None, "null" if value is None else "not-text"
    if _BAD.search(value):
        return None, "control-character"
    if len(value.encode()) > MAX_TEXT:
        return None, "too-long"
    return (value, None) if value.strip() else (None, "empty")


def _chain(value):
    """"Top||Sub||Dept" as a trimmed chain. An empty part or a stray pipe makes it unknown."""
    text, reason = _text(value)
    if reason:
        return None, reason
    parts = tuple(part.strip() for part in text.split("||"))
    return (None, "org-chain-malformed") if not all(parts) or any("|" in p for p in parts) else (parts, None)


def _ident(pattern):
    return lambda value: (value, None) if _is(value, pattern) else (None, "malformed")


_KINDS = {"work_item": _ident(_WORK_ITEM), "tender": _ident(_TENDER_ID), "text": _text,
          "date": ist_to_utc, "chain": _chain}
_FEED = (("work_item_id", "id", "work_item", True), ("reference", "referenceNo", "text", False),
         ("title", "tenderTitle", "text", False), ("closing", "closingDate", "date", False),
         ("opening", "BidOpeningDate", "date", False))


@dataclass(frozen=True)
class Row:
    """One tender as the portal printed it. A malformed field is None and named in `unknown`
    with its reason; the row itself is kept. A field the route does not carry (tenderId on the
    home feed, for example) is None and not unknown. Every row carries its provenance."""
    work_item_id: str
    tender_id: str | None = None
    reference: str | None = None
    title: str | None = None
    published: str | None = None
    closing: str | None = None
    opening: str | None = None
    org_chain: tuple | None = None
    status: str | None = None
    stage: str | None = None
    estimate: int | None = None  # L10.03, detail only: whole rupees
    emd: int | None = None
    emd_exempt: bool | None = None
    fee: int | None = None
    processing: int | None = None
    pincode: str | None = None  # L10.12, detail only: the work item's PIN code, six digits as text
    location: str | None = None  # L10.12, detail only: the work item's location as printed
    worksite_read: bool | None = None  # L10.12, detail only: True once a detail was read for the two above
    documents: tuple | None = None  # L10.23, detail only: (kind, description, name, size_kb or None) per published document
    documents_blocked: bool | None = None  # L10.23, detail only: True when the portal says it restricts the downloads
    detail_version: int | None = None  # L10.23, detail only: DETAIL_VERSION of the reader that wrote this detail
    tender_category: str | None = None  # L10.31, detail only: the portal's "Works", "Goods" or "Services"
    product_category: str | None = None  # L10.31, detail only: the portal's product category as printed
    contract_form: str | None = None  # L10.31, detail only: the portal's form of contract as printed
    tender_type: str | None = None  # L10.35, detail only: the portal's tender type as printed, e.g. "Open Tender"
    covers: int | None = None  # L10.35, detail only: the number of covers (1..MAX_COVERS)
    payment_mode: str | None = None  # L10.35, detail only: how the fees are paid, as printed, e.g. "Offline"
    work_days: int | None = None  # L10.35, detail only: the period of work in days
    bid_validity_days: int | None = None  # L10.35, detail only: the bid validity in days
    contractor_class: str | None = None  # L10.35, detail only: the contractor class that may bid, as printed
    prebid_meeting: str | None = None  # L10.35, detail only: the pre-bid meeting as a UTC stamp, as `published`
    corrigenda: int | None = None  # L10.35, detail only: how many corrigenda the portal lists (0 when none)
    unknown: tuple = ()
    source_key: str = ""
    tenant: str = ""
    route: str = ""
    body_sha256: str = ""

    def content(self):
        return {k: v for k, v in asdict(self).items() if k not in _PROVENANCE}

    def to_dict(self):
        return json.loads(_canon(asdict(self) | {"unknown": dict(self.unknown)}))


@dataclass(frozen=True)
class Outcome:
    """The B02-3 listing outcome plus `scope`: "slice" for the home feed (never a complete
    listing), "page" for one orgwise page, "detail" for one tender."""
    coverage: str  # "rows" | "empty_confirmed" | "unknown"
    scope: str
    reasons: tuple
    rows: tuple
    source_key: str
    tenant: str
    route: str
    body_sha256: str  # sha256 of the exact response bytes
    params: tuple = ()
    count: int | None = None

    def to_dict(self):
        return json.loads(_canon(asdict(self) | {"rows": [row.to_dict() for row in self.rows]}))


def _start(request, endpoint, body, source_key, tenant):
    _binding(source_key, tenant)
    if not (allowed(request) and request.endpoint == endpoint):
        raise ValueError(f"capture does not answer a planned {endpoint} request")
    if not isinstance(body, bytes):
        raise TypeError("a captured body must be bytes")
    return dict(source_key=source_key, tenant=tenant, route=request.url,
                body_sha256=sha256(body).hexdigest(), params=request.params)


def _rows(items, table, base):
    """Each item becomes a row or a reason. An item without its identity refuses the capture."""
    _need(len(items) <= MAX_ROWS, "too-many-rows")
    provenance = {key: base[key] for key in _PROVENANCE}
    rows, problems = [], []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            problems.append(f"row {index}: not an object")
            continue
        values, unknown = {}, []
        for field, key, kind, required in table:
            value, reason = _KINDS[kind](item[key]) if key in item else (None, "missing")
            if reason and required:
                problems.append(f"row {index}: {field} {reason}")
                break
            if reason:
                unknown.append((field, reason))
            values[field] = value
        else:
            rows.append(Row(**values, unknown=tuple(unknown), **provenance))
    if problems:
        raise _Refused(*problems)
    return tuple(rows)


def read_feed(request, status, body, *, source_key, tenant):
    """The home-page latest feed as a slice. It is never a complete listing and an empty feed
    proves nothing, so it is never empty_confirmed."""
    base = _start(request, "feed", body, source_key, tenant)
    try:
        items = _dig(_parse(status, body), "latestTenders", "latestTendersList")
        _need(isinstance(items, list), "feed-shape")
        _need(items, "feed-empty-proves-nothing")
        rows = _rows(items, _FEED, base)
        _need(len({row.work_item_id for row in rows}) == len(rows), "duplicate-work-item-id")
    except _Refused as refused:
        return Outcome("unknown", "slice", refused.args, (), **base)
    return Outcome("rows", "slice", (), rows, **base)


# L02.03 Read one tender detail.

_DETAIL = (("work_item_id", "id", "work_item", True), ("tender_id", "tenderId", "tender", False),
           ("reference", "tenderRefNo", "text", False), ("title", "tenderTitle", "text", False),
           ("org_chain", "orgChain", "chain", False), ("status", "tenderStatus", "text", False),
           ("stage", "tenderStage", "text", False), ("published", "publishDate", "date", False),
           ("closing", "bidSubEndDate", "date", False), ("opening", "bidOpeningDate", "date", False))
_DATES = ("publishDate", "bidSubEndDate", "bidOpeningDate")

# L10.03 Published values.

MAX_RUPEES = 10 ** 13  # a larger amount is not believed
_AMOUNT = re.compile(r"(?:[0-9]|[1-9][0-9]*)(?:\.0{1,2})?")
_GROUPED = re.compile(r"(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|[1-9][0-9]?(?:,[0-9]{2})*,[0-9]{3})(?:\.0{1,2})?")


def rupees(value):
    """(whole rupees, None) for a printed amount, else (None, reason). ASCII digits only, with
    Indian (12,34,567) or international (1,234,567) grouping or none, and an optional .0 or .00."""
    if not isinstance(value, str):
        return None, "null" if value is None else "not-text"
    if not (_AMOUNT.fullmatch(value) or _GROUPED.fullmatch(value)):
        return None, "malformed"
    number = int(value.partition(".")[0].replace(",", ""))
    return (number, None) if number <= MAX_RUPEES else (None, "too-large")


def _values(row, info):
    """The row with its L10.03 values read from tenderOtherInfo."""
    def section(name):
        part = _dig(info, name)
        return part if isinstance(part, dict) else {}
    work, emd, fees = section("tenderWorkItemDetails"), section("emdfeeDetails"), section("tenderFeeDetails")
    found, unknown = {}, []
    for field, part, key in (("estimate", work, "tenderValue"), ("emd", emd, "emdAmount"),
                             ("fee", fees, "tenderFee"), ("processing", fees, "processingFee")):
        if key not in part or (field == "estimate" and work.get("showTenderValue") != "true"):
            continue
        value, reason = rupees(part[key])
        if field == "estimate" and value == 0:
            value = None  # the portal shows no value
        elif reason:
            unknown.append((field, reason))
        found[field] = value
    if "emdExemptionAllowed" in emd:
        word = emd["emdExemptionAllowed"]
        if word in ("Yes", "No"):
            found["emd_exempt"] = word == "Yes"
        else:
            unknown.append(("emd_exempt", "malformed"))
    return replace(row, **found, unknown=row.unknown + tuple(unknown))


# L10.12 The work item's worksite as the portal printed it.

LOCATION_LIMIT = 200  # characters; a longer location is not believed
_PIN = re.compile(r"[1-9][0-9]{5}")
_NONE = ("", "NA", "N/A", "-")  # the portal's ways of printing nothing


def _worksite(row, info):
    """The row with its L10.12 fields read from tenderOtherInfo.tenderWorkItemDetails: pincode (six digits,
    the first not 0; an int is read as its digits), location (text, its whitespace collapsed, at most
    LOCATION_LIMIT characters) and worksite_read=True whatever they were. A blank or NA value is None and
    not unknown; anything else that does not fit is None and named in `unknown`."""
    work = _dig(info, "tenderWorkItemDetails")
    work = work if isinstance(work, dict) else {}
    found, unknown = {"worksite_read": True}, []
    pin = work.get("pincode")
    if type(pin) is int:
        pin = str(pin)
    if isinstance(pin, str) and pin.strip() not in _NONE:
        if _PIN.fullmatch(pin.strip()):
            found["pincode"] = pin.strip()
        else:
            unknown.append(("pincode", "malformed"))
    elif pin is not None and not isinstance(pin, str):
        unknown.append(("pincode", "not-text"))
    place = work.get("location")
    if place is not None:
        text, reason = _text(place)
        text = " ".join(text.split()) if text else text
        if reason == "empty" or text in _NONE:
            pass
        elif reason:
            unknown.append(("location", reason))
        elif len(text) > LOCATION_LIMIT:
            unknown.append(("location", "too-long"))
        else:
            found["location"] = text
    return replace(row, **found, unknown=row.unknown + tuple(unknown))


# L10.23 The documents a tender lists (names, kinds and sizes only; never a file, a signer or an id).

DETAIL_VERSION = 4  # 1: L10.12 (worksite_read); 2: L10.23 documents; 3: L10.31 tender_category, product_category, contract_form; 4: L10.35 terms. A stored detail below it is read once more.
DOC_LIMIT = 20  # documents kept per tender: nitDocuments first, then workItemDocuments, in published order
DOC_TEXT = 120  # characters of a description, a name or a kind
_DOC_SPACE = re.compile(r"[\t\n\r\x0b\x0c]")
_DOC_SIZE = re.compile(r"[0-9]{1,15}(?:\.[0-9]{1,6})?")


def _doc_text(value):
    """Text with control characters removed, its whitespace collapsed, cut to DOC_TEXT characters; "" for a non-text."""
    if not isinstance(value, str):
        return ""
    return " ".join(_BAD.sub("", _DOC_SPACE.sub(" ", value)).split())[:DOC_TEXT].rstrip()


def _doc_size(value):
    """A size in KB: a finite number >= 0 (a decimal string, an int or a float; never a bool), else None."""
    if isinstance(value, str) and _DOC_SIZE.fullmatch(value.strip()):
        value = float(value.strip())
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        return None
    return value


def _documents(row, info):
    """The row with its L10.23 fields: documents (nitDocuments as "NIT", then workItemDocuments as their documentType
    or "Document"; at most DOC_LIMIT; an entry that is no object or has no name is skipped; only description,
    name, kind and size are read), documents_blocked (only for docDownBlock exactly True) and detail_version."""
    found, docs = {"detail_version": DETAIL_VERSION}, []
    for key in ("nitDocuments", "workItemDocuments"):
        items = _dig(info, key)
        for item in items if isinstance(items, list) else ():
            if len(docs) >= DOC_LIMIT:
                break
            name = _doc_text(item.get("documentName")) if isinstance(item, dict) else ""
            if name:
                kind = "NIT" if key == "nitDocuments" else _doc_text(item.get("documentType")) or "Document"
                docs.append((kind, _doc_text(item.get("description")), name, _doc_size(item.get("docSize"))))
    if docs:
        found["documents"] = tuple(docs)
    if _dig(info, "docDownBlock") is True:
        found["documents_blocked"] = True
    return replace(row, **found)


# L10.31 The portal's own classification of a tender (coarse signals only).

CLASS_LIMIT = 80  # characters; a longer product category or form of contract is not believed
CATEGORIES = ("Works", "Goods", "Services")
_NONE_CLASS = _NONE + ("None",)  # the three L10.31 fields also print the word None


def _classification(row, info):
    """The row with its L10.31 fields: tender_category (tenderBasicDetails.tenderCategory, exactly Works, Goods or
    Services once stripped), product_category (tenderWorkItemDetails.productCategory) and contract_form
    (tenderBasicDetails.formOfContract), the last two as text with whitespace collapsed, at most CLASS_LIMIT
    characters. A blank, NA, N/A, - or None value, a missing section or a missing key is None and not unknown;
    anything else that does not fit is None and named in `unknown`."""
    basic, work = _dig(info, "tenderBasicDetails"), _dig(info, "tenderWorkItemDetails")
    basic, work = basic if isinstance(basic, dict) else {}, work if isinstance(work, dict) else {}
    found, unknown = {}, []
    value = basic.get("tenderCategory")
    if isinstance(value, str):
        if value.strip() in CATEGORIES:
            found["tender_category"] = value.strip()
        elif value.strip() not in _NONE_CLASS:
            unknown.append(("tender_category", "malformed"))
    elif value is not None:
        unknown.append(("tender_category", "not-text"))
    for name, section, key in (("product_category", work, "productCategory"), ("contract_form", basic, "formOfContract")):
        if section.get(key) is None:
            continue
        text, reason = _text(section[key])
        text = " ".join(text.split()) if text else text
        if reason == "empty" or text in _NONE_CLASS:
            pass
        elif reason:
            unknown.append((name, reason))
        elif len(text) > CLASS_LIMIT:
            unknown.append((name, "too-long"))
        else:
            found[name] = text
    return replace(row, **found, unknown=row.unknown + tuple(unknown))


# L10.35 The coded terms a tender detail prints (never an authority, an address, an officer, a name, a place or remarks).

TERMS_LIMIT = 60  # characters of a tender type, a payment mode or a contractor class
MAX_COVERS = 9
MAX_DAYS = 3650  # a period of work or a bid validity of more than ten years is not believed
MAX_CORRIGENDA = 999
_DIGITS = re.compile(r"[0-9]+", re.ASCII)


def _count(value, high):
    """(number, reason): an int (never a bool) or a string of ASCII digits, in 1..high; text in _NONE_CLASS is
    (None, None); anything else is (None, "malformed")."""
    if isinstance(value, str) and value.strip() in _NONE_CLASS:
        return None, None
    if type(value) is str and _DIGITS.fullmatch(value):
        value = int(value) if len(value) <= 12 else 0
    if type(value) is int and 1 <= value <= high:
        return value, None
    return None, "malformed"


def _terms(row, info):
    """The row with its L10.35 fields from tenderOtherInfo: tender_type, payment_mode (tenderBasicDetails.tenderType,
    .paymentMode) and contractor_class (tenderWorkItemDetails.tenderClass) as text, whitespace collapsed, at most
    TERMS_LIMIT characters; covers (tenderBasicDetails.noOfCovers, 1..MAX_COVERS), work_days (periodOfWork) and
    bid_validity_days (bidValidity), both 1..MAX_DAYS, as an int or a string of digits; prebid_meeting
    (tenderWorkItemDetails.preBidMeetingDate, else tenderCriticalDates.preBidMeetingDate) as a UTC stamp; corrigenda,
    the length of the tenderCorrigendums list (at most MAX_CORRIGENDA; nothing inside it is read). A blank, NA, N/A,
    - or None value, a missing section or a missing key is None and not unknown; anything else that does not fit is
    None and named in `unknown`."""
    basic, work = _dig(info, "tenderBasicDetails"), _dig(info, "tenderWorkItemDetails")
    basic, work = basic if isinstance(basic, dict) else {}, work if isinstance(work, dict) else {}
    found, unknown = {}, []
    for name, section, key in (("tender_type", basic, "tenderType"), ("payment_mode", basic, "paymentMode"),
                               ("contractor_class", work, "tenderClass")):
        if section.get(key) is None:
            continue
        text, reason = _text(section[key])
        text = " ".join(text.split()) if text else text
        if reason == "empty" or text in _NONE_CLASS:
            pass
        elif reason:
            unknown.append((name, reason))
        elif len(text) > TERMS_LIMIT:
            unknown.append((name, "too-long"))
        else:
            found[name] = text
    for name, section, key, high in (("covers", basic, "noOfCovers", MAX_COVERS), ("work_days", work, "periodOfWork", MAX_DAYS),
                                     ("bid_validity_days", work, "bidValidity", MAX_DAYS)):
        if section.get(key) is None:
            continue
        number, reason = _count(section[key], high)
        if reason:
            unknown.append((name, reason))
        elif number is not None:
            found[name] = number
    meeting = work.get("preBidMeetingDate")
    if meeting is None or (isinstance(meeting, str) and meeting.strip() in _NONE_CLASS):
        meeting = _dig(info, "tenderCriticalDates", "preBidMeetingDate")
    if meeting is not None and not (isinstance(meeting, str) and meeting.strip() in _NONE_CLASS):
        stamp, reason = ist_to_utc(meeting)
        if reason:
            unknown.append(("prebid_meeting", reason))
        elif stamp:
            found["prebid_meeting"] = stamp
    corrigenda = _dig(info, "tenderCorrigendums")
    if isinstance(corrigenda, list):
        if len(corrigenda) <= MAX_CORRIGENDA:
            found["corrigenda"] = len(corrigenda)
        else:
            unknown.append(("corrigenda", "too-many"))
    elif corrigenda is not None:
        unknown.append(("corrigenda", "not-list"))
    return replace(row, **found, unknown=row.unknown + tuple(unknown))


def read_detail(request, status, body, *, source_key, tenant):
    """One tender's detail. Its id must be the requested workItemId or nothing is accepted;
    tenderId is kept verbatim and orgChain becomes a trimmed chain.

    L10.03 adds the published values, each only as the portal printed it: estimate (tenderValue,
    and only when showTenderValue is exactly "true"; a zero is not shown, so None), emd
    (emdAmount), emd_exempt (emdExemptionAllowed "Yes" or "No"), fee (tenderFee) and processing
    (processingFee), whole rupees. An amount is digits with Indian or international comma
    grouping or none, optionally followed by .0 or .00; anything else, a value over 10**13
    included, is None and named in `unknown`. An absent key is None and not unknown. Nothing is
    computed: totalTenderFee is never read.

    L10.12 adds the work item's pincode and location (see _worksite) and worksite_read=True.
    L10.23 adds the published documents, documents_blocked and detail_version=DETAIL_VERSION (see _documents).
    L10.31 adds the portal's tender_category, product_category and contract_form (see _classification).
    L10.35 adds the coded terms: tender_type, covers, payment_mode, work_days, bid_validity_days, contractor_class,
    prebid_meeting and corrigenda (see _terms)."""
    base = _start(request, "detail", body, source_key, tenant)
    try:
        doc = _parse(status, body)
        info, dates = _dig(doc, "tenderDetails"), _dig(doc, "tenderOtherInfo", "tenderCriticalDates")
        _need(isinstance(info, dict) and isinstance(dates, dict), "detail-shape")
        _need(info.get("id") == dict(request.params)["workItemId"], "id-mismatch")
        item = {k: v for k, v in info.items() if k not in _DATES} | {
            k: dates[k] for k in _DATES if k in dates}
        other = _dig(doc, "tenderOtherInfo")
        rows = tuple(_terms(_classification(_documents(_worksite(_values(row, other), other), other), other), other) for row in _rows([item], _DETAIL, base))
    except _Refused as refused:
        return Outcome("unknown", "detail", refused.args, (), **base)
    return Outcome("rows", "detail", (), rows, **base)


# L02.04 Page one organisation's active list to its stated count.

_PAGE = (("work_item_id", "workItemId", "work_item", True), ("tender_id", "tenderId", "tender", True),
         ("reference", "tenderRefNo", "text", False), ("title", "tenderTitle", "text", False),
         ("org_chain", "orgDept", "chain", False), ("published", "publishDate", "date", False),
         ("closing", "closingDate", "date", False), ("opening", "openingDate", "date", False))


def read_page(request, status, body, *, source_key, tenant):
    """One orgwise page. It is empty_confirmed only for tendersCount 0 with an empty list."""
    base = _start(request, "orgwise", body, source_key, tenant)
    try:
        doc = _parse(status, body)
        items, count = _dig(doc, "frontEndLatestActiveTendersList"), _dig(doc, "tendersCount")
        _need(isinstance(items, list), "page-shape")
        _need(_int(count, 0, MAX_COUNT), "count-invalid")
        _need(bool(items) == (count > 0), "rows-contradict-count")
        rows = _rows(items, _PAGE, base)
    except _Refused as refused:
        return Outcome("unknown", "page", refused.args, (), **base)
    return Outcome("rows" if rows else "empty_confirmed", "page", (), rows, count=count, **base)


@dataclass(frozen=True)
class Listing:
    """One organisation's active list, paged in order at offsets 0, limit, 2*limit ... It is
    complete only when distinct tenderIds across its pages equal one unchanging tendersCount."""
    source_key: str
    tenant: str
    service: Service
    org: str
    limit: int = PAGE_LIMIT
    count: int | None = None
    pages: tuple = ()  # (offset, body_sha256) in order
    rows: tuple = ()  # distinct by tenderId; an exact repeat is counted once
    duplicates: int = 0
    reasons: tuple = ()  # why the list can no longer complete

    def __post_init__(self):
        _binding(self.source_key, self.tenant)
        if not (isinstance(self.service, Service) and _org(self.org) and _int(self.limit, 1, MAX_ROWS)):
            raise ValueError("a listing needs a Service, a top-level organisation and a limit of 1-1000")

    route = property(lambda self: self.service.base + ENDPOINTS["orgwise"][1])
    next_offset = property(lambda self: len(self.pages) * self.limit)
    settled = property(lambda self: bool(self.reasons) or (
        self.count is not None and self.next_offset >= self.count))
    complete = property(lambda self: self.settled and not self.reasons and len(self.rows) == self.count)

    def refusal(self, outcome):
        """Why a page cannot be applied, or None. A refused page changes nothing."""
        if not (isinstance(outcome, Outcome) and outcome.scope == "page"):
            return "not-an-organisation-page"
        if (outcome.source_key, outcome.tenant, outcome.route) != (self.source_key, self.tenant, self.route):
            return "other-source"
        params = dict(outcome.params)
        if (params.get("org"), params.get("limit")) != (self.org, self.limit):
            return "other-organisation-or-limit"
        if (params.get("offset"), outcome.body_sha256) in self.pages:
            return None  # a replay, applied once already
        if outcome.coverage == "unknown":
            return "page-unknown"
        if self.settled:
            return "listing-settled"
        return None if params.get("offset") == self.next_offset else "unexpected-offset"

    def add(self, outcome):
        """Apply the next page. Refused pages and replays return this listing unchanged."""
        if self.refusal(outcome) or (dict(outcome.params)["offset"], outcome.body_sha256) in self.pages:
            return self
        offset, count, page = self.next_offset, outcome.count, outcome.rows
        rows, duplicates, reasons = list(self.rows), self.duplicates, []
        if self.count is not None and count != self.count:
            reasons.append(f"tendersCount changed from {self.count} to {count} at offset {offset}")
        else:
            seen = {row.tender_id: row for row in rows}
            items = {row.work_item_id: row.tender_id for row in rows}
            for row in page:
                prior = seen.get(row.tender_id)
                if prior is not None and prior.content() == row.content():
                    duplicates += 1
                elif prior is not None or items.get(row.work_item_id, row.tender_id) != row.tender_id:
                    reasons.append(f"{row.tender_id} conflicts with an earlier row at offset {offset}")
                else:
                    seen[row.tender_id], items[row.work_item_id] = row, row.tender_id
                    rows.append(row)
                if not row.org_chain or row.org_chain[0] != self.org:
                    reasons.append(f"{row.tender_id} at offset {offset} is not listed under {self.org}")
            due = max(0, min(self.limit, count - offset))
            if len(page) > due or len(rows) > count:
                reasons.append(f"overshoot: {len(page)} rows at offset {offset} where {due} were due")
            elif len(page) < due and offset + self.limit < count:
                reasons.append(f"short non-final page: {len(page)} of {due} rows at offset {offset}")
            elif offset + self.limit >= count and len(rows) != count:
                reasons.append(f"{len(rows)} distinct tenderIds for tendersCount {count}")
        return replace(self, count=count if self.count is None else self.count, rows=tuple(rows),
                       pages=self.pages + ((offset, outcome.body_sha256),), duplicates=duplicates,
                       reasons=self.reasons + tuple(reasons))

    def to_bytes(self):
        return _canon(asdict(self))


# L02.05 Plan only allowlisted public requests.

def _asked(pace, listing):
    """Offsets of orgwise requests sent for this listing's organisation, one per request."""
    return [dict(request.params)["offset"] for request, _ in pace.sent
            if allowed(request) and request.endpoint == "orgwise" and request.url == listing.route
            and dict(request.params)["org"] == listing.org and dict(request.params)["limit"] == listing.limit]


def next_page(pace, listing, *, now, budget):
    """The next orgwise request for a listing, or None once the listing is settled (complete
    or unable to complete) or once `budget` requests were sent for its organisation."""
    if not _int(budget, 1, MAX_ROWS):
        raise ValueError("budget must be 1-1000 requests")
    if listing.settled or len(_asked(pace, listing)) >= budget:
        return None
    return plan(pace, listing.service, "orgwise", now=now, limit=listing.limit,
                offset=listing.next_offset, org=listing.org)


# Group check.

def verdict(listing, pace):
    """An organisation's list is complete only when its rows reconcile to tendersCount, every
    sent request stayed on the allowlist and its spacing, every page answers a sent request, and
    every row carries the source_key, tenant, route and body_sha256 of one of its pages."""
    reasons = list(listing.reasons)
    if not (reasons or listing.complete):
        reasons.append("pages remain" if not listing.settled else
                       f"{len(listing.rows)} distinct tenderIds for tendersCount {listing.count}")
    last = {}
    for request, at in pace.sent:
        if not allowed(request):
            reasons.append("a sent request is outside the public allowlist")
            continue
        if at < request.not_before or (request.host in last and at - last[request.host] < SPACING):
            reasons.append(f"requests to {request.host} broke the {SPACING:g} s spacing")
        last[request.host] = at
    asked = _asked(pace, listing)
    reasons += [f"page at offset {offset} answers no sent request"
                for offset, _ in listing.pages if offset not in asked]
    shas, binding = {sha for _, sha in listing.pages}, (listing.source_key, listing.tenant, listing.route)
    reasons += [f"row {row.tender_id} lacks its provenance" for row in listing.rows
                if (row.source_key, row.tenant, row.route) != binding or row.body_sha256 not in shas]
    return dict(complete=not reasons, reasons=tuple(dict.fromkeys(reasons)), count=listing.count,
                rows=len(listing.rows))
