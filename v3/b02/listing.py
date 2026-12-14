"""B02 group 3 controls: inconclusive pages, mixed-script text, column mapping, detail links and zero results."""
from html.parser import HTMLParser
import re
import unicodedata

from network.policy import Blocked, parse
from nic.reader import _NAMES, _key, _prompt  # reuse the NIC column vocabulary and session/access prompts

from v3.b02.common import sha256

EXTRA_LABELS = {"tender no.": "tender_reference", "tender number": "tender_reference"}
PAGER = re.compile(r"\bpage (\d+) of (\d+)\b")


class _Reader(HTMLParser):
    """B02.11 Collect headings, tables (cells keep <br> breaks and hrefs), text outside tables and login markers."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.headings, self.tables, self.visible = [], [], []
        self.login = False
        self._heading = self._table = self._row = self._cell = None
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "input" and a.get("type", "").lower() == "password":
            self.login = True
        elif tag == "form" and "login" in " ".join(a.get(k, "").lower() for k in ("id", "name", "action", "class")):
            self.login = True
        elif tag in ("h1", "h2", "h3", "caption"):
            self._heading = []
        elif tag == "table":
            self._table = []
        elif tag == "tr" and self._table is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = {"text": [], "links": [], "header": tag == "th"}
        elif tag == "br" and self._cell is not None:
            self._cell["text"].append("\n")
        elif tag == "a" and self._cell is not None and "href" in a:
            self._cell["links"].append(a["href"])

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip -= 1
        elif tag in ("h1", "h2", "h3", "caption") and self._heading is not None:
            self.headings.append(" ".join("".join(self._heading).split()))
            self._heading = None
        elif tag in ("td", "th") and self._cell is not None:
            self._row.append(dict(self._cell, text="".join(self._cell["text"])))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self._table.append(self._row)
            self._row = None
        elif tag == "table" and self._table is not None:
            self.tables.append(self._table)
            self._table = None

    def handle_data(self, data):
        if self._skip:
            return
        if self._heading is not None:
            self._heading.append(data)
        if self._cell is not None:
            self._cell["text"].append(data)
        elif self._table is None:
            self.visible.append(data)


def read_page(body, charset="utf-8"):
    reader = _Reader()
    reader.feed(body.decode(charset))
    reader.close()
    return reader


def _register(page):
    """B02.13 First table whose header row names a title and a tender reference or ID."""
    for table in page.tables:
        if not table or not all(c["header"] for c in table[0]):
            continue
        names = [_NAMES.get(_key(c["text"])) or EXTRA_LABELS.get(_key(c["text"])) for c in table[0]]
        if "title" in names and {"tender_reference", "raw_id"} & set(names):
            return names, table[1:]
    return None, []


def _inconclusive(reason, pager=None):
    return {"outcome": "inconclusive", "reason": reason, "coverage": "unknown", "rows": 0, "pager": pager}


def classify_page(status, body, profile):
    """B02.11 Session or login signals first; then a register heading plus valid rows or the official empty marker."""
    if status != 200:
        return _inconclusive(f"http-{status}")
    page = read_page(body)
    visible = " ".join(" ".join(page.visible).split())
    match = PAGER.search(visible.casefold())
    pager = [int(match.group(1)), int(match.group(2))] if match else None
    signal = _prompt([visible])
    if signal:
        return _inconclusive(signal, pager)
    if page.login:
        return _inconclusive("login-form", pager)
    names, rows = _register(page)
    if profile["heading"] not in page.headings:
        return _inconclusive("empty-shell", pager)
    if rows:
        if any(len(r) != len(names) for r in rows):
            return _inconclusive("row-structure", pager)
        return {"outcome": "listing", "reason": None, "coverage": "observed", "rows": len(rows), "pager": pager}
    if profile["empty_marker"] in visible:
        return {"outcome": "empty-marker", "reason": None, "coverage": "observed", "rows": 0, "pager": pager}
    return _inconclusive("empty-shell", pager)


def _script(ch):
    if "ऀ" <= ch <= "ॿ" and unicodedata.category(ch)[0] in "LMN":
        return "Devanagari"
    if ch.isascii() and (ch.isalnum() or ch in "/-_."):
        return "Latin"
    return None


REFERENCE = re.compile(r"[A-Za-z0-9]+(?:[/_-][A-Za-z0-9]+)+", re.ASCII)


def mixed_title(raw, charset):
    """B02.12 Keep the decoded original beside NFC search tokens split by script; flag any decode loss."""
    try:
        text, loss = raw.decode(charset), False
    except UnicodeDecodeError:
        text, loss = raw.decode(charset, errors="replace"), True
    tokens, current, kind = [], "", None
    for ch in text:
        k = _script(ch)
        if k != kind and current:
            tokens.append(current)
            current = ""
        if k:
            current += ch
        kind = k
    if current:
        tokens.append(current)
    scripts = sorted({_script(ch) for ch in text if _script(ch) and not (ch.isascii() and not ch.isalpha())})
    return {"original": text, "scripts": scripts, "loss": loss,
            "tokens": [unicodedata.normalize("NFC", t).casefold() for t in tokens],
            "references": REFERENCE.findall(text)}


def extract_rows(body):
    """B02.13 Map columns by header label and join wrapped title lines inside the same row."""
    names, rows = _register(read_page(body))
    if names is None:
        return []
    ref_key = "tender_reference" if "tender_reference" in names else "raw_id"
    out = []
    for row in rows:
        cells = {n: c for n, c in zip(names, row) if n}
        lines = [" ".join(line.split()) for line in cells["title"]["text"].split("\n")]
        out.append({"reference": " ".join(cells[ref_key]["text"].split()),
                    "title": " ".join(line for line in lines if line),
                    "closing": " ".join(cells["closing"]["text"].split()) if "closing" in cells else None,
                    "serial": " ".join(cells["serial"]["text"].split()) if "serial" in cells else None,
                    "hrefs": [h for c in row for h in c["links"]]})
    return out


def resolve_detail(href, page_url, tenant_path):
    """B02.14 Resolve against the recorded tenant page URL; anything outside the tenant path stays unresolved."""
    try:
        base = parse(page_url, 2048)
        target = parse(href, 2048, previous=base)
    except Blocked as exc:
        return {"status": "unresolved", "reason": exc.reason, "href_sha256": sha256(href.encode())}
    if target.origin != base.origin or not target.path.startswith(tenant_path):
        return {"status": "unresolved", "reason": "outside-tenant-path", "href_sha256": sha256(href.encode())}
    return {"status": "resolved", "url": target.origin + target.resource}


def zero_result(observations, control, profile):
    """B02.15 Zero needs the official empty marker, every page 1..N and a known ID seen in the same session."""
    reasons = []
    classified = [classify_page(o["status"], o["body"], profile) for o in observations]
    for n, result in enumerate(classified, 1):
        if result["outcome"] == "inconclusive":
            reasons.append(f"page-{n}:{result['reason']}")
    pagers = [c["pager"] for c in classified]
    total = pagers[0][1] if pagers and pagers[0] else None
    if total is None or any(p is None or p[1] != total for p in pagers) or sorted(p[0] for p in pagers) != list(
            range(1, total + 1)):
        reasons.append("pagination-incomplete")
    rows = sum(c["rows"] for c in classified)
    sessions = {o["session"] for o in observations}
    if control.get("error"):
        reasons.append("known-control:" + control["error"])
    elif sessions != {control["session"]}:
        reasons.append("known-control:other-session")
    elif not any(r["reference"] == profile["known_id"] for r in extract_rows(control["body"])):
        reasons.append("known-control:missing")
    if rows == 0 and not any(c["outcome"] == "empty-marker" for c in classified):
        reasons.append("no-official-empty-marker")
    if reasons:
        return {"claim": "unknown", "count": None, "coverage": "unknown", "reasons": reasons}
    return {"claim": "zero" if rows == 0 else "rows", "count": rows, "coverage": "observed", "reasons": []}
