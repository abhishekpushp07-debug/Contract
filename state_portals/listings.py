"""Two issuer layouts without printed tender IDs. No implicit identity or pagination."""

from datetime import date
from hashlib import sha256
import json
import re
import time
from urllib.parse import urlsplit

from adapter import Context, TableReader, UnexpectedContent, Unreadable
from adapter.contract import MAX_BYTES, MAX_MS, _bind, _body, _limit
from adapter.html import _Register
from policy.model import fields, require, text
from rights.schema import canonical_origin


_HEADERS = {
    "meghalaya": ("Sl. No", "Title", "Department", "Date Released", "Last Date"),
    "tripura": ("Sr. No.", "Title", "Document", "End Date"),
}
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _clean(value):
    return " ".join(value.split())


def listing_date(raw, *, month_name=False):
    """Never depend on the process locale for the printed English month."""
    try:
        if month_name:
            match = re.fullmatch(r"([0-9]{1,2}) ([A-Za-z]{3}) ([0-9]{4})", raw)
            if match:
                return date(int(match[3]), _MONTHS.index(match[2]) + 1, int(match[1])).isoformat()
        else:
            match = re.fullmatch(r"([0-9]{2})-([0-9]{2})-([0-9]{4})", raw)
            if match:
                return date(int(match[3]), int(match[2]), int(match[1])).isoformat()
    except ValueError:
        pass
    return None


_LIFECYCLE = re.compile(
    r"(?:^| [-–—] |: |\()(?:public |tender |bid |contract |technical |financial |"
    r"notification of |notice of |declaration of |letter of |publication of ){0,3}"
    r"(?:corrigend(?:um|a)|addend(?:um|a)|amendments?|clarifications?|reply|replies|"
    r"responses? to|pre[- ]bid quer(?:y|ies)|extension of (?:time|date|deadline)|"
    r"cancell?ations?|withdrawals?|cancelled|awards?|results?)\b"
)
_ASSET_TRANSFER = re.compile(
    r"\b(?:sale|auction|disposal) of (?:the )?(?:(?:old|damaged|unserviceable|condemned|"
    r"obsolete|surplus|unused|office|government|immovable|movable|scrapped) )*"
    r"(?:assets?|boats?|vehicles?|properties|property|cars?|machinery|chairs?|furniture|"
    r"equipment|scrap|land|buildings?|stores?|goods|computers?)\b"
)


def _category(title):
    """Use the publication heading, distinguishing asset transfers from services."""
    words = title.casefold()
    if _LIFECYCLE.search(words) or re.search(
            r"\b(?:is cancelled|has been withdrawn|stands cancelled|corrigendum to|"
            r"extension of (?:the )?(?:bid |submission )?deadline)\b", words):
        return "lifecycle"
    if re.match(r"(?:public )?(?:disposal|sale notice|notice of sale|(?:e-)?auction|"
                r"notification|recruitment)\b", words) or _ASSET_TRANSFER.search(words):
        return "outside_scope"
    if re.match(r"(?:short |sealed )?(?:(?:notice )?inviting (?:eoi|bids?|quotation|tenders?)|"
                r"tenders? (?:regarding|notice|for|are invited)|request for (?:proposals?|quotations?)|"
                r"invitation (?:to|for) (?:tender|bid)s?|expression of interest|rfp|eoi|nit)\b", words):
        return "invitation"
    return "unclassified"


class _IssuerTable(_Register):
    def handle_starttag(self, tag, attrs):
        # These registers include accessible names and decorative icons inside
        # navigation anchors. No hidden fragment of a table is accepted.
        if (tag == "span" and self.anchor is not None and not self.in_table and
                attrs in ([("aria-hidden", "true")], [("class", "visually-hidden")])):
            self.checkpoint()
            self.hidden.append(tag)
            return
        super().handle_starttag(tag, attrs)


class IssuerReader(TableReader):
    operations = ("listing",)
    release = 1

    def __init__(self, layout):
        self.layout = layout
        self.name = layout + "-publications"

    def parse(self, body, *, context, checkpoint):
        try:
            html = body.decode("utf-8-sig")
            if not html.lstrip().startswith("<") or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", html):
                raise UnexpectedContent()
            reader = _IssuerTable(checkpoint)
            for start in range(0, len(html), 4096):
                checkpoint()
                reader.feed(html[start:start + 4096])
            reader.close()
            page = reader.page()
        except (UnicodeError, AssertionError) as exc:
            raise Unreadable() from exc
        if page.base or page.empty or not page.rows:
            raise Unreadable()
        if tuple(_clean(c.label) for c in page.rows[0].cells) != _HEADERS[self.layout]:
            raise Unreadable()
        return page


def _destination(origin, link, detail):
    href = link.href
    path = href.removeprefix(origin) if href.startswith(origin + "/") else href
    if detail:
        pattern = r"/tenders/content/[0-9]{1,32}"
    else:
        # Only spaces and parentheses may appear as escapes in these PDF paths.
        pattern = r"/sites/default/files/(?:[a-zA-Z0-9._~-]|%20|%28|%29)+\.[pP][dD][fF]"
    if len(href) <= 2048 and re.fullmatch(pattern, path):
        return origin + path
    return None


