"""Read one captured NIC listing response into a coverage outcome. Offline, stdlib only.

Parsing is delegated to nic.reader.ListingReader. Every doubt resolves to "unknown".
"""
from dataclasses import dataclass
from hashlib import sha256
from html.parser import HTMLParser
import re
import time
import unicodedata
from urllib.parse import unquote, urlsplit

from adapter import Context, UnexpectedContent, Unreadable
from adapter.contract import MAX_BYTES, MAX_MS
from network.policy import Blocked, parse
from adapter.html import _VOID, _hidden
from nic.reader import _NAMES, ListingReader, _key, _literal

ROUTES = ("active", "latest", "corrigendum", "archive", "search")
MAX_BODY = MAX_BYTES  # the adapter limit, 512 KiB
BUDGET_NS = MAX_MS * 1_000_000  # the adapter budget, 5 s
# Shared rule v2 for URL parameter names. B02-2's live/urls.py carries the identical rule.
SESSION_NAMES = frozenset("jsessionid phpsessid aspnetsessionid sessionid sessid cfid cftoken".split())
CREDENTIAL_STEMS = ("token", "secret", "passw", "credential", "jwt", "bearer", "apikey", "accesskey",
                    "privatekey", "signature", "saml")
CREDENTIAL_NAMES = frozenset("key auth authorization sig pwd pass otp ticket csrf xsrf".split())
CREDENTIAL_PARTS = frozenset("key auth sig pwd pass otp ticket csrf xsrf".split())
CHUNK = 64 * 1024  # every pre-scan checks the deadline at least this often
# Every pattern below is bounded: no unbounded repeat sits in front of a literal.
_PAGER = re.compile(r"(?:\b(?:page|pg)|\u092a\u0943\u0937\u094d\u0920)\.?\s{0,4}(?:no\.?)?\s{0,4}:?\s{0,4}(\d{1,9})\s{0,8}"
                    r"(?:of|/|\u0915\u093e)\s{0,8}(\d{1,9})", re.I)
_OF = re.compile(r"\bof\s{0,8}(\d{1,9})\b", re.I)
_MARKERS = frozenset(("no results", "no tenders found"))  # the official empty-result markers
_NEXT_TEXT = frozenset(("next", "\u203a", "\u00bb", "\u0905\u0917\u0932\u093e", ">", ">>"))
_NEXT_HINTS = ("page=2", "pageno=2", "__dopostback")
_ACCESS = re.compile(
    r"\b(?:log\s{0,2}in|re-?log\s{0,2}in|log\s{0,2}on|sign[\s-]{0,2}in|logged\s{1,8}out"
    r"|re-?authenticat\w{0,8}|authenticat\w{0,8}|forbidden|otp|(?:re)?[ck]aptcha|pass(?:word|code)"
    r"|unauthori[sz]ed|not\s{1,8}authori[sz]ed|permission\s{1,8}denied|access\s{1,8}(?:denied|restricted)"
    r"|invalid\s{1,8}session|one[\s-]{1,3}time\s{1,8}password|(?:verification|security)\s{1,8}code"
    r"|characters\s{1,8}shown|enter\s{1,8}the\s{1,8}characters|not\s{1,8}a\s{1,8}robot|security\s{1,8}check"
    r"|verify\s{1,8}you\s{1,8}are\s{1,8}human|human\s{1,8}verification"
    r"|click\s{1,8}(?:here\s{1,8})?to\s{1,8}continue|continue\s{1,8}to\s{1,8}(?:the\s{1,8})?site|an\s{1,8}error\s{1,8}has\s{1,8}occurred"
    r"|bad\s{1,8}request|404|page\s{1,8}not\s{1,8}found|too\s{1,8}many\s{1,8}requests"
    r"|internal\s{1,8}server\s{1,8}error|service\s{1,8}unavailable|maintenance"
    r"|temporar(?:y|ily)\s{1,8}unavailable|try\s{1,8}again|request\s{1,8}failed|loading"
    r"|error\s{1,8}(?:has\s{1,8})?occurred|no\s{1,8}longer\s{1,8}active|inactivity|sso|oauth"
    r"|account\s{1,8}(?:is\s{1,8}|has\s{1,8}been\s{1,8})?locked|java\.[a-z.]{2,60}|\w{0,40}exception"
    r"|(?:expired|invalid|timed[\s-]{0,3}out)\s{1,8}session"
    r"|session[\s\S]{0,40}?(?:expir|ended|time[ds]?[\s-]{0,3}out|timeout|over|invalid|terminat"
    r"|no\s{1,8}longer\s{1,8}valid|has\s{1,8}been))"
    r"|/(?:sso|auth)\b", re.I)
