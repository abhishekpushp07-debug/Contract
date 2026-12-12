"""Collect printed anchors and dated table rows from one saved HTML page."""
from dataclasses import dataclass
from html.parser import HTMLParser
import re

from adapter import Cell, Link, Page, Row, UnexpectedContent, Unreadable
from network.policy import Blocked, parse
from rights.schema import canonical_origin


_VOID = set("area base br col embed hr img input link meta param source track wbr".split())
_INERT = set("script style template iframe noscript textarea select svg canvas object".split())
_SECRET = re.compile(r"://|//\S|\?[\w.-]+=|(?:token|password|cookie|authorization|api_key)\s*[:=]", re.I)
_CHALLENGE = re.compile(
    r"\b(?:log[ -]?in (?:required|to continue)|sign[ -]?in (?:required|to continue)|"
    r"captcha|access denied|authentication required|verify you are human|under maintenance)\b", re.I)
_LOGIN = re.compile(r"(?:(?:user|portal|member|bidder|secure) )?(?:log[ -]?in|sign[ -]?in)[.!]?")
# These cues can veto a branch. They are never used to discover a route.
_FOREIGN = re.compile(
    r"(?<!\w)(?:recruitments?|jobs?|vacanc(?:y|ies)|careers?|employment|hiring|interviews?|"
    r"scholarships?|admissions?|elections?|press releases?|news|events?|announcements?|"
    r"circulars?|tourism|भर्ती|भरती|रोजगार|रिक्तियां|रिक्तियाँ|नियुक्ति|चुनाव)(?!\w)", re.I)
_SECTIONS = set("article aside body details div fieldset footer li main nav section table".split())
_HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6,
             "legend": 1, "summary": 1, "caption": 1}
_HEADERS = {
    "title": {"title", "subject", "notice title", "शीर्षक", "विषय"},
    "end": {"end date", "last date", "closing date", "अंतिम तिथि", "समाप्ति तिथि", "अंतिम तारीख"},
    "start": {"start date", "प्रारंभ तिथि", "प्रारंभ दिनांक"},
    "description": {"description", "विवरण"},
    "file": {"file", "files", "document", "फ़ाइल", "फाइल"},
    "status": {"status", "स्थिति"},
}


def normalize(value):
    return " ".join(value.casefold().split())


def foreign(value):
    return bool(_FOREIGN.search(normalize(re.sub(r"[-_/]+", " ", value))))


def column(value):
    return next((k for k, names in _HEADERS.items() if normalize(value) in names), None)


def _check(condition):
    if not condition:
        raise Unreadable()


def _hidden(tag, attrs):
    if tag in _INERT or "hidden" in attrs or "inert" in attrs:
        return True
    if tag in ("details", "dialog") and "open" not in attrs:
        return True
    if normalize(attrs.get("aria-hidden", "")) == "true":
        return True
    classes = normalize(attrs.get("class", "")).split()
    if {"hidden", "d-none", "visually-hidden", "sr-only", "screen-reader-text", "hide"}.intersection(classes):
        return True
    style = re.sub(r"/\*.*?\*/|\s", "", attrs.get("style", "").casefold(), flags=re.S)
    return re.search(r"(?:^|;)(?:display:none|(?:content-)?visibility:(?:hidden|collapse)|"
                     r"opacity:0(?:\.0+)?)(?:!important)?(?:;|$)", style)


def _destination(source, href):
    # Check the *unresolved* locator first. Joining can erase dot segments.
    if href in (None, "", "#"):
        return "control"
    if href.startswith("//") or "?" in href:
        return "unsupported_link"
    try:
        if ":" in href:
            canonical_origin(href)
        target = parse(href, 2048, previous=source)
        if target.origin != source.origin:
            return "outside_origin"
        if target.path == source.path:
            return "self_link"
        return ""
    except (Blocked, ValueError):
        return "unsupported_link"


@dataclass
class Frame:
    tag: str
    hidden: bool
    owner: int | None = None
    heading: list | None = None
    rank: int = 0
    foreign_label: bool = False
    blocked_level: int = 0
    identifier: str = ""
    labelled_by: tuple = ()

    def start_section(self, rank, unrelated):
        # A subordinate heading cannot cancel an enclosing Recruitment section.
        if not self.blocked_level or rank <= self.blocked_level:
            self.blocked_level = rank if unrelated else 0


