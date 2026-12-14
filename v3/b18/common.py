"""B18 shared helpers: digests, stable rejections, Kannada-aware folding, IST clocks, a page reader and a ledger."""
import hashlib
import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from identity.model import comparison  # reuse the printed-reference slash-spacing rule
from values.fields import _DIGITS  # reuse the repository's Devanagari digit table

SYNTHETIC = True
IST = ZoneInfo("Asia/Kolkata")
KANNADA_DIGITS = str.maketrans("೦೧೨೩೪೫೬೭೮೯", "0123456789")
__all__ = ["IST", "SYNTHETIC", "Ledger", "PageReader", "Rejected", "after_days", "canon", "destination", "digest",
           "digits", "fold", "ist", "ist_date", "ref", "sha"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def digits(text):
    """B18 NFC text with Kannada and Devanagari digits read as ASCII digits."""
    return unicodedata.normalize("NFC", text or "").translate(KANNADA_DIGITS).translate(_DIGITS)


def fold(text):
    """B18 Compare labels after digit, case, punctuation and whitespace folding."""
    return " ".join(re.sub(r"[,.;:()\-–]", " ", digits(text).casefold()).split())


def ref(text):
    """B18 Compare printed references with the repository's slash-spacing rule after digit folding."""
    return comparison(digits(text))


def destination(url):
    """B18 Normalise a menu destination; '#'/empty is blank and a URL without scheme or host is malformed."""
    raw = (url or "").strip()
    if raw in ("", "#") or raw.startswith("#") or raw.lower().startswith("javascript:"):
        return "blank", None
    parts = urlsplit(raw)
    if parts.scheme not in ("http", "https") or not parts.hostname or " " in raw:
        return "malformed", raw
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if k != "lang"])
    path = parts.path.rstrip("/") or "/"
    return "url", urlunsplit(("https", parts.hostname.lower(), path, query, ""))


def ist(text):
    """B18 Read a printed dd-mm-yyyy HH:MM (any of - / . separators) as an Asia/Kolkata ISO minute."""
    found = re.fullmatch(r"\s*(\d{1,2})[./-](\d{1,2})[./-](\d{4})[ ,]+(\d{1,2})[:.](\d{2})\s*(?:hrs?\.?|IST)?\s*",
                         digits(text), re.I)
    if not found:
        raise Rejected("unreadable-clock", text=text)
    d, m, y, hh, mm = (int(g) for g in found.groups())
    return datetime(y, m, d, hh, mm, tzinfo=IST).isoformat(timespec="minutes")


def ist_date(text):
    found = re.fullmatch(r"\s*(\d{1,2})[./-](\d{1,2})[./-](\d{4})\s*", digits(text))
    if not found:
        raise Rejected("unreadable-date", text=text)
    d, m, y = (int(g) for g in found.groups())
    return date(y, m, d).isoformat()


def after_days(day, days):
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


class Rejected(ValueError):
    """A control refused its input; `reason` is a stable code and `detail` names the affected IDs."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


class PageReader(HTMLParser):
    """B18 Collect rendered tables, classed text, script tags and the app-root body from one saved page."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.tables, self.classed, self.scripts, self.anchors = [], {}, 0, []
        self.root_depth, self.root_text, self._depth = None, [], 0
        self._row, self._cell, self._class, self._href, self._in_script = None, None, [], None, False
        self.feed(html or "")
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self._depth += 1
        if tag == "script":
            self.scripts += 1
            self._in_script = True
        if a.get("id") == "app-root" and self.root_depth is None:
            self.root_depth = self._depth
        self._class.append(a.get("class"))
        if tag == "table":
            self.tables.append({"headers": [], "rows": []})
        elif tag == "tr" and self.tables:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = [tag, []]
        elif tag == "a":
            self._href = [a.get("href", ""), []]

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_script = False
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append((self._cell[0], " ".join("".join(self._cell[1]).split())))
            self._cell = None
        elif tag == "tr" and self._row is not None and self.tables:
            kinds = {k for k, _ in self._row}
            texts = [t for _, t in self._row]
            if kinds == {"th"}:
                self.tables[-1]["headers"] = texts
            elif texts:
                self.tables[-1]["rows"].append(texts)
            self._row = None
        elif tag == "a" and self._href is not None:
            self.anchors.append((self._href[0], " ".join("".join(self._href[1]).split())))
            self._href = None
        if self.root_depth is not None and self._depth == self.root_depth:
            self.root_depth = -1
        if self._class:
            self._class.pop()
        self._depth -= 1

    def handle_data(self, data):
        if self._in_script:
            return
        if self._cell is not None:
            self._cell[1].append(data)
        if self._href is not None:
            self._href[1].append(data)
        for name in filter(None, self._class):
            self.classed.setdefault(name, []).append(data.strip())
        if self.root_depth not in (None, -1) and data.strip():
            self.root_text.append(data.strip())

    def text(self, name):
        return " ".join(t for t in self.classed.get(name, []) if t)


class Ledger:
    """Append-only JSON-lines receipts keyed by ID; an identical replay writes nothing."""

    def __init__(self, path_):
        self.path = Path(path_)

    def rows(self):
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    def put(self, key, record):
        body = digest(record)
        for row in self.rows():
            if row["key"] == key:
                return "duplicate" if row["digest"] == body else "conflict"
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(canon({"key": key, "digest": body, "record": record}).decode("utf-8") + "\n")
        return "written"

    def bytes(self):
        return self.path.read_bytes() if self.path.exists() else b""