_HINDI_SESSION = re.compile("\u0938\u0924\u094d\u0930[\\s\\S]{0,40}?\u0938\u092e\u093e\u092a\u094d\u0924")
_HINDI = ("\u0932\u0949\u0917\u093f\u0928", "\u0932\u0949\u0917 \u0907\u0928",
          "\u092a\u093e\u0938\u0935\u0930\u094d\u0921", "\u0915\u0948\u092a\u094d\u091a\u093e",
          "\u092a\u094d\u0930\u0935\u0947\u0936 \u0915\u0930\u0947\u0902")
_CHROME = re.compile(
    r"(?:(?:bidder|user|member|department|officer|admin|vendor)\s+)?(?:log\s?in|sign\s?in)"
    r"(?:\s*/\s*(?:register|sign\s?up|enrol(?:l)?(?:ment)?))?")
_CHROME_LABELS = frozenset(("\u0932\u0949\u0917\u093f\u0928", "\u0932\u0949\u0917 \u0907\u0928",
                            "bidder enrollment", "bidder enrolment"))
_CHROME_TOKENS = frozenset("nav navbar navigation menu header topnav topbar navmenu".split())
_WALL_TOKENS = frozenset("modal dialog popup overlay lightbox".split())
_SEPARATORS = re.compile(r"[\s|/\\\u00b7\u2022\-\u2013\u2014,.:;>\u00bb\u203a]*")
_JUNK = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffd]")
_FIELD_WORDS = frozenset("otp mobile captcha password passwd pwd login userid username".split())
_CHARSET = re.compile(r"charset\s{0,8}=\s{0,8}[\"']?\s{0,8}([A-Za-z0-9_.:-]{1,64})", re.I)
_XML = re.compile(r"\s*<\?xml[^>]{0,256}>", re.I)
_XML_ENCODING = re.compile(r"encoding\s{0,8}=\s{0,8}[\"']\s{0,8}([^\"'\s]{1,64})", re.I)
_PASSWORD = re.compile(r"""type\s{0,8}=\s{0,8}["']?password""")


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
    page: int = 1  # the page number of this capture; 1 for the first or only page


@dataclass(frozen=True)
class ListingRow:
    tender_id: str | None
    reference_number: str | None
    title: str
    detail: dict  # {"url": ...} or {"unresolved": True, "reason": ...}
    title_truncated: bool = False


@dataclass(frozen=True)
class Outcome:
    coverage: str  # "rows" | "empty_confirmed" | "unknown"
    reasons: tuple
    rows: tuple = ()
    # What this outcome is about, so a record can bind to it.
    source_key: str | None = None
    tenant: str | None = None
    route: str | None = None
    body_sha256: str | None = None  # SHA-256 of the raw response bytes