class _Board(HTMLParser):
    capture_cells = False

    def __init__(self, context, checkpoint):
        super().__init__()
        self.context, self.checkpoint = context, checkpoint
        self.source = parse(context.url, 2048)
        self.root = Frame("fragment", False)
        self.labels = {}
        self.stack, self.rows = [], []
        self.ordinal = self.tables = self.tags = self.cells = 0
        self.link = self.table = self.row = self.cell = None

    def handle_starttag(self, tag, attrs):
        self.checkpoint()
        self.tags += 1
        _check(self.tags <= 24000 and len(self.stack) < 96 and len(attrs) <= 96)
        attributes = {}
        for key, value in attrs:
            if key in attributes:
                _check(key == "class")
                value = attributes[key] + " " + (value or "")
            attributes[key] = value or ""
        # Reject all base overrides, including those appearing after an anchor.
        _check(tag != "base" or "href" not in attributes)
        if tag == "a":
            self.ordinal += 1
            _check(self.ordinal <= 1024 and self.link is None)
        hidden = bool((self.stack and self.stack[-1].hidden) or _hidden(tag, attributes))
        if tag not in _VOID:
            self.stack.append(Frame(tag, hidden))
        if hidden:
            return
        if tag not in _VOID:
            frame = self.stack[-1]
            frame.identifier = attributes.get("id", "")
            frame.labelled_by = tuple(attributes.get("aria-labelledby", "").split())
            _check(len(frame.labelled_by) <= 8)
            frame.foreign_label = any(foreign(value) for key, value in attributes.items()
                                      if key in ("aria-label", "aria-labelledby", "title", "id",
                                                 "class", "data-category"))
            if tag in _HEADINGS or tag == "title" or attributes.get("role") == "heading":
                frame.heading = []
                level = attributes.get("aria-level", "2")
                frame.rank = _HEADINGS.get(tag, int(level) if re.fullmatch("[1-6]", level) else 2)
            elif frame.identifier and tag in ("span", "label", "strong", "button", "p"):
                frame.heading = []
        if ((tag == "input" and normalize(attributes.get("type", "")) == "password")
                or (tag == "form" and any("login" in normalize(attributes.get(key, ""))
                                          for key in ("action", "name", "id")))):
            raise UnexpectedContent()
        for key in ("tenant", "selector", "source_key"):
            attribute = "data-" + key.replace("_", "-")
            if attribute in attributes:
                _check(attributes[attribute] == getattr(self.context, key))
        if tag in ("a", "table"):
            _check(not any(frame.tag in ("head", "title") for frame in self.stack))
        if tag == "a" and (self.table is None or self.capture_cells and self.cell is not None):
            self.link = attributes, []
        elif tag == "table":
            _check(self.table is None and self.link is None)
            self.tables += 1
            self.table = []
        elif tag == "tr" and self.table is not None:
            _check(self.row is None)
            self.row = []
        elif tag in ("th", "td") and self.table is not None:
            self.cells += 1
            _check(self.cells <= 4096 and self.row is not None and self.cell is None and len(self.row) < 32)
            self.cell = tag, attributes, []
        elif tag == "br":
            self.handle_data("\n")

    def handle_data(self, data):
        self.checkpoint()
        if self.stack and self.stack[-1].hidden:
            return
        if _CHALLENGE.search(data) or (self.link is None and _LOGIN.fullmatch(normalize(data))):
            raise UnexpectedContent()
        for frame in reversed(self.stack):
            if frame.heading is not None:
                frame.heading.append(data)
                if frame.rank:
                    break
        if self.link is not None:
            self.link[1].append(data)
        if self.cell is not None:
            self.cell[2].append(data)

    def handle_endtag(self, tag):
        self.checkpoint()
        if tag in _VOID:
            return
        # Ignore stray layout closes only outside evidence and hidden subtrees.
        if not self.stack or tag != self.stack[-1].tag:
            _check(not self.link and self.table is None and not any(f.hidden for f in self.stack)
                   and tag not in ("a", "li", "ul", "ol", "table"))
            return
        frame = self.stack.pop()
        if frame.hidden:
            return
        if frame.heading is not None:
            label = "".join(frame.heading)
            unrelated = frame.foreign_label or foreign(label)
            if frame.identifier:
                self.labels[frame.identifier] = unrelated or self.labels.get(frame.identifier, False)
            if frame.rank and _LOGIN.fullmatch(normalize(label)):
                raise UnexpectedContent()
            if frame.rank and tag != "title":
                owner = next((f for f in reversed(self.stack) if f.tag in _SECTIONS), self.root)
                owner.start_section(frame.rank, unrelated)
        if tag == "a" and self.link is not None:
            self._anchor(frame)
        elif tag in ("th", "td") and self.cell is not None:
            kind, attrs, parts = self.cell
            self.row.append((kind, attrs, "".join(parts)))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == "table":
            if not self._outside(frame):
                self._listing()
            self.table = None

    def _append(self, cells):
        self.rows.append(Row(len(self.rows) + 1, tuple(cells)))

    def _outside(self, frame):
        # Unresolved ARIA references cannot establish the active branch.
        return self.root.blocked_level or any(
            f.foreign_label or f.blocked_level or any(self.labels.get(key, True) for key in f.labelled_by)
            for f in (*self.stack, frame))

    def _anchor(self, frame):
        attrs, parts = self.link
        self.link = None
        label = "".join(parts)
        _check(len(label) <= 1024)
        if not label.strip() or _SECRET.search(label):
            return
        containers = [f for f in self.stack if f.tag == "li"]
        parent = (containers[-2].owner or -1) if len(containers) >= 2 else None
        if containers:
            containers[-1].owner = self.ordinal
        href = attrs.get("href")
        reason = _destination(self.source, href)
        if "download" in attrs or "onclick" in attrs or normalize(attrs.get("aria-disabled", "")) == "true":
            reason = "unsupported_link"
        if self._outside(frame):
            reason = "unrelated_branch"
        links = () if reason else (Link(label, href, self.ordinal),)
        # The adapter's row key is a local position, never an official tender ID.
        self._append([Cell("Anchor", str(self.ordinal), "raw_id"),
                      Cell("Label", label, "title", links),
                      Cell("Parent", str(parent or "")), Cell("Issue", reason)])

    def _listing(self):
        if not self.table:
            return
        headers = [raw for _, _, raw in self.table[0]]
        names = [column(value) for value in headers]
        if not {"title", "end"} <= set(names):
            return
        known = [name for name in names if name]
        _check(len(known) == len(set(known)) and len(self.table) <= 257)
        for i, row in enumerate(self.table, 1):
            self.checkpoint()
            _check(len(row) == len(headers))
            cells = [Cell("Position", f"{self.tables}:{i}", "raw_id")]
            for j, (kind, attrs, value) in enumerate(row):
                _check(kind == ("th" if i == 1 else "td")
                       and all(attrs.get(k, "1") == "1" for k in ("colspan", "rowspan"))
                       and len(value) <= (128 if i == 1 else 8192) and not _SECRET.search(value))
                cells.append(Cell(headers[j], value, "title" if names[j] == "title" else None))
            if i > 1:
                self._append(cells)


class DistrictReader:
    parser = _Board
    name, release, mime = "district-board", 1, "text/html"
    operations, pagination = ("listing",), False

    def parse(self, body, *, context, checkpoint):
        try:
            html = body.decode("utf-8-sig")
            if not html.lstrip().startswith("<"):
                raise UnexpectedContent()
            _check(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", html))
            reader = self.parser(context, checkpoint)
            for offset in range(0, len(html), 8192):
                checkpoint()
                reader.feed(html[offset:offset + 8192])
            reader.close()
            _check(reader.link is None and reader.table is None
                   and not any(f.tag in ("a", "li", "ul", "ol") or f.hidden for f in reader.stack))
            return Page(tuple(reader.rows), "district")
        except (UnicodeError, AssertionError, Blocked) as exc:
            raise Unreadable() from exc
