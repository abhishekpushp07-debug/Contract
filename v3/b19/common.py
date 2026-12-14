"""B19 shared helpers: canonical digests, stable rejections, receipts, date readers and a small HTML table reader."""
import hashlib
import json
import re
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from identity.model import comparison  # reuse the printed-reference slash-spacing rule

SYNTHETIC = True
FULL_ID = re.compile(r"(?<![\w])(\d{4})_([A-Z][A-Z0-9]*)_(\d+)_(\d+)(?![\w])")
__all__ = ["FULL_ID", "SYNTHETIC", "Ledger", "Rejected", "canon", "comparison", "digest", "dmy", "dmy_time", "later",
           "fold", "host", "plus_days", "sha", "tables", "options", "anchors", "visible_text"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def host(url):
    """B19 The full lower-case hostname of a link."""
    return (urlsplit(url or "").hostname or "").lower().rstrip(".")


def fold(text):
    """B19 Compare labels after case, ampersand, punctuation and whitespace folding (labels are stored unmodified)."""
    text = (text or "").casefold().replace("&", " and ")
    text = re.sub(r"[^\w]+", " ", text)
    return " ".join(text.split())


_DMY = re.compile(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-](\d{4})(?!\d)")
_DMY_TIME = re.compile(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-](\d{4})(?:\D{1,12}?(\d{1,2})[:.](\d{2}))?")


def dmy(text):
    """B19 Every printed day-month-year date in a string, in reading order, as ISO dates."""
    return [date(int(y), int(m), int(d)).isoformat() for d, m, y in _DMY.findall(text or "")]


def dmy_time(text):
    """B19 The first printed date with an optional clock time, as YYYY-MM-DD or YYYY-MM-DDTHH:MM."""
    m = _DMY_TIME.search(text or "")
    if not m:
        return None
    day = date(int(m[3]), int(m[2]), int(m[1])).isoformat()
    return day if m[4] is None else "%sT%02d:%s" % (day, int(m[4]), m[5])


def plus_days(iso_day, days):
    return (date.fromisoformat(iso_day[:10]) + timedelta(days=days)).isoformat()


def later(a, b):
    """B19 True when ISO instant/day a is strictly after b (day-only values compare at midnight)."""
    return datetime.fromisoformat(a if "T" in a else a + "T00:00") > datetime.fromisoformat(
        b if "T" in b else b + "T00:00")


class Rejected(ValueError):
    """B19 A control refused its input; `reason` is a stable code and `detail` names the affected IDs."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


class Ledger:
    """B19 Append-only JSON-lines receipts keyed by ID; an identical replay writes nothing."""

    def __init__(self, path):
        self.path = Path(path)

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


_SKIP = {"script", "style", "template", "noscript"}


class _Reader(HTMLParser):
    """B19 Collect tables (rows of cells with text and anchors), select options, anchors and visible text."""

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.tables, self.options, self.anchors, self.text = [], [], [], []
        self._stack_tables = []
        self._row = self._cell = self._anchor = self._option = None
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in _SKIP:
            self._skip += 1
        elif tag == "table":
            self._stack_tables.append([])
        elif tag == "tr" and self._stack_tables:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = {"tag": tag, "text": [], "links": [], "class": a.get("class", "")}
        elif tag == "a" and a.get("href") is not None:
            self._anchor = {"href": urljoin(self.base, a["href"]), "text": []}
        elif tag == "option":
            self._option = {"value": a.get("value"), "label": []}
        elif tag == "br" and self._cell is not None:
            self._cell["text"].append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag == "a" and self._anchor is not None:
            link = {"href": self._anchor["href"], "text": " ".join("".join(self._anchor["text"]).split())}
            self.anchors.append(link)
            if self._cell is not None:
                self._cell["links"].append(link)
            self._anchor = None
        elif tag in ("td", "th") and self._cell is not None:
            self._cell["text"] = " ".join("".join(self._cell["text"]).split())
            self._row.append(self._cell)
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self._stack_tables[-1].append(self._row)
            self._row = None
        elif tag == "table" and self._stack_tables:
            self.tables.append(self._stack_tables.pop())
        elif tag == "option" and self._option is not None:
            self.options.append({"value": self._option["value"], "label": "".join(self._option["label"])})
            self._option = None

    def handle_data(self, data):
        if self._skip:
            return
        self.text.append(data)
        for sink in (self._cell, self._anchor):
            if sink is not None:
                sink["text"].append(data)
        if self._option is not None:
            self._option["label"].append(data)


def _read(html, base=""):
    reader = _Reader(base)
    reader.feed(html)
    reader.close()
    return reader


def tables(html, base=""):
    return _read(html, base).tables


def options(html):
    return _read(html).options


def anchors(html, base=""):
    return _read(html, base).anchors


def visible_text(html):
    return " ".join(" ".join(_read(html).text).split())
