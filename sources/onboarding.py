"""Prepare shadow profiles from supplied candidate pages and dated agency links."""

from hashlib import sha256
import json
from urllib.parse import unquote, urlsplit

from policy.model import fields, require, rows
from .graph import _evidence, _host, _label


_SCOPE = "buyer source_id tenant selector url"


def _scope(row, extra):
    fields(row, f"{_SCOPE} {extra}")
    identity = tuple(_label(row[name], name) for name in ("buyer", "source_id", "tenant"))
    _host(row["url"])
    return identity, row["url"], _label(row["selector"], "selector")


def _source_key(identity):
    # JSON preserves the boundaries between opaque IDs, including embedded delimiters.
    encoded = json.dumps(identity, separators=(",", ":")).encode("ascii")
    return "src-" + sha256(encoded).hexdigest()


def _official_links(links):
    verified = {}
    for link in rows(links, "links"):
        scope = _scope(link, "evidence")
        citation = _evidence(link["evidence"])
        if citation["kind"] == "official":
            require(scope not in verified, "Duplicate official agency link")
            verified[scope] = citation
    return verified


def evaluate(panel):
    """Match exact agency observations. Never promote a profile or fetch a page.

    A link is a supplied observation of the buyer's directory, independent of
    the proposed display name. The observer is responsible for its classification.
    Each source tenant can have at most one verified candidate in this snapshot.
    """
    fields(panel, "candidates links")
    verified = _official_links(panel["links"])
    profiles, rejected = [], []
    selected, routes = set(), set()
    for candidate in rows(panel["candidates"], "candidates"):
        scope = _scope(candidate, "display_name")
        identity, url, selector = scope
        _label(candidate["display_name"], "display_name")

        # Reject conflicting assignments even if two spellings denote the same
        # homepage. Evidence matching itself always uses the literal URL.
        page = urlsplit(url)
        route = page.hostname, unquote(page.path) or "/", selector
        require(route not in routes, "Duplicate tenant selector on one page")
        routes.add(route)
        if scope not in verified:
            rejected.append(dict(candidate, reason="official_link_required"))
            continue
        require(identity not in selected, "Ambiguous official entry for source tenant")
        selected.add(identity)
        profiles.append(dict(candidate, source_key=_source_key(identity),
                             evidence=verified[scope], mode="shadow", active=False))
    return dict(profiles=profiles, rejected=rejected, fetch_allowed=False, onboarded=False)
