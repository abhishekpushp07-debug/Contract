"""Extract appearances and publisher-declared navigation from one district page."""

from dataclasses import dataclass, field
from datetime import datetime
from hashlib import sha256
from html.parser import HTMLParser
import re
from urllib.parse import urljoin, urlsplit


ROUTE = re.compile(
    r"/(?:[a-z]{2}/)?(?P<section>(?:notice_category|past-notices)/(?:tenders|announcements)"
    r"|document-category/general-projects)(?:/page/(?P<page>[1-9][0-9]*))?/?"
)
MIXED_TITLE = re.compile(
    r"\b(?:tenders?|quotations?|procurement|bids?|auction|corrigendum|rfp|rfq|eoi)\b"
    r"|expression of interest|निविदा|नीलामी", re.I
)
CDN = "cdn.s3waas.gov.in"


def register(url):
    """Only match the supported listing paths. A home page can still expose links."""
    if not isinstance(url, str):
        raise ValueError("Expected a listing URL")
    return ROUTE.fullmatch(urlsplit(url).path)


def _url(base, href):
    """Reject ambiguous URL forms before resolution. Never dereference a URL."""
    if not isinstance(href, str) or not href or href.startswith(("#", "///")):
        return None
    if re.search(r"[\s\\\x00-\x1f\x7f]", href):
        return None
    try:
        raw = urlsplit(href)
        if raw.scheme and not raw.netloc:
            return None
        target = urlsplit(urljoin(base, href))
    except ValueError:
        return None
    if target.scheme != "https" or not re.fullmatch(r"[a-zA-Z0-9.-]+", target.netloc):
        return None
    if any(not part or part.startswith("-") or part.endswith("-") for part in target.netloc.split(".")):
        return None
    return target._replace(netloc=target.hostname, fragment="").geturl()


def _pointer(source, base, href, label):
    url = _url(base, href)
    if not href:
        status = "missing"
    elif not url or url == source:
        status = "invalid_or_self"
    elif urlsplit(url).hostname not in {urlsplit(source).hostname, CDN}:
        status = "outside_hosts"
    else:
        status = "pointer_only"
    return dict(label=label, status=status, url=url if status == "pointer_only" else None,
                href_sha256=sha256((href or "").encode()).hexdigest())


def _navigation(source, base, links):
    origin = urlsplit(source)
    candidates = {}
    for href, alternate in links:
        target = _url(base, href)
        if not target:
            continue
        parts = urlsplit(target)
        if parts.hostname != origin.hostname or parts.query:
            continue
        if parts.path.rstrip("/") == origin.path.rstrip("/"):
            continue
        match = register(target)
        if alternate and (match or parts.path.rstrip("/") == "/en"):
            priority, kind = 1, "english_alternate"
        elif not match:
            continue
        elif match["page"]:
            priority, kind = 3, "pagination"
        elif match["section"] == "past-notices/tenders":
            priority, kind = 0, "tender_archive"
        else:
            priority, kind = 2, match["section"]
        if target not in candidates or priority < candidates[target][0]:
            candidates[target] = priority, kind
    ordered = sorted(candidates, key=lambda url: candidates[url][0])
    return [dict(kind=candidates[url][1], url=url) for url in ordered]


def _text(chunks):
    return " ".join("".join(chunks).split())


@dataclass
class Cell:
    chunks: list = field(default_factory=list)
    links: list = field(default_factory=list)

    @property
    def text(self):
        return _text(self.chunks)