def _name_words(name):
    """Return (alphanumerics lowercased, camelCase and separator parts lowercased)."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name)
    parts = {part.lower() for part in re.split(r"[^A-Za-z0-9]+", spaced) if part}
    return "".join(c for c in name.lower() if c.isalnum()), parts


def _field_suspect(value):
    n, parts = _name_words(value[:256])
    return n in _FIELD_WORDS or bool(parts & _FIELD_WORDS)


def _is_chrome(label):
    words = " ".join(unicodedata.normalize("NFKC", label).casefold().split())
    return len(words) <= 64 and (words in _CHROME_LABELS or bool(_CHROME.fullmatch(words)))


def _chrome_container(tag, attributes):
    if tag in ("nav", "header", "menu") or attributes.get("role", "").strip().lower() == "navigation":
        return True
    tokens = re.split(r"[^a-z0-9]+", (attributes.get("class", "") + " " + attributes.get("id", "")).lower())
    return bool(_CHROME_TOKENS.intersection(tokens))


class _Frame:
    """An open element: its first text characters, plain text and links awaiting a verdict."""
    __slots__ = ("tag", "text", "chrome", "plain", "pending", "open", "wall")

    def __init__(self, tag, chrome, wall):
        self.tag, self.text, self.chrome, self.plain, self.pending, self.open = tag, "", chrome, "", [], True
        self.wall = wall  # inside a modal, dialog or overlay: a login link there is a prompt


class _Scan(HTMLParser):
    """One pass over the whole page, scripts and hidden parts included.

    Collects the text a login or expiry prompt could hide in, twice: once with a single
    space at tag boundaries and once with no separator at all. A link label is left out only
    when it is exactly a known site-chrome label ("Bidder Login", "Login / Register") and
    sits in a navigation, header or menu container, or in a block whose remaining text is only
    separators. Every other label, all script text, comments, CDATA, processing
    instructions, declarations and every attribute but href stay in.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.suspect = False
        self.charsets = []
        self.text = []  # tag boundaries become one space
        self.tight = []  # no separator at all
        self.anchor = None
        self.anchor_tight = None
        self.anchor_parent = None
        self.page_text = []  # all visible and hidden text, link labels included
        self.frames = []
        self.next_marker = False
        self.script = False

    def _space(self):
        for pieces in (self.text, self.page_text, self.anchor):
            if pieces is not None:
                pieces.append(" ")

    def _emit(self, spaced, tight):
        self.text.append(spaced)
        self.tight.append(tight)

    def _end_anchor(self, closed):
        if self.anchor is None:
            return
        label, tight = "".join(self.anchor), "".join(self.anchor_tight)
        parent = self.anchor_parent
        self.anchor = self.anchor_tight = self.anchor_parent = None
        if closed and _is_chrome(label) and not (parent is not None and parent.wall):
            if parent is not None and parent.chrome:
                return  # a login link in a navigation, header or menu container
            if parent is not None and parent.open:
                parent.pending.append((label, tight))  # decided when its block closes
                return
        self._emit(label, tight)

    def _frames_end(self, depth):
        """Close the top frames down to depth and test each element's own text."""
        while len(self.frames) > depth:
            frame = self.frames.pop()
            frame.open = False
            if " ".join(frame.text.split()).casefold() in _NEXT_TEXT:
                self.next_marker = True
            for label, tight in frame.pending:
                if not _SEPARATORS.fullmatch(frame.plain):
                    self._emit(label, tight)  # "Please <a>Login</a> again" is a prompt
            if self.frames:
                parent = self.frames[-1]
                parent.text = (parent.text + frame.text)[:65]
                parent.plain = (parent.plain + frame.plain)[:200]

    def _next_hint(self, attributes):
        for key, value in attributes.items():
            low = value.lower()
            if (any(hint in low for hint in _NEXT_HINTS) or "next" in re.split(r"[^a-z0-9]+", low)
                    or "next" in re.split(r"[^a-z0-9]+", key.lower())):
                self.next_marker = True

    def handle_starttag(self, tag, attrs, *, void=False):
        attributes = {k: (v or "") for k, v in attrs}
        self._next_hint(attributes)
        parent = self.frames[-1] if self.frames else None
        if tag == "a":
            self._end_anchor(False)  # an unclosed link ends where the next one starts
            self.anchor, self.anchor_tight, self.anchor_parent = [], [], parent
        if not void and tag not in _VOID:
            inherited = parent is not None and parent.chrome
            tokens = re.split(r"[^a-z0-9]+", (attributes.get("class", "") + " " + attributes.get("id", "")
                                              + " " + attributes.get("role", "")).lower())
            wall = (parent is not None and parent.wall) or bool(_WALL_TOKENS.intersection(tokens))
            self.frames.append(_Frame(tag, inherited or _chrome_container(tag, attributes), wall))
        self.script = tag in ("script", "style")
        self._space()
        for key, value in attributes.items():
            if key != "href":
                self._emit(value + " ", value)
        if tag == "input":
            if (attributes.get("type", "").strip().lower() in ("password", "tel", "email", "number")
                    or any(_field_suspect(attributes.get(k, "")) for k in ("name", "id"))):
                self.suspect = True
        elif tag == "meta":
            declared = attributes.get("charset") or "".join(
                m.group(1) for m in [_CHARSET.search(attributes.get("content", "")[:512])] if m)
            if declared:
                self.charsets.append(declared.strip().lower())

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs, void=True)

    def handle_endtag(self, tag):
        self.script = False
        self._space()
        if tag == "a":
            self._end_anchor(True)
        for depth in range(len(self.frames) - 1, max(len(self.frames) - 33, -1), -1):
            if self.frames[depth].tag == tag:
                self._frames_end(depth)
                break

    def handle_data(self, data):
        into_anchor = self.anchor is not None and not self.script
        if into_anchor:
            self.anchor.append(data)
            self.anchor_tight.append(data)
        else:
            self._emit(data, data)
        self.page_text.append(data)
        if self.frames:
            frame = self.frames[-1]
            frame.text = (frame.text + data)[:65]
            if not into_anchor:
                frame.plain = (frame.plain + data)[:200]

    def _markup_text(self, data):
        self._emit(" " + data + " ", data)
        self.page_text.extend((" ", data, " "))

    handle_comment = handle_pi = handle_decl = unknown_decl = _markup_text

    def finish(self):
        self.close()
        self._end_anchor(False)
        self._frames_end(0)
        self.page_text = "".join(self.page_text)
        self.tight_all = "".join(self.tight)
        return "".join(self.text)


