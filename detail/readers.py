"""Readers for a two-column detail table and a paginated text NIT."""
from html import unescape
from html.entities import html5
import re

from adapter import Cell, Page, Row, UnexpectedContent, Unreadable


_GATE = re.compile(r"\b(?:log ?in|sign ?in|captcha|access denied|service unavailable|"
                   r"maintenance mode|authentication required|verify you are human)\b")
_ROW = re.compile(r"<tr>\s*<th>([^<]{1,256})</th>\s*<td>([^<]{0,8192})</td>\s*</tr>\s*",
                  re.I | re.ASCII)
_ENTITY = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")


def key(text):
    return " ".join(text.casefold().split())


def _check(condition):
    if not condition:
        raise Unreadable()


def _content(text):
    if _GATE.search(key(text)):
        raise UnexpectedContent()
    _check(not re.search(r"[\x00-\x08\x0b\x0e-\x1f\x7f-\x9f\ufffd]", text))
    return text


def _decode(value):
    # Require complete entities. Malformed references cannot silently erase digits.
    def replace(match):
        entity = match[0]
        if entity.startswith("&#"):
            number = int(entity[3:-1], 16) if entity[2] in "xX" else int(entity[2:-1])
            _check(0 < number <= 0x10ffff and not 0xd800 <= number <= 0xdfff)
            decoded = chr(number)
            _check(decoded == unescape(entity))
            return decoded
        _check(entity[1:] in html5)
        return html5[entity[1:]]

    _check("&" not in _ENTITY.sub("", value))
    return _content(_ENTITY.sub(replace, value))


def _text(body):
    try:
        return _content(body.decode("utf-8-sig"))
    except UnicodeError as error:
        raise Unreadable() from error


class DetailReader:
    """Pivot the original ordered rows to one adapter observation for ID checks."""

    name = "tender-detail"
    operations = ("detail",)
    release = 1
    mime = "text/html"
    pagination = False

    def parse(self, body, *, context, checkpoint):
        page = _text(body).strip()
        if not page.startswith("<"):
            raise UnexpectedContent()
        # A deliberately narrow static grammar. Reject scripts, hidden content,
        # attributes, stray text, nested tables and incomplete closing tags.
        for tag in ("html", "body", "table", "tbody"):
            start, end = f"<{tag}>", f"</{tag}>"
            if page[:len(start)].lower() == start:
                _check(page[-len(end):].lower() == end)
                page = page[len(start):-len(end)].strip()
            else:
                _check(tag != "table")
        cells = []
        position = 0
        while position < len(page):
            checkpoint()
            row = _ROW.match(page, position)
            _check(row and len(cells) < 128)
            label, raw = _decode(row[1]), _decode(row[2])
            _check(key(label))
            # The common register's money convention must not infer a currency here.
            name = {"tender id": "raw_id", "title": "title", "tender title": "title"}.get(key(label))
            cells.append(Cell(label, raw, name))
            position = row.end()
        return Page((Row(1, tuple(cells)),), "detail")


class NoticeReader:
    """Each UTF-8 page has its own notice heading and exact tender ID."""

    name = "notice-text"
    operations = ("detail",)
    release = 1
    mime = "text/plain"
    pagination = False

    def parse(self, body, *, context, checkpoint):
        pages = _text(body).split("\f")
        _check(len(pages) <= 128)
        cutoff = None
        for page, section in enumerate(pages, 1):
            checkpoint()
            lines = section.splitlines()
            _check(len(lines) in (2, 3) and lines[0] == "Notice Inviting Tender")
            identifier = "Tender ID: "
            _check(lines[1] == identifier + context.official_id)
            if len(lines) == 3:
                prefix = "Submission End: "
                _check(cutoff is None and lines[2].startswith(prefix) and len(lines[2]) <= 256)
                cutoff = Row(page, (Cell("Heading", lines[0], "title"),
                                    Cell("Tender ID", lines[1][len(identifier):], "raw_id"),
                                    Cell("Submission End", lines[2][len(prefix):])))
        _check(cutoff is not None)
        return Page((cutoff,), "nit")
