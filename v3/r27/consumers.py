"""R27.21-25 consumers: render the API page for both layouts and compare cards to records."""
from html import escape
from html.parser import HTMLParser
from urllib.parse import quote

LAYOUTS = ("desktop", "phone")
CARD_FIELDS = ("id", "title", "closing", "estimate", "checked")


def _card(item, tag):
    closing = item["closing"]
    when = (f'<time data-field="closing" datetime="{escape(closing["value"])}" '
            f'data-precision="{closing["precision"]}">{escape(closing["value"].replace("T", " "))}'
            f'{" " + closing["zone"] if "zone" in closing else ""}</time>') if closing else \
        '<span data-field="closing">Unconfirmed</span>'
    value = item["estimate_inr"]
    return (f'<{tag} class="notice" data-id="{escape(item["id"])}"><h3 data-field="title">{escape(item["title"])}</h3>'
            f'{when}<span data-field="estimate">{escape(value) if value is not None else "Unknown"}</span>'
            f'<time data-field="checked" datetime="{escape(item["checked"])}">Last checked</time></{tag}>')


def render(pages, layout):
    """R27.21 one typed page list, two layouts; neither layout reorders, filters or truncates."""
    if layout not in LAYOUTS:
        raise ValueError("Unknown layout")
    first = pages[0]
    edition = first["edition"]
    head = [f'<main data-edition="{escape(edition["name"])}" data-snapshot="{escape(edition["snapshot"] or "")}">']
    for w in first["warnings"]:
        text = {"feed_unavailable": "Current notices are unavailable. No archived notice is shown here.",
                "feed_stale": "Current notices may be out of date."}.get(w["code"], "Check this edition.")
        head.append(f'<p role="alert" data-warning="{escape(w["code"])}" data-for="{escape(w["edition"])}">'
                    f'{escape(text)}</p>')
    if "archive" in first.get("alternatives", {}):
        head.append(f'<a data-archive-link href="{escape(first["alternatives"]["archive"])}">Open the archive</a>')
    items = [item for page in pages for item in page["items"]]
    if layout == "desktop":
        body = '<table><tbody>' + "".join(_card(i, "tr") for i in items) + '</tbody></table>'
    else:
        body = '<div class="cards">' + "".join(_card(i, "article") for i in items) + '</div>'
    return "".join(head) + body + "</main>"


class _Cards(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cards, self.warnings, self.archive_link, self.edition, self._field = [], [], None, None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "main":
            self.edition = a.get("data-edition")
        if "data-warning" in a:
            self.warnings.append((a["data-warning"], a.get("data-for")))
        if "data-archive-link" in a:
            self.archive_link = a.get("href")
        if "data-id" in a:
            self.cards.append({"id": a["data-id"]})
        field = a.get("data-field")
        if field and self.cards:
            if tag == "time":
                self.cards[-1][field] = a["datetime"]
            else:
                self._field = field

    def handle_data(self, data):
        if self._field:
            self.cards[-1][self._field] = data
            self._field = None


def read(html):
    """R27.21/25 recover the rendered cards, warnings, edition and archive link."""
    parser = _Cards()
    parser.feed(html)
    return {"cards": parser.cards, "warnings": parser.warnings, "archive_link": parser.archive_link,
            "edition": parser.edition}


def expected_card(item):
    closing = item["closing"]["value"] if item["closing"] else "Unconfirmed"
    return {"id": item["id"], "title": item["title"], "closing": closing,
            "estimate": item["estimate_inr"] if item["estimate_inr"] is not None else "Unknown",
            "checked": item["checked"]}


def compare(pages, cards):
    """R27.25 position-by-position comparison of cards with API records; returns the mismatches."""
    records = [expected_card(i) for page in pages for i in page["items"]]
    out = [{"position": n, "field": f} for n, (r, c) in enumerate(zip(records, cards))
           for f in CARD_FIELDS if r.get(f) != c.get(f)]
    if len(records) != len(cards):
        out.append({"position": min(len(records), len(cards)), "field": "count"})
    return out


class Site:
    """R27.21-25 the website consumer: request the chosen edition only, load more by cursor."""

    def __init__(self, api, version="v1"):
        self.api, self.version, self.requests = api, version, []

    def view(self, query_string, layout="desktop", pages=1):
        base = "/api/" + self.version + "/tenders" + ("?" + query_string if query_string else "")
        url, bodies = base, []
        while url and len(bodies) < pages:
            self.requests.append(url)
            response = self.api.get(url)
            if response.status != 200:
                return {"status": response.status, "error": response.json()["error"]["code"], "pages": bodies}
            page = response.json()
            bodies.append(page)
            nxt = page["next"]
            url = base + ("&" if "?" in base else "?") + "cursor=" + quote(nxt, safe="") if nxt else None
        return {"status": 200, "pages": bodies, "html": render(bodies, layout)}
