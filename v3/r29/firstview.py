"""R29 group 1 (first view): edition resolution, archive isolation, coverage link, filter restore, badges."""
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo

from v3.r29.core import Rejected, digest, fold

IST = ZoneInfo("Asia/Kolkata")
ROUTE_KEYS = ("q", "edition", "department", "district", "cursor", "notice", "lot")
FILTER_KEYS = ("q", "department", "district")


def parse_route(url):
    """R29.02 Route state from a URL; unknown or repeated keys are refused rather than guessed."""
    pairs = parse_qsl(urlsplit(url).query, keep_blank_values=False)
    seen = {}
    for key, value in pairs:
        if key not in ROUTE_KEYS or key in seen:
            raise Rejected("unexpected_route_key", key=key)
        seen[key] = value.strip()
    return seen


def search(edition, route):
    """R29 Lot-level matching inside one edition: all query words and the district must hold on one lot."""
    words = fold(route.get("q", "")).split()
    hits = {}
    for n in edition["notices"]:
        if route.get("department") and n["authority"] != route["department"]:
            continue
        lots = [lot["id"] for lot in n["lots"]
                if (not route.get("district") or lot["district"] == route["district"])
                and all(w in fold(n["title"] + " " + lot["title"]).split() for w in words)]
        if lots:
            hits[n["id"]] = lots
    return {"edition": edition["id"], "ids": sorted(hits), "lots": hits}


class QueryCache:
    """R29.02 Results cache isolated by edition: the key carries the edition ID with the folded criteria."""

    def __init__(self):
        self.entries = {}
        self.runs = 0

    def key(self, edition_id, route):
        return (edition_id,) + tuple(fold(route.get(k, "")) for k in FILTER_KEYS + ("cursor",))

    def get(self, edition, route):
        key = self.key(edition["id"], route)
        if key not in self.entries:
            self.runs += 1
            self.entries[key] = search(edition, route)
        return self.entries[key]


def resolve_edition(route, pointer, editions):
    """R29.01/02/05 Blank route -> verified current pointer; the archive only on an explicit choice."""
    chosen = route.get("edition")
    if chosen:
        if chosen != "archive":
            raise Rejected("unknown_edition_choice", value=chosen)
        archive = editions.get(pointer.get("archive"))
        if not archive or not archive.get("verified") or archive["kind"] != "archive":
            raise Rejected("archive_unavailable")
        return archive
    current = editions.get(pointer.get("current") or "")
    if current and current.get("verified") and current["kind"] == "current":
        return current
    return None


def open_search(url, pointer, editions, cache, now):
    """R29.01/05 The page a visitor sees: results from one edition, or a warning with separate archive access."""
    route = parse_route(url)
    edition = resolve_edition(route, pointer, editions)
    archive_href = "/?" + urlencode({"edition": "archive"})
    if edition is None:
        return {"edition": None, "kind": "current", "ids": [], "lots": {},
                "warning": "Current notices are unavailable. No current results are shown.",
                "archive_link": {"href": archive_href, "label": "Open the archive separately"},
                "badge": "Current notices unavailable"}
    found = cache.get(edition, route)
    view = {"edition": edition["id"], "kind": edition["kind"], "ids": found["ids"], "lots": found["lots"],
            "warning": None, "badge": badge(edition, now)}
    view["archive_link"] = {"href": archive_href, "label": "Archive"} if edition["kind"] == "current" else None
    return view


def coverage_link(edition, channel_register):
    """R29.03 Coverage URL carries the active edition ID; its manifest is joined to named sources."""
    missing = [c for c in edition["manifest"] if c not in channel_register]
    if missing:
        raise Rejected("unregistered_channel", channels=missing)
    sources = sorted(channel_register[c]["name"] for c in edition["manifest"])
    return {"href": "/coverage?" + urlencode({"edition": edition["id"]}), "edition": edition["id"],
            "sources": sources, "label": f"Sources in edition {edition['id']} ({len(sources)})"}


class History:
    """R29.04 Minimal browser history: push and Back return stored URLs, never in-memory control state."""

    def __init__(self, url):
        self.entries, self.index = [url], 0

    def push(self, url):
        self.entries = self.entries[: self.index + 1] + [url]
        self.index += 1

    def back(self):
        if self.index == 0:
            raise Rejected("no_history")
        self.index -= 1
        return self.entries[self.index]


def controls(url, departments, districts):
    """R29.04 Department and district controls initialised from the restored URL; selected values are marked."""
    route = parse_route(url)

    def mark(options, value, name):
        if value and value not in {o["value"] for o in options}:
            raise Rejected("unknown_" + name, value=value)
        return [dict(o, selected=o["value"] == value) for o in options]

    return {"department": mark(departments, route.get("department"), "department"),
            "district": mark(districts, route.get("district"), "district"),
            "detail_open": "notice" in route}


def selected(control):
    return [o["label"] for o in control if o["selected"]]


def _instant(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(timezone.utc)


def badge(edition, now):
    """R29-1 Freshness badge: 'Live' only with its check time and only inside the edition's age limit."""
    built = _instant(edition["built_at"])
    shown = built.astimezone(IST).strftime("%d %b %Y, %H:%M IST")
    if edition["kind"] == "archive":
        return f"Archive edition {edition['id']} · built {shown}"
    limit = edition.get("max_age_minutes")
    age = (_instant(now) - built).total_seconds() / 60
    if not isinstance(limit, int) or limit <= 0 or age < 0:
        return f"Not live · freshness unknown · last checked {shown}"
    if age > limit:
        return f"Not live · stale · last checked {shown}"
    return f"Live · checked {shown}"


def view_digest(view):
    return digest(view)
