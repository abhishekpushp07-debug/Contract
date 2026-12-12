"""Interpret separate NIC columns in a bounded, static HTML listing."""
from dataclasses import replace
from hashlib import sha256
from html.parser import HTMLParser
import re

from adapter import TableReader, UnexpectedContent, Unreadable
from adapter.html import _hidden, _VOID
from network.policy import Blocked, parse


_LABELS = {
    "raw_id": ("tender id", "tender identifier"),
    "title": ("title", "tender title", "name of work", "work description"),
    "tender_reference": ("tender reference number", "tender reference no.", "tender reference no",
                         "reference no.", "reference", "tender reference", "ref. no.",
                         "tender ref no", "tender ref. no.", "tender ref no.", "ref no."),
    "organisation": ("organisation chain", "organization chain", "organisation name",
                     "organization name", "organisation", "organization", "issuing authority"),
    "closing": ("closing date", "bid closing date", "bid submission end date",
                "closing date and time", "closing date/time"),
    "opening": ("opening date", "bid opening date", "opening date and time", "opening date/time"),
    "published": ("published date", "publication date", "publish date"),
    "amendment": ("corrigendum", "corrigendum type", "corrigendum title"),
    "detail": ("details", "view details", "tender details"),
    "serial": ("s.no.", "s.no", "sl.no.", "s. no.", "s no"),
}
_NAMES = {label: name for name, labels in _LABELS.items() for label in labels}
_UNRESOLVED = {"", "-", "–", "—", "n/a", "na", "not available", "pending", "null"}
_STALE = re.compile(r"\bsession (?:has |is )?(?:expired|timed out|timeout)\b|\bexpired session\b")
_ACCESS = re.compile(r"\b(?:captcha|recaptcha|access denied|authentication required|"
                     r"(?:sign in|log ?in) (?:required|to (?:continue|view|access|search))|"
                     r"enter (?:the )?verification code)\b")
_INTERRUPTED = re.compile(r"\b(?:maintenance|service unavailable|loading|internal server error|"
                          r"try again|temporarily unavailable|request failed)\b")
_EXTENSION = {"extension", "date extension", "extension of closing date", "bid submission date extension"}


def _key(text):
    return " ".join(text.casefold().split())


def _literal(text):
    return None if _key(text) in _UNRESOLVED else text


def _prompt(parts):
    words = _key("".join(parts))
    if _STALE.search(words):
        return "stale_session"
    if _ACCESS.search(words):
        return "access_limited"
    return None


class _Boundary(HTMLParser):
    """Read visible access notices independently of any stale table underneath."""

    def __init__(self, checkpoint):
        super().__init__()
        self.checkpoint = checkpoint
        self.hidden = []
        self.visible = []
        self.cell_text = []
        self.in_cell = False
        self.protected = False
        self.table = False
        self.saw_table = False
        self.split_value = False

    def handle_starttag(self, tag, attrs):
        self.checkpoint()
        attributes = dict(attrs)
        if tag == "iframe" and not self.hidden and "captcha" in (attributes.get("src") or "").lower():
            self.protected = True
        if self.hidden or _hidden(tag, attributes) or tag in ("script", "style"):
            if tag not in _VOID:
                self.hidden.append(tag)
            return
        if tag == "table":
            self.table = self.saw_table = True
        if tag in ("th", "td"):
            self.in_cell = True
            self.cell_text.append(" ")
        if self.table and tag in ("br", "hr", "input", "textarea", "select"):
            self.split_value = True
        if tag in {"input", "img", "form", "div", "button"}:
            markers = " ".join((attributes.get(k) or "").lower()
                               for k in ("id", "class", "name", "src", "alt", "action"))
            if ("captcha" in markers or _key(attributes.get("type") or "") == "password"
                    or tag == "form" and "login" in markers):
                self.protected = True
        if tag in ("a", "br", "p", "div", "h1", "h2", "title", "section", "form"):
            self.visible.append(" ")

    def handle_endtag(self, tag):
        self.checkpoint()
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
        elif tag in ("td", "th"):
            self.in_cell = False
        elif tag == "table":
            self.table = False
        elif tag in ("a", "p", "div", "h1", "h2", "title", "section", "form"):
            self.visible.append(" ")

    def handle_data(self, data):
        self.checkpoint()
        if not self.hidden:
            parts = self.cell_text if self.in_cell else self.visible
            parts.append(data)


