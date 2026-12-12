"""Read one bounded static listing and keep cell evidence even if projection fails."""
from hashlib import sha256
import json
import re
from xml.etree import ElementTree as ET

from adapter import Cell, Link, Page, Row, UnexpectedContent, Unreadable
from detail.readers import key
from detail.values import role
from rights.schema import canonical_origin
from validators.metadata import content_class


HTML, PDF = "text/html", "application/pdf"
REQUIRED = ("reference", "title", "deadline")
MONEY = ("estimate", "emd", "tender_fee", "processing_fee", "accepted_price")
_GATE = re.compile(r"\b(?:sign[ -]?in|log[ -]?in|captcha|authentication required|"
                   r"access denied|verify you are human|password)\b")
_DOWN = re.compile(r"\b(?:maintenance|temporarily unavailable|service unavailable)\b")
_ALIASES = {"language": "language", "documents": "documents", "deadline": "deadline",
            "status": "status"}


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _column(label, release):
    word = key(label)
    if release == 2 and word == "bid reference":
        return "reference"
    name = _ALIASES.get(word) or role(label)
    if name == "submission_end":
        return "deadline"
    return name or "extra:" + label


def matches(expected, declared, observed):
    return expected == declared == observed


def _check(condition):
    if not condition:
        raise Unreadable()


def _only(element, tag):
    _check(not (element.text or "").strip() and len(element) == 1)
    child = element[0]
    _check(child.tag == tag and not (child.tail or "").strip())
    return child


def _plain(element, tag):
    _check(element.tag == tag and not element.attrib and not (element.tail or "").strip())


def _children(element, tag):
    _check(not (element.text or "").strip() and len(element))
    for child in element:
        _plain(child, tag)


def _label(cell):
    _check(not len(cell) and key(cell.text or "") and len(cell.text) <= 128)
    return cell.text


def _link(cell, url, ordinal):
    link = _only(cell, "a")
    _check(set(link.attrib) == {"href"} and not len(link) and (link.text or "").strip())
    path = link.attrib["href"]
    _check(path.startswith("/") and len(path) <= 1024)
    try:
        canonical_origin(canonical_origin(url) + path)
    except ValueError as error:
        raise Unreadable() from error
    return Link(link.text, path, ordinal)


class Register:
    name = "drift-register"
    operations = ("listing",)
    pagination = False

    def __init__(self, status, mime, expected, release):
        self.status, self.mime, self.expected, self.release = status, mime, expected, release
        self.state = "unreadable"
        self.observed = self.structure = self.layout = None
        self.headers, self.columns, self.records = [], [], []

    def _reject(self, state):
        self.state = state
        raise UnexpectedContent()

    def parse(self, body, *, context, checkpoint):
        self.observed = content_class(body)
        if self.observed is None and re.match(rb"\s*<(main|form|h1|section)\b", body, re.I):
            self.observed = HTML
        if self.status in (401, 403):
            self._reject("access_boundary")
        if self.status != 200:
            self._reject("http_error")
        if not matches(self.expected, self.mime, self.observed):
            self._reject("class_mismatch")
        if self.expected == PDF:
            # A class check alone yields no adapter observations.
            self.state = "file_class_match"
            raise Unreadable()
        try:
            markup = body.decode("utf-8-sig")
            _check("<!" not in markup and "<?" not in markup and "/>" not in markup)
            root = ET.fromstring(markup)
        except (UnicodeError, ET.ParseError) as error:
            raise Unreadable() from error
        checkpoint()
        _check(sum(1 for _ in root.iter()) <= 8192)
        # Interstitial markers belong to page messages. A tender title may itself
        # describe maintenance services or a password manager.
        message = key(" ".join(node.text or "" for node in root.iter()
                               if node.tag not in ("td", "th", "a")))
        if _GATE.search(message) or any(t.tag in ("form", "input") for t in root.iter()):
            self._reject("access_boundary")
        if _DOWN.search(message):
            self._reject("maintenance")
        layout = []
        if root.tag == "html":
            _plain(root, "html")
            root = _only(root, "body")
            layout.append("html")
        if root.tag == "body":
            _plain(root, "body")
            layout.append("body")
            if len(root) != 1 or root[0].tag != "main":
                self._reject("missing_landmark")
            root = _only(root, "main")
        if root.tag != "main" or root.attrib != {"id": "tenders"}:
            self._reject("missing_landmark")
        layout.append("main#tenders")
        if len(root) == 1 and root[0].tag == "p":
            p = _only(root, "p")
            _plain(p, "p")
            _check(not len(p) and key(p.text or "") in ("no tenders found", "no results"))
            self.state, self.structure = "confirmed_empty", digest(layout + ["empty"])
            return Page((), "tenders", empty=True)
        if len(root) == 1 and root[0].tag == "section":
            root = _only(root, "section")
            _plain(root, "section")
            layout.append("section")
        table = _only(root, "table")
        _plain(table, "table")
        layout.append("table")
        if len(table) == 1 and table[0].tag == "tbody":
            table = _only(table, "tbody")
            _plain(table, "tbody")
            layout.append("tbody")
        _children(table, "tr")
        _check(len(table) <= 257 and 1 <= len(table[0]) <= 32)
        _children(table[0], "th")
        self.headers = [_label(cell) for cell in table[0]]
        self.columns = [_column(label, self.release) for label in self.headers]
        self.structure = digest([layout, self.headers])
        self.layout = digest([layout, self.columns])
        if len(set(self.columns)) != len(self.columns):
            self._reject("duplicate_column")
        rows, records, ordinal = [], [], 0
        for index, tr in enumerate(table[1:], 2):
            checkpoint()
            _children(tr, "td")
            _check(len(tr) == len(self.columns))
            cells, record = [], {}
            for td, name, label in zip(tr, self.columns, self.headers):
                value, files = td.text or "", ()
                if len(td):
                    _check(name == "documents")
                    ordinal += 1
                    link = _link(td, context.url, ordinal)
                    value, files = link.label, (link,)
                _check(len(value) <= 2048)
                if name == "documents":
                    _check(files or not value.strip())
                    record[name] = dict(label=value, path=files[0].href) if files else None
                else:
                    record[name] = value if value.strip() else None
                shared = {"reference": "raw_id", "title": "title", "documents": "documents"}
                cells.append(Cell(label, value, shared.get(name), files))
            records.append(record)
            rows.append(Row(index, tuple(cells)))
        self.records = records
        self.state = "listing" if records else "unconfirmed_empty"
        return Page(tuple(rows), "tenders")