def _scan(markup, checkpoint):
    scan = _Scan()
    for start in range(0, len(markup), CHUNK):
        checkpoint()
        scan.feed(markup[start:start + CHUNK])
    checkpoint()
    scan.text_all = scan.finish()
    xml = _XML.match(markup)
    if xml:
        scan.charsets.extend(m.lower() for m in _XML_ENCODING.findall(xml.group(0)))
    return scan


def _windows(text, checkpoint):
    """Yield overlapping slices so each bounded regex run is short and the clock is read."""
    for start in range(0, len(text), CHUNK):
        checkpoint()
        yield text[max(0, start - 256):start + CHUNK]


def _fold(text, checkpoint):
    """NFKC, then drop Unicode format characters (soft hyphen, zero-width), so neither hides a word."""
    pieces = []
    for start in range(0, len(text), CHUNK):
        checkpoint()
        chunk = text[start:start + CHUNK]
        if not chunk.isascii():
            chunk = "".join(c for c in unicodedata.normalize("NFKC", chunk)
                            if unicodedata.category(c) != "Cf")
        pieces.append(chunk)
    return "".join(pieces)


def _access_prompt(scan, checkpoint):
    if scan.suspect:
        return True
    for raw in (scan.text_all, scan.tight_all):
        text = _fold(raw, checkpoint)
        if (any(word in text for word in _HINDI)
                or any(_ACCESS.search(window) or _HINDI_SESSION.search(window)
                       for window in _windows(text, checkpoint))):
            return True
    return False