class ListingReader(TableReader):
    """Use the adapter's parser, binding, link checks and evidence projection."""

    name = "nic-listing"
    release = 1
    operations = ("listing",)

    def __init__(self, route, http_status):
        self.route = route
        self.http_status = http_status
        self.reason = None
        self.layout_prompt = None
        self.headings = []
        self.session_links = set()

    def parse(self, body, *, context, checkpoint):
        if self.http_status != 200:
            self.reason = ("access_limited" if self.http_status in (401, 403, 407, 429, 451)
                           else "http_error")
            raise UnexpectedContent()
        try:
            signals = _Boundary(checkpoint)
            markup = body.decode("utf-8-sig")
            for offset in range(0, len(markup), 4096):
                signals.feed(markup[offset:offset + 4096])
            signals.close()
        except (ValueError, AssertionError) as exc:
            raise Unreadable() from exc
        self.reason = _prompt(signals.visible)
        if not self.reason and signals.protected:
            self.reason = "access_limited"
        if self.reason:
            raise UnexpectedContent()
        # Plain text in a layout table can be the only sign of a challenge.
        # Interpret that text only if this is not a valid listing. A real
        # tender can legitimately concern CAPTCHA or expired-session support.
        self.layout_prompt = _prompt(signals.cell_text)
        try:
            page = super().parse(body, context=context, checkpoint=checkpoint)
        except UnexpectedContent:
            if markup.lstrip().startswith("<"):
                self.reason = "access_limited"
            raise
        if page.base is not None or signals.split_value:
            raise Unreadable()
        if page.empty and (signals.saw_table or _INTERRUPTED.search(_key("".join(signals.visible)))):
            raise Unreadable()
        if not page.rows:
            return page
        self.headings = [cell.label for cell in page.rows[0].cells]
        names = [_NAMES.get(_key(label)) for label in self.headings]
        known = [name for name in names if name is not None]
        if (len(set(known)) != len(known) or "title" not in names
                or not {"raw_id", "tender_reference"}.intersection(names)
                or self.route == "corrigendum" and "amendment" not in names):
            raise Unreadable()
        mapped = []
        for row in page.rows:
            checkpoint()
            by_name = {name: cell for name, cell in zip(names, row.cells) if name is not None}
            # The generic register can anchor an observation on a reference.
            # NIC identity is assigned separately from the literal ID column only.
            anchor = next((key for key in ("raw_id", "tender_reference")
                           if key in by_name and _literal(by_name[key].raw)), None)
            if not anchor or (self.route == "corrigendum" and not _literal(by_name["amendment"].raw)):
                raise Unreadable()
            cells = []
            # Iterate the original columns. Several unnamed cells may share a label.
            for name, cell in zip(names, row.cells):
                for link in cell.files:
                    if re.search(r"[?&;](?:session|sessionid|jsessionid|sid)=", link.href, re.I):
                        self.session_links.add(link.ordinal)
                adapter_name = name if name in ("title", "amendment") else None
                if name == anchor:
                    adapter_name = "raw_id"
                cells.append(replace(cell, name=adapter_name))
            mapped.append(replace(row, cells=tuple(cells)))
        return replace(page, table="nic-" + self.route, rows=tuple(mapped))


def _limit_link(anchor, base, directory, warnings):
    """Apply C014 to the unjoined href, then enforce the tenant directory."""
    if not anchor["url"]:
        return
    try:
        target = parse(anchor["href"], 2048, previous=base)
    except Blocked:
        target = None
    if not target or target.redacted != anchor["url"] or not directory or not anchor["url"].startswith(directory):
        anchor["href_sha256"] = sha256(anchor.pop("href").encode()).hexdigest()
        anchor["url"] = None
        code = "outside_tenant_path" if target else "unsupported_link"
        warnings.append(dict(code=code, field="href", anchor=anchor["ordinal"]))


def project(report, reader, directory, search):
    """Restore NIC labels and ID semantics after the adapter has accepted a page."""
    status = report["status"]
    if status == "unexpected_content" and reader.reason:
        report["status"] = reader.reason
    elif status == "unparseable":
        report["status"] = reader.layout_prompt or "parser_review"
        if not reader.layout_prompt:
            report["headings"] = reader.headings
    if report["status"] != status:
        report["warnings"].append(dict(code=report["status"], field="capture"))
    # Keep the generic reader's diagnostic for every genuinely unknown column.
    warnings = report["warnings"] = [
        w for w in report["warnings"] if w["code"] != "unknown_column" or _key(w["label"]) not in _NAMES
    ]
    if status != "parsed":
        return
    base = parse(report["source"]["url"], 2048)
    intent = report["next_page"]
    if intent:
        _limit_link(intent["anchor"], base, directory, warnings)
        if not intent["anchor"]["url"]:
            report["next_page"] = None
    for row in report["observations"]:
        values, links = {}, []
        for cell in row["fields"]:
            name = cell["name"] = _NAMES.get(_key(cell["label"]))
            if name is not None:
                values[name] = cell["raw"]
            for anchor in cell.get("links", []):
                _limit_link(anchor, base, directory, warnings)
                if name in ("raw_id", "title", "detail"):
                    links.append(anchor)
        raw_id = _literal(values.get("raw_id", ""))
        row["raw_id"] = raw_id
        row["title"] = values["title"]
        row["identity"] = [row["source_key"], raw_id] if raw_id else None
        row["identifier_status"] = "displayed" if raw_id else "pending"
        if not raw_id:
            warnings.append(dict(code="pending_identifier", field="raw_id", reference=row["reference"]))
        for name in ("tender_reference", "organisation", "closing", "opening", "published", "amendment"):
            row[name] = _literal(values.get(name, ""))
        row["extension"] = True if _key(row["amendment"] or "") in _EXTENSION else None
        row["detail_url"] = links[0]["url"] if len(links) == 1 else None
        row["search_url"] = search
        if links and not row["detail_url"]:
            session = any(link["ordinal"] in reader.session_links for link in links)
            code = "session_link" if session else "unresolved_detail"
            warnings.append(dict(code=code, field="detail_url", reference=row["reference"]))
