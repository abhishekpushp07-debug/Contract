"""A conservative reader for one flat HTML register and its detail pages."""
from html.parser import HTMLParser
import re

from .model import Cell, Link, Page, Row, UnexpectedContent, Unreadable


_NAMES = {
    "reference": "raw_id", "tender id": "raw_id", "bid number": "raw_id",
    "title": "title", "subject": "title", "work description": "title",
    "emd": "emd", "amount": "amount", "bid value": "amount", "city": "city",
    "lot": "lot", "corrigendum": "amendment", "documents": "documents",
    "file": "documents",
}


def _key(value):
    return " ".join(value.casefold().split())


_VOID = set("area base br col embed hr img input link meta param source track wbr".split())
_LOGIN = re.compile(r"(?:(?:please|portal|user|bidder|member|secure) )?"
                    r"(?:log ?in|sign ?in)(?: required| to continue| to view tenders)?[.!]?")
_MAINTENANCE = re.compile(r"(?:(?:the )?(?:site|system|website|portal|server|service) (?:is )?)?"
                          r"(?:(?:down for|under) )?(?:(?:scheduled|planned) )?"
                          r"maintenance(?: mode| in progress)?[.!]?")


def _hidden(tag, attrs):
    if tag in ("template", "noscript", "textarea", "iframe") or "hidden" in attrs:
        return True
    if _key(attrs.get("aria-hidden") or "") == "true":
        return True
    if {"hidden", "d-none", "visually-hidden"}.intersection((attrs.get("class") or "").split()):
        return True
    style = (attrs.get("style") or "").casefold()
    return re.search(r"(?:^|;)\s*(?:display\s*:\s*none|(?:content-)?visibility\s*:\s*(?:hidden|collapse))"
                     r"\s*(?:!\s*important\s*)?(?:;|$)", style)


def _check(condition):
    if not condition:
        raise Unreadable()


class _Register(HTMLParser):
    def __init__(self, checkpoint):
        super().__init__()
        self.checkpoint = checkpoint
        self.base = self.next_page = self.anchor = self.cell = self.row = None
        self.in_table = self.seen_table = self.login = self.empty = False
        self.headers = self.message = None
        self.hidden = []
        self.anchor_number = self.cells = 0
        self.rows = []

    def handle_starttag(self, tag, attrs):
        self.checkpoint()
        attributes = dict(attrs)
        _check(len(attrs) == len(attributes))
        if self.hidden or _hidden(tag, attributes):
            # Ignore hidden messages and forms, including ones inside hidden ancestors.
            # A hidden fragment within a cell makes the literal ambiguous.
            _check(not self.in_table and self.anchor is None)
            self.message = None
            if tag not in _VOID:
                self.hidden.append(tag)
            if tag == "a":
                _check(self.anchor_number < 512)
                self.anchor_number += 1
            return
        if tag == "input" and _key(attributes.get("type") or "") == "password":
            self.login = True
        if tag == "form" and any("login" in _key(attributes.get(k) or "")
                                 for k in ("action", "name", "id")):
            self.login = True
        if tag in ("p", "title", "h1") and not self.in_table:
            self.message = []
        elif tag == "base" and "href" in attributes:
            _check(self.base is None and attributes["href"])
            self.base = attributes["href"]
        elif tag == "table":
            _check(not self.seen_table)
            self.in_table = self.seen_table = True
        elif tag == "tr":
            _check(self.in_table and self.row is None)
            self.row = []
        elif tag in ("th", "td"):
            _check(self.row is not None and self.cell is None and len(self.row) < 64)
            _check(tag == ("th" if self.headers is None else "td"))
            _check(all(attributes.get(k, "1") == "1" for k in ("colspan", "rowspan")))
            self.cells += 1
            _check(self.cells <= 8192)
            self.cell = tag
            self.value, self.files = [], []
        elif tag == "a":
            _check(self.anchor is None and self.anchor_number < 512)
            self.anchor_number += 1
            self.anchor = attributes
            self.link_text = []
        elif tag in ("script", "style") and self.in_table:
            raise Unreadable()

    def handle_data(self, data):
        self.checkpoint()
        if self.message is not None:
            self.message.append(data)
        if self.cell:
            self.value.append(data)
        if self.anchor is not None:
            self.link_text.append(data)

    def _end_link(self):
        attrs = self.anchor
        _check(attrs is not None)
        self.anchor = None
        href = attrs.get("href")
        if not href:
            return
        label = "".join(self.link_text)
        if "next" in _key(attrs.get("rel") or "").split():
            _check(self.next_page is None and not self.in_table)
            index = attrs.get("data-page")
            if index is not None:
                _check(re.fullmatch("[1-9][0-9]{0,8}", index))
                index = int(index)
            self.next_page = Link(label, href, self.anchor_number, index)
        elif self.cell == "td":
            self.files.append(Link(label, href, self.anchor_number))

    def handle_endtag(self, tag):
        self.checkpoint()
        if self.hidden:
            if tag not in _VOID and tag == self.hidden[-1]:
                self.hidden.pop()
            return
        if tag in ("title", "p", "h1") and self.message is not None:
            words = _key("".join(self.message))
            self.message = None
            if _LOGIN.fullmatch(words):
                self.login = True
            if _MAINTENANCE.fullmatch(words):
                raise Unreadable()
            if tag == "p" and not self.in_table and words in ("no results", "no tenders found"):
                self.empty = True
        elif tag == "a":
            self._end_link()
        elif tag in ("th", "td"):
            _check(self.cell == tag and self.anchor is None)
            raw = "".join(self.value)
            if tag == "th":
                _check(raw.strip() and len(raw) <= 256)
                self.row.append(raw)
            else:
                _check(len(self.row) < len(self.headers))
                label = self.headers[len(self.row)]
                self.row.append(Cell(label, raw, _NAMES.get(_key(label)), tuple(self.files)))
            self.cell = None
        elif tag == "tr":
            _check(self.row and self.cell is None)
            if self.headers is None:
                self.headers = self.row
            else:
                _check(len(self.row) == len(self.headers) and len(self.rows) < 1024)
                self.rows.append(Row(len(self.rows) + 2, tuple(self.row)))
            self.row = None
        elif tag == "table":
            _check(self.in_table and self.row is None and self.headers)
            self.in_table = False

    def unexpected(self):
        return self.login

    def page(self):
        if self.unexpected():
            raise UnexpectedContent()
        _check(not self.in_table and self.anchor is None)
        return Page(tuple(self.rows), "register", self.empty, self.base, self.next_page)


class TableReader:
    """Release 2 understands the additional amount label 'Bid Value'."""

    name = "flat-register"
    operations = ("listing", "detail")
    release = 2
    mime = "text/html"
    pagination = True

    def parse(self, body, *, context, checkpoint):
        try:
            html = body.decode("utf-8-sig")
            if html.strip() and not html.lstrip().startswith("<"):
                raise UnexpectedContent()
            _check(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", html))
            reader = _Register(checkpoint)
            for offset in range(0, len(html), 4096):
                checkpoint()
                reader.feed(html[offset:offset + 4096])
            reader.close()
            return reader.page()
        except (UnicodeError, AssertionError) as error:
            raise Unreadable() from error