class DistrictHTML(HTMLParser):
    """Read flat tables. Ignore page chrome when extracting file declarations."""

    def __init__(self):
        super().__init__()
        self.tables = []
        self.links = []
        self.base = None
        self.visible = []
        self.depth = 0
        self.in_head = False
        self.ignored = 0
        self.cell = self.anchor = None
        self.warnings = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"style", "script", "template", "svg"}:
            self.ignored += 1
        if self.ignored:
            return
        if tag == "head":
            self.in_head = True
        elif tag == "base" and self.in_head and self.base is None and "href" in attrs:
            self.base = attrs["href"] or ""
        elif tag == "table":
            self.depth += 1
            if self.depth == 1:
                self.tables.append([])
            else:
                self.warnings.append("nested_table_skipped")
        elif self.depth == 1:
            table = self.tables[-1]
            if tag == "tr":
                table.append([])
                self.cell = self.anchor = None
            elif tag in {"th", "td"} and table:
                self.cell = Cell()
                self.anchor = None
                table[-1].append(self.cell)
            elif tag == "a" and self.cell:
                self.anchor = []
                self.cell.links.append((attrs.get("href"), self.anchor))
            elif tag in {"p", "br", "div"} and self.cell:
                self.cell.chunks.append(" ")
        elif not self.depth:
            if tag == "a":
                self.links.append((attrs.get("href"), False))
            elif tag == "link" and self.in_head:
                rel = (attrs.get("rel") or "").lower().split()
                language = (attrs.get("hreflang") or "").lower().split("-")[0]
                if "alternate" in rel and language == "en":
                    self.links.append((attrs.get("href"), True))

    def handle_endtag(self, tag):
        if self.ignored:
            if tag in {"style", "script", "template", "svg"}:
                self.ignored -= 1
            return
        if tag == "head":
            self.in_head = False
        elif tag == "table" and self.depth:
            self.depth -= 1
        elif self.depth == 1:
            if tag == "a":
                self.anchor = None
            if tag in {"td", "th", "tr"}:
                self.cell = self.anchor = None

    def handle_data(self, data):
        if self.ignored:
            return
        if self.depth == 1 and self.cell:
            self.cell.chunks.append(data)
            if self.anchor is not None:
                self.anchor.append(data)
        elif not self.depth and not self.in_head:
            self.visible.append(data)


def _date(printed):
    if not re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}", printed):
        return None
    try:
        return datetime.strptime(printed, "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None


def _appearance(cells, source, base, locator):
    files = [_pointer(source, base, href, _text(chunks)) for href, chunks in cells["file"].links]
    dates = {}
    flags = []
    for key in ("start date", "end date", "date"):
        if key in cells:
            printed = cells[key].text
            dates[key] = dict(printed=printed, iso=_date(printed))
            if dates[key]["iso"] is None:
                flags.append(f"unresolved_{key.replace(' ', '_')}")
    start = dates.get("start date", {}).get("iso")
    end = dates.get("end date", {}).get("iso")
    if start and end and end < start:
        flags.append("reversed_range")
    if not files or any(a["status"] != "pointer_only" for a in files):
        flags.append("unresolved_files")
    return dict(**locator, title=cells["title"].text,
                description=cells.get("description", Cell()).text, listing_dates=dates,
                bid_deadline=None, file_text=cells["file"].text, files=files, flags=flags)


def timestamp(value):
    if isinstance(value, str) and "T" in value:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is not None:
            return parsed
    raise ValueError("Capture time needs an ISO timestamp with offset")


def parse_page(data, source, observed_at=None):
    """Parse UTF-8 bytes. A page digest and table/row coordinates locate each record."""
    if not source or _url("", source) != source:
        raise ValueError("Expected a canonical HTTPS source URL")
    if observed_at is not None:
        timestamp(observed_at)
    parser = DistrictHTML()
    parser.feed(data.decode("utf-8-sig"))
    parser.close()
    base = source
    if parser.base:
        # Resolve relative declarations as written, but keep host checks tied to the source.
        base = _url(source, parser.base) or ""
        if not base:
            parser.warnings.append("unresolved_base")
    route = register(source)
    page = dict(source=source, observed_at=observed_at, sha256=sha256(data).hexdigest(),
                navigation=_navigation(source, base, parser.links), rows=[], excluded_mixed_rows=0,
                warnings=parser.warnings, status="navigation_only")
    if not route:
        return page
    section = route["section"]
    mixed = not section.endswith("/tenders")
    page["status"] = "unrecognized_layout"
    if parser.depth:
        page["warnings"].append("unclosed_table")
        return page
    if not parser.tables and "no notice matched this category" in _text(parser.visible).lower():
        page["status"] = "explicit_empty"
    for number, table in enumerate(parser.tables, 1):
        if not table:
            continue
        headers = [c.text.lower() for c in table[0]]
        if len(headers) != len(set(headers)) or not {"title", "file"}.issubset(headers):
            continue
        ranged = {"start date", "end date"}.issubset(headers)
        if not ranged and not (section == "document-category/general-projects" and "date" in headers):
            continue
        page["status"] = "recognized_table"
        for ordinal, row in enumerate(table[1:], 2):
            locator = dict(table=number, row=ordinal)
            if len(headers) != len(row) or not row[headers.index("title")].text:
                page["warnings"].append(f"table_{number}_row_{ordinal}_skipped")
                continue
            cells = dict(zip(headers, row))
            if mixed and not MIXED_TITLE.search(cells["title"].text):
                page["excluded_mixed_rows"] += 1
                continue
            page["rows"].append(_appearance(cells, source, base, locator))
    return page
