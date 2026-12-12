"""Reconcile listing evidence within one tenant and one caller-supplied snapshot."""
from copy import deepcopy
from urllib.parse import urljoin

from adapter import replay
from network.policy import Blocked, parse
from policy.model import fields, require, rows, text
from rights.schema import canonical_origin
from sources.onboarding import evaluate
from .reader import ListingReader, project


_ROUTES = ("active", "latest", "corrigendum", "archive", "search")
_SCOPE = ("buyer", "source_id", "tenant", "selector")


def _label(value):
    text(value, "label")
    require(value.isprintable() and len(value) <= 128 and "://" not in value, "Invalid label")
    return value


def _prepare(tenant, assigned):
    fields(tenant, "buyer source_id tenant selector routes pages")
    scope = {key: _label(tenant[key]) for key in _SCOPE}
    routes = tenant["routes"]
    fields(routes, "home", " ".join(_ROUTES))
    fields(routes["home"], "url evidence")
    origin = canonical_origin(routes["home"]["url"])
    identities = {}
    for route, entry in routes.items():
        fields(entry, "url evidence", "default_window" if route == "active" else "")
        url = entry["url"]
        require(canonical_origin(url) == origin, "Wrong portal origin")
        try:
            target = parse(url, 2048)
        except Blocked as exc:
            raise ValueError("Invalid portal route") from exc
        if "default_window" in entry:
            _label(entry["default_window"])
        point = (target.origin, target.path, scope["selector"])
        require(point not in assigned, "Ambiguous route and selector")
        assigned.add(point)
        candidate = dict(scope, url=url, display_name=scope["tenant"])
        link = dict(scope, url=url, evidence=entry["evidence"])
        identity = dict(candidates=[candidate], links=[link])
        verified = evaluate(identity)["profiles"]
        require(len(verified) == 1, "Official citation required for each route")
        identities[route] = identity
        if route == "home":
            home = verified[0]
    pages = rows(tenant["pages"], "pages")
    require(0 < len(pages) <= len(_ROUTES), "Supply a bounded page set")
    return dict(scope=scope, identities=identities, key=home["source_key"], tenant=tenant,
                directory=urljoin(home["url"], "."))


def _page(item, source, directory, limits):
    fields(item, "route capture http_status", "closing_filter page page_cap")
    route, status = text(item["route"], "route"), item["http_status"]
    require(route in _ROUTES and route in source["identities"], "Unreviewed route")
    require(type(status) is int and 100 <= status <= 599, "Invalid HTTP status")
    number, cap = item.get("page", 1), item.get("page_cap")
    require(type(number) is int and 1 <= number <= 1000000, "Invalid page")
    if "page_cap" in item:
        require(type(cap) is int and number <= cap <= 1000000, "Outside page cap")
    if "closing_filter" in item:
        _label(item["closing_filter"])
    routes = source["tenant"]["routes"]
    query = dict(closing_filter=item.get("closing_filter"),
                 default_window=routes[route].get("default_window"), page=number, page_cap=cap)
    panel = dict(limits, identity=source["identities"][route], capture=item["capture"],
                 request=dict(source["scope"], operation="listing"))
    reader = ListingReader(route, status)
    report = replay(panel, reader=reader)
    search = routes.get("search", {}).get("url")
    project(report, reader, directory, search)
    capped = number == cap
    if report["next_page"] and cap is not None:
        next_index = report["next_page"]["page"]
        if next_index is None or not number < next_index <= cap:
            capped = True
    if capped:
        report["next_page"] = None
        report["warnings"].append(dict(code="page_cap", field="page_cap"))
    coverage = "unknown"
    if report["status"] in ("parsed", "empty"):
        coverage = "partial" if route == "latest" else "observed_page"
        if report["status"] == "empty" and route != "latest":
            coverage = "empty_for_query"
        if capped:
            coverage = "capped"
    return dict(report, route=route, query=query, http_status=status, coverage=coverage)


def _compare(active, latest):
    if not active or not latest or active["status"] != "parsed" or latest["status"] != "parsed":
        return None
    if (active["source"]["observed_at"] != latest["source"]["observed_at"]
            or any(active["query"][k] != latest["query"][k] for k in ("closing_filter", "default_window"))):
        return None
    active_ids = {r["raw_id"] for r in active["observations"] if r["raw_id"]}
    ticker_ids = {r["raw_id"] for r in latest["observations"]}
    if None not in ticker_ids and ticker_ids < active_ids:
        return True
    return None  # Two samples cannot establish completeness.


def _profile(source, directory, limits):
    tenant = source["tenant"]
    by_route = {}
    for item in tenant["pages"]:
        page = _page(item, source, directory, limits)
        route = page["route"]
        require(route not in by_route, "Conflicting samples for one route")
        by_route[route] = page
    support = dict.fromkeys((*_ROUTES, "award"), "unverified")
    for route, page in by_route.items():
        support[route] = page["status"]
    active = by_route.get("active")
    selected = active and active["status"] in ("parsed", "empty")
    ids = [r["raw_id"] for r in active["observations"] if r["raw_id"]] if selected else []
    return dict(source["scope"], source_key=source["key"], homepage=tenant["routes"]["home"]["url"],
                routes=deepcopy(tenant["routes"]), pages=list(by_route.values()), support=support,
                selected_route="active" if selected else None, active_ids=ids,
                ticker_truncated=_compare(active, by_route.get("latest")))


def inspect(panel):
    """Read one saved sample per cited route. No link, page or credential is requested."""
    fields(panel, "tenants", "max_bytes budget_ms")
    tenants = rows(panel["tenants"], "tenants")
    require(1 <= len(tenants) <= 8, "Supply one to eight tenants")
    limits = {name: panel[name] for name in ("max_bytes", "budget_ms") if name in panel}
    assigned = set()
    sources = [_prepare(tenant, assigned) for tenant in tenants]
    require(len({s["key"] for s in sources}) == len(sources), "Repeated tenant identity")
    profiles = []
    for source in sources:
        # Links on overlapping directories cannot establish a tenant from URL alone.
        directory = source["directory"]
        if any(other is not source and (other["directory"].startswith(directory)
               or directory.startswith(other["directory"])) for other in sources):
            directory = None
        profiles.append(_profile(source, directory, limits))
    return dict(profiles=profiles, fetch_allowed=False, withdrawals=[])