def _norm(text):
    """NFKC, casefold and collapse whitespace: how header labels are compared."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


class _Table:
    __slots__ = ("rows", "row", "cell", "hidden")

    def __init__(self, hidden):
        # rows: (th texts, td texts, start, end) with source offsets of the whole row
        self.rows, self.row, self.cell, self.hidden = [], None, None, hidden


class _Tables(HTMLParser):
    """Read every table's header row, marker rows and data rows, nested tables separately.

    Text that does not render is dropped: anything inside a hidden element, script, style,
    noscript, template or textarea. A table inside such an element is ignored. Row offsets are
    kept so the marker row can be cut out and the rest of the page given to the real reader.
    """

    def __init__(self, markup):
        super().__init__(convert_charrefs=True)
        self.markup = markup
        self.starts = [0] + [i + 1 for i, c in enumerate(markup) if c == "\n"]
        self.stack, self.done, self.overflow, self.unclosed = [], [], False, False
        self.elements, self.dead = [], 0  # open elements and how many of them hide their content

    def _pos(self):
        line, column = self.getpos()
        return self.starts[line - 1] + column

    @staticmethod
    def _close_cell(table):
        if table.cell is not None:
            table.row[0 if table.cell[0] == "th" else 1].append(table.cell[1])
            table.cell = None

    def _close_row(self, table, end):
        self._close_cell(table)
        if table.row is not None:
            if len(table.rows) >= 20_000:
                self.overflow = True
            else:
                table.rows.append((*table.row[:2], table.row[2], end))
            table.row = None

    def _close_table(self, end):
        table = self.stack.pop()
        self._close_row(table, end)
        if len(self.done) >= 256:
            self.overflow = True
        elif not table.hidden:
            self.done.append(table)

    def handle_starttag(self, tag, attrs):
        attributes = {k: (v or "") for k, v in attrs}
        dead = bool(self.dead) or tag in ("script", "style") or bool(_hidden(tag, attributes))
        if tag not in _VOID:
            self.elements.append((tag, dead))
            self.dead += dead
        if tag == "table":
            self.stack.append(_Table(dead))
        elif self.stack and tag in ("tr", "th", "td"):
            table = self.stack[-1]
            position = self._pos()
            if tag == "tr":
                self._close_row(table, position)
                table.row = ([], [], position)
            else:
                if table.row is None:
                    table.row = ([], [], position)
                self._close_cell(table)
                table.cell = [tag, ""]

    def handle_endtag(self, tag):
        for depth in range(len(self.elements) - 1, max(len(self.elements) - 33, -1), -1):
            if self.elements[depth][0] == tag:
                while len(self.elements) > depth:
                    self.dead -= self.elements.pop()[1]
                break
        if not self.stack:
            return
        table = self.stack[-1]
        if tag in ("th", "td"):
            self._close_cell(table)
        elif tag == "tr":
            position = self._pos()
            self._close_row(table, self.markup.find(">", position) + 1)
        elif tag == "table":
            self._close_table(self._pos())

    def handle_data(self, data):
        if self.stack and self.stack[-1].cell is not None and not self.dead:
            cell = self.stack[-1].cell
            cell[1] = (cell[1] + data)[:300]

    def finish(self):
        self.close()
        if self.stack:
            self.unclosed = True  # a table that never closed: the page was cut short
        self.stack.clear()


def _summaries(markup, checkpoint):
    """Return a list of (labels, markers, data rows, marker row spans), one per visible table.

    Returns None when the page is cut short or has too many tables or rows to trust.
    """
    parser = _Tables(markup)
    for start in range(0, len(markup), CHUNK):
        checkpoint()
        parser.feed(markup[start:start + CHUNK])
    checkpoint()
    parser.finish()
    if parser.overflow or parser.unclosed:
        return None
    result = []
    for table in parser.done:
        head = table.rows[0] if table.rows else None
        labels = tuple(_norm(t) for t in head[0]) if head and head[0] and not head[1] else None
        markers, data, spans = 0, 0, []
        for th, td, start, end in (table.rows[1:] if labels is not None else ()):
            text = _norm(" ".join(th + td))
            if text in _MARKERS:
                markers += 1
                spans.append((start, end))
            elif text:
                data += 1
        result.append((labels, markers, data, spans))
    return result


def _template_reason(markup, labels, checkpoint):
    """Return (reason, marker row spans): reason is None when the page has the control's results
    table, empty, with the marker inside it."""
    tables = _summaries(markup, checkpoint)
    if tables is None:
        return "malformed_markup", ()
    matching = [t for t in tables if t[0] == labels]
    if len(matching) != 1 or matching[0][2]:
        return "template_missing", ()
    if not matching[0][1]:
        return "marker_outside_results", ()
    return None, matching[0][3]


def _reader_check(capture, markup, spans, checkpoint):
    """Give the real reader the page with its marker rows cut out. Its own checks (hidden content,
    script in a table, an unclosed table, a login or captcha prompt, a base URL) then decide.
    Returns a reason, or None when the reader accepts a clean, row-free listing."""
    pieces, last = [], 0
    for start, end in sorted(spans):
        if start < last or end <= start:
            return "malformed_markup"
        pieces.append(markup[last:start])
        last = end
    pieces.append(markup[last:])
    clean = "".join(pieces)
    reader = ListingReader(capture.route, capture.status)
    context = Context("listing", None, capture.source_key, capture.tenant, capture.tenant, "")
    try:
        parsed = reader.parse(clean.encode("utf-8"), context=context, checkpoint=checkpoint)
    except UnexpectedContent:
        return _prompt_reason(reader, clean)
    except Unreadable:
        return "unreadable"
    return "unreadable" if parsed.rows or parsed.empty else None


def _malformed(markup, checkpoint):
    """True when the markup ends inside an unterminated construct or is mostly junk."""
    if markup.rfind("<") > markup.rfind(">"):
        return True
    ending = markup.rstrip()
    while ending.endswith("-->") and ending.rfind("<!--") >= 0:  # trailing comments are not content
        ending = ending[:ending.rfind("<!--")].rstrip()
    if not ending.lower().endswith("</html>"):
        return True  # the page was cut off before it closed
    low = markup.lower()
    if (low.count("<!--") > low.count("-->") or low.count("<script") > low.count("</script")
            or low.count("<style") > low.count("</style") or low.count("<![cdata[") > low.count("]]>")):
        return True
    junk = 0
    for start in range(0, len(markup), CHUNK):
        checkpoint()
        junk += len(_JUNK.findall(markup[start:start + CHUNK]))
    return junk * 2 > len(markup)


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
        if not isinstance(capture.listing_url, str):
            raise ValueError("Invalid listing_url")
        _directory(capture)
    _paging(capture)


def _paging(capture):
    if type(capture.page) is not int or not 1 <= capture.page <= 1_000_000:
        raise ValueError("Invalid page number")


def _directory(capture):
    try:
        directory = parse(capture.tenant_directory, 2048)
    except Blocked as exc:
        raise ValueError("Invalid tenant directory") from exc
    if directory.query or not directory.path.endswith("/"):
        raise ValueError("Invalid tenant directory")
    return directory


def _scope(capture):
    """Return (listing, directory), or None when the final URL is outside the tenant."""
    directory = _directory(capture)
    try:
        listing = parse(capture.listing_url, 2048)
    except Blocked:
        return None
    if listing.origin != directory.origin or not listing.path.startswith(directory.path):
        return None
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
    """Never carry the raw link, which can hold credentials: a hash only."""
    detail = {"unresolved": True, "reason": reason}
    if href is not None:
        detail["href_sha256"] = sha256(href.encode("utf-8", "surrogatepass")).hexdigest()
    return detail


def _param_kind(name):
    """Classify a parameter name as "session", "credential" or "plain"."""
    for _ in range(3):  # decode until stable so double encoding cannot hide a name
        decoded = unquote(name)
        if decoded == name:
            break
        name = decoded
    n = "".join(c for c in name.lower() if c.isalnum())
    # camelCase boundaries are split before lowercasing
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name)
    parts = {part.lower() for part in re.split(r"[^A-Za-z0-9]+", spaced) if part}
    if n in SESSION_NAMES or n.startswith("aspsessionid"):
        return "session"
    if (any(stem in n for stem in CREDENTIAL_STEMS) or n in CREDENTIAL_NAMES
            or parts & CREDENTIAL_PARTS or name.lower().startswith(("x-amz-", "x-goog-"))):
        return "credential"
    return "plain"


def _credential(href):
    """True when the link carries userinfo or a session or credential parameter name.

    Query parameters and path-segment parameters (;name=value) are both checked.
    """
    if "@" in urlsplit(href).netloc:
        return True
    return any(_param_kind(piece.partition("=")[0]) != "plain"
               for piece in re.split(r"[?&;#]", href) if "=" in piece)


def _detail(row_links, scope):
    """Resolve the row's single detail link inside the tenant, or keep only its hash."""
    hrefs = {link.href for link in row_links}
    if not hrefs:
        return _unresolved("no_detail_link")
    if len(hrefs) > 1:
        return _unresolved("ambiguous_detail_link", "\n".join(sorted(hrefs)))
    href = next(iter(hrefs))
    try:
        scheme = urlsplit(href).scheme.lower()
    except ValueError:
        return _unresolved("unsupported_link", href)
    if scheme not in ("", "http", "https"):
        return _unresolved("unsupported_link", href)  # javascript:, data: and the like, any length
    if _credential(href):
        return _unresolved("credential_in_link", href)
    if scope is None:
        return _unresolved("no_tenant_scope", href)
    listing, directory = scope
    try:
        target = parse(href, 2048, previous=listing)
    except Blocked:
        return _unresolved("unsupported_link", href)
    if target.origin != directory.origin or not target.path.startswith(directory.path):
        return _unresolved("outside_tenant_path", href)
    if _credential(target.resource):
        return _unresolved("credential_in_link", href)
    return {"url": target.origin + target.resource}