def _publication(row, source, layout, warnings):
    cells = row.cells
    n = row.index - 1
    values = [_clean(cell.raw) for cell in cells]
    title = values[1]
    if not re.fullmatch("[0-9]+", values[0]) or not title:
        raise Unreadable()
    detail = layout == "meghalaya"
    column = 1 if detail else 2
    if any(c.files for i, c in enumerate(cells) if i != column):
        raise Unreadable()
    links = cells[column].files
    if detail and (len(links) > 1 or (links and _clean(links[0].label) != title)):
        raise Unreadable()
    category = _category(title)
    reference = [source[k] for k in ("source_key", "url", "sha256", "observed_at")]
    reference.append(n)
    record = dict(row=n, serial=values[0], title=title, category=category, official_id=None,
                  reference=sha256(json.dumps(reference, separators=(",", ":")).encode()).hexdigest(),
                  source_key=source["source_key"], url=None if detail else source["url"],
                  fields=[dict(column=i, label=c.label, raw=c.raw) for i, c in enumerate(cells, 1)],
                  documents=[], department=(values[2] or None) if detail else None,
                  listing_end_label=_HEADERS[layout][-1], deadline=None)
    dates = [("listing_end", -1)]
    if detail:
        dates.append(("date_released", -2))
    for name, pos in dates:
        record[name] = listing_date(values[pos], month_name=detail)
        if not record[name]:
            warnings.append(dict(row=n, code="invalid_or_missing_date", field=name))
    if not links:
        warnings.append(dict(row=n, code="missing_link"))
    for link in links:
        target = _destination(canonical_origin(source["url"]), link, detail)
        if target is None:
            warnings.append(dict(row=n, code="unsupported_link", ordinal=link.ordinal,
                                 href_sha256=sha256(link.href.encode()).hexdigest()))
        elif detail:
            record.update(url=target, content_id=urlsplit(target).path.split("/")[-1],
                          anchor=link.ordinal)
        else:
            record["documents"].append(dict(url=target, label=_clean(link.label),
                                            anchor=link.ordinal, fetch_allowed=False))
    if category in ("lifecycle", "unclassified"):
        warnings.append(dict(row=n, code="parent_unverified" if category == "lifecycle"
                             else "classification_required"))
    return record


def inspect_listing(panel, *, clock_ns=time.monotonic_ns):
    """Use the shared scope, byte and cell readers with an ID-optional projection."""
    fields(panel, "layout identity request capture", "max_bytes budget_ms")
    layout = text(panel["layout"], "layout")
    require(layout in _HEADERS, "Unknown state layout")
    request = panel["request"]
    fields(request, "operation buyer source_id tenant selector")
    require(request["operation"] == "listing" and request["source_id"] == request["tenant"] == layout
            and request["selector"] == "tenders", "Wrong listing scope")
    limit = _limit(panel.get("max_bytes", MAX_BYTES), MAX_BYTES)
    budget = _limit(panel.get("budget_ms", 1000), MAX_MS)
    source = _bind(panel, request)
    require(source["url"] == f"https://{layout}.gov.in/tenders", "Wrong issuer page")
    capture = panel["capture"]
    reader = IssuerReader(layout)
    source["parser_version"] = f"{reader.name}-{reader.release}"
    base = dict(source=source, invitations=[], other_publications=[], next_page=None,
                coverage="single_saved_listing", archive="unverified", outcomes="unverified",
                fetch_allowed=False, withdrawals=[])

    def reject(status):
        return dict(base, status=status, warnings=[dict(code=status)])

    if not all(source[k] for k in ("observed_at", "fetched_at", "processed_at")):
        return reject("missing_provenance")
    require(source["processed_at"] >= max(source["observed_at"], source["fetched_at"]),
            "Invalid processing order")
    if capture["mime"] != reader.mime:
        return reject("unexpected_content")
    decoded = _body(capture, limit)
    if decoded is None:
        return reject("input_limit")
    body, source["sha256"] = decoded
    deadline = clock_ns() + budget * 1_000_000

    def checkpoint():
        if clock_ns() >= deadline:
            raise TimeoutError()

    try:
        ctx = Context("listing", None, source["source_key"], layout, "tenders", source["url"])
        page = reader.parse(body, context=ctx, checkpoint=checkpoint)
        warnings = [dict(code="no_printed_tender_id"), dict(code="submission_deadline_unverified")]
        invitations, others = [], []
        for row in page.rows:
            checkpoint()
            record = _publication(row, source, layout, warnings)
            (invitations if record["category"] == "invitation" else others).append(record)
        next_page = None
        if page.next_page:
            match = re.fullmatch(r"\?page=([0-9]{1,8})", page.next_page.href)
            if match and layout == "meghalaya":
                next_page = dict(page=int(match[1]), anchor=page.next_page.ordinal, fetch_allowed=False)
            warnings.append(dict(code="additional_page_unread" if next_page else "unsupported_navigation"))
        checkpoint()
        return dict(base, status="parsed", invitations=invitations, other_publications=others,
                    next_page=next_page, warnings=warnings)
    except TimeoutError:
        return reject("timeout")
    except UnexpectedContent:
        return reject("unexpected_content")
    except Unreadable:
        return reject("unparseable")