def _clean(text):
    """Render printed text as a browser does: ASCII whitespace runs become one space.

    NBSP and other Unicode spaces are content and stay. Nothing else is altered.
    """
    return re.sub(r"[ \t\r\n]+", " ", text).strip(" ")


def _identity(by_name, name):
    cell = by_name.get(name)
    return _clean(cell.raw) if cell is not None and _literal(cell.raw) else None


def _rows(page, scope):
    """Read each row's own cells. Tender ID and reference number are kept apart and never
    substituted for one another; the serial column is never read.

    Returns (rows, None), or (None, reason) when the page cannot be trusted.
    """
    rows, seen = [], {}
    for row in page.rows:
        by_name = {}
        for cell in row.cells:
            by_name.setdefault(_NAMES.get(_key(cell.label)), cell)
        tender_id = _identity(by_name, "raw_id")
        reference = _identity(by_name, "tender_reference")
        title = _clean(by_name["title"].raw)
        if tender_id is None and reference is None:
            return None, "missing_identifier"
        if not title:
            return None, "missing_title"
        links = [link for n in ("detail", "title", "raw_id", "tender_reference")
                 if n in by_name for link in by_name[n].files]
        item = ListingRow(tender_id, reference, title, _detail(links, scope),
                          title.endswith(("...", "\u2026")))
        same = (tender_id, reference, title)
        # One NIT can cover several Tender IDs, so the reference alone is a key only
        # when the row prints no Tender ID.
        key = ("id", tender_id) if tender_id is not None else ("ref", reference)
        if key in seen:
            if seen[key] != same:
                return None, "duplicate_conflict"
            continue  # an identical row printed again
        seen[key] = same
        rows.append(item)
    return tuple(rows), None


def _budget(clock_ns):
    deadline = clock_ns() + BUDGET_NS

    def checkpoint():
        if clock_ns() >= deadline:
            raise TimeoutError()
    return checkpoint


def read_listing(capture, *, clock_ns=time.monotonic_ns):
    """Return an Outcome. This never returns empty_confirmed: see confirm_empty."""
    return _bind(capture, _observe(capture, _budget(clock_ns))[0])


def _bind(capture, verdict):
    coverage, reasons, rows = verdict
    digest = sha256(capture.body).hexdigest()
    return Outcome(coverage, tuple(reasons), tuple(rows), capture.source_key, capture.tenant,
                   capture.route, digest)


def _u(*reasons):
    return ("unknown", reasons, ())


def _pagers(scan, checkpoint):
    return [(int(a), int(b)) for window in _windows(scan.page_text, checkpoint)
            for a, b in _PAGER.findall(window)]


def _more_pages(scan, pagers, checkpoint):
    """True when the page hints at another page in any form, hidden or not."""
    return (scan.next_marker or any(pair != (1, 1) for pair in pagers)
            or any(int(n) > 1 for window in _windows(scan.page_text, checkpoint)
                   for n in _OF.findall(window)))


def _observe(capture, checkpoint):
    """Return (verdict, facts). Facts describe a marker-only page for confirm_empty.

    The caller starts the deadline before this call, so no pre-scan runs unmetered.
    """
    _validate(capture)
    if capture.status != 200:
        return _u("http_status"), None
    scope = _scope(capture) if capture.listing_url is not None else None
    if capture.listing_url is not None and scope is None:
        return _u("outside_tenant"), None
    if len(capture.body) > MAX_BODY:
        return _u("oversize"), None
    try:
        checkpoint()
        try:
            markup = capture.body.decode("utf-8-sig")
        except UnicodeDecodeError:
            # Never read a lossy decode as content. Name the declared charset if there is one.
            lossy = _scan(capture.body.decode("utf-8-sig", errors="replace"), checkpoint)
            declared = any(name.replace("_", "-") not in ("utf-8", "utf8") for name in lossy.charsets)
            return _u("unsupported_charset" if declared else "undecodable"), None
        scan = _scan(markup, checkpoint)
        if any(name.replace("_", "-") not in ("utf-8", "utf8") for name in scan.charsets):
            return _u("unsupported_charset"), None
        pagers = _pagers(scan, checkpoint)
        if any(capture.page > total for _, total in pagers):
            return _u("page_beyond_total"), None
        return _read(capture, markup, checkpoint, scope, pagers, scan)
    except TimeoutError:
        return _u("timeout"), None


def _read(capture, markup, checkpoint, scope, pagers, scan):
    reader = ListingReader(capture.route, capture.status)
    context = Context("listing", None, capture.source_key, capture.tenant, capture.tenant, "")
    facts = dict(scan=scan, pagers=pagers, markup=markup, labels=None)
    try:
        page = reader.parse(capture.body, context=context, checkpoint=checkpoint)
    except UnexpectedContent:
        return _u(_prompt_reason(reader, markup)), None
    except Unreadable:
        return _u("unreadable"), facts
    if page.rows:
        rows, reason = _rows(page, scope)
        facts["labels"] = tuple(_norm(cell.label) for cell in page.rows[0].cells)
        if rows is not None:
            return ("rows", (), rows), facts
        return _u(reason), facts if reason in ("missing_identifier", "missing_title") else None
    if not page.empty:
        return _u("empty_shell"), None
    if _access_prompt(scan, checkpoint):
        return _u("access_prompt"), None
    return _u("empty_unproven"), dict(facts, more_pages=page.next_page is not None)


def confirm_empty(page, control, control_reference, *, clock_ns=time.monotonic_ns):
    """Confirm zero results only on positive structural proof, all of:

    * the control capture (a page with rows) defines the listing template, its header row;
    * the empty page has a table with exactly that header row, the official marker inside
      that table after the header, and no data rows;
    * page 1 of 1, no further page, no access wording anywhere, and the control returns the
      known record.
    One deadline covers both parses.
    """
    if not isinstance(control, Capture):
        raise ValueError("Invalid control capture")
    if not isinstance(control_reference, str):
        raise ValueError("Invalid control reference")
    checkpoint = _budget(clock_ns)
    verdict, facts = _observe(page, checkpoint)
    if facts is None or verdict[0] == "rows":
        return _bind(page, verdict)  # a hard failure, or rows: never an empty result
    try:
        if _access_prompt(facts["scan"], checkpoint):
            return _bind(page, _u("access_prompt"))
        if _malformed(facts["markup"], checkpoint):
            return _bind(page, _u("malformed_markup"))
        reasons, labels = [], None
        if page.page != 1 or facts.get("more_pages") or _more_pages(facts["scan"], facts["pagers"], checkpoint):
            reasons.append("pagination_incomplete")
        if not control_reference.strip():
            reasons.append("control_missing")
        elif (control.source_key, control.tenant, control.route) != (page.source_key, page.tenant,
                                                                     page.route):
            reasons.append("control_mismatch")
        else:
            seen, control_facts = _observe(control, checkpoint)
            if seen[1] == ("timeout",):
                reasons.append("timeout")
            elif seen[0] != "rows" or not any(control_reference in (row.tender_id, row.reference_number)
                                              for row in seen[2]):
                reasons.append("control_failed")
            else:
                labels = control_facts["labels"]
        if labels is not None:
            reason, spans = _template_reason(facts["markup"], labels, checkpoint)
            reason = reason or _reader_check(page, facts["markup"], spans, checkpoint)
            if reason:
                reasons.append(reason)
    except TimeoutError:
        return _bind(page, _u("timeout"))
    if reasons:
        return _bind(page, _u(*reasons))
    return _bind(page, ("empty_confirmed", ("official_marker", "template_matched", "pagination_complete",
                                            "control_passed"), ()))
