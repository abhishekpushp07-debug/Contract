"""Inspect a finite set of independent saved registers. No requests are issued."""
from adapter import replay
from policy.model import fields, require, rows, text

from .notice import connect, interpret
from .reader import CHANNELS, RegisterReader

_PAGE_FIELDS = "family channel identity request capture"
_LIMITS = "max_bytes budget_ms"
_SCOPE = {"railway": ("zone_code", "Zone Code"), "roads": ("package", "Package")}


def _route(page, index, warnings):
    fields(page, _PAGE_FIELDS, _LIMITS + " access zone_code package")
    family, channel = text(page["family"], "family"), text(page["channel"], "channel")
    require(channel in CHANNELS.get(family, {}), "Unknown sector route")
    request = page["request"]
    require(isinstance(request, dict), "Expected adapter request")

    def hold(reason):
        warnings.append(dict(page=index, code=reason))
        return dict(page=index, status="held", reason=reason), []

    if page.get("access") != "public":
        return hold("public_access_required")

    scope = {}
    if request.get("operation") == "detail" and family in _SCOPE:
        arg, column = _SCOPE[family]
        if not page.get(arg):
            return hold("missing_" + arg)
        scope[column] = text(page[arg], arg)
    for optional in ("zone_code", "package"):
        if optional in page:
            require(family in _SCOPE and _SCOPE[family][0] == optional and scope,
                    "Unexpected detail scope")

    reader = RegisterReader(family, channel, scope)
    panel = {k: page[k] for k in ("identity request capture " + _LIMITS).split() if k in page}
    report = replay(panel, reader=reader)
    for warning in report["warnings"]:
        if warning["code"] == "unknown_column" and warning["label"] in reader.labels:
            continue
        warnings.append(dict(warning, page=index))
    if report["status"] != "parsed":
        return dict(page=index, status=report["status"]), []

    require(all(len(report["source"][k]) <= 256 for k in ("buyer", "tenant", "source_id", "selector")),
            "Oversized source label")
    route = dict(report["source"], page=index, family=family, channel=channel,
                 role=CHANNELS[family][channel], status="parsed", access="public",
                 operation=report["operation"], capabilities=dict(
                     discovery="observed_offline" if report["operation"] == "listing" else None,
                     detail="observed_offline" if report["operation"] == "detail" else None,
                     documents=None))
    records = [interpret(row, route, reader.labels, warnings) for row in report["observations"]]
    return route, records


def _package_matches(record, package):
    return record["package"] == package


def _summary(record):
    return {k: record[k] for k in ("reference", "source_key", "raw_id", "package")}


def _lookup(query, routes, records):
    fields(query, "source_key raw_id", "zone_code package")
    for key, value in query.items():
        text(value, key)
    route = routes.get(query["source_key"])
    if not route:
        return dict(status="held", reason="source_unavailable", matches=[])
    family = route["family"]
    if family in _SCOPE:
        required = _SCOPE[family][0]
        if required not in query:
            return dict(status="held", reason="missing_" + required, matches=[])
    require(set(query) <= {"source_key", "raw_id", _SCOPE.get(family, (None,))[0]},
            "Unrelated scope")
    matches = [_summary(row) for row in records
               if row["source_key"] == query["source_key"] and row["raw_id"] == query["raw_id"]
               and (family != "railway" or row["buyer"]["zone_code"] == query["zone_code"])
               and (family != "roads" or _package_matches(row, query["package"]))]
    if len(matches) > 1:
        return dict(status="held", reason="ambiguous", matches=[])
    return dict(status="matched" if matches else "unresolved", matches=matches)


def _filter(query, records):
    fields(query, "kind value")
    kind = query["kind"]
    require(kind in ("station", "airport"), "Unknown worksite type")
    key = "code" if kind == "station" else "name"
    value = text(query["value"], "worksite")
    return [dict(_summary(row), worksite=site) for row in records for site in row["worksites"]
            if site["kind"] == kind and site[key] == value]


def inspect(panel):
    """Bind each page independently. Failed pages contribute no facts or capability."""
    fields(panel, "pages", "lookup worksite")
    pages = rows(panel["pages"], "pages")
    require(1 <= len(pages) <= 16, "Expected 1 to 16 pages")
    records, registry, warnings, routes = [], [], [], {}
    for index, page in enumerate(pages, 1):
        route, items = _route(page, index, warnings)
        registry.append(route)
        if route["status"] == "parsed":
            key = route["source_key"]
            bound = routes.setdefault(key, route)
            require(all(bound[k] == route[k] for k in ("family", "channel", "selector")),
                    "Conflicting source roles")
            records.extend(items)
    connect(records, warnings)
    status = "parsed" if all(r["status"] == "parsed" for r in registry) else (
        "partial" if records else "held")
    return dict(status=status, fetch_allowed=False, publish_allowed=False, coverage=None,
                registry=registry, records=records, warnings=warnings,
                lookup=_lookup(panel["lookup"], routes, records) if "lookup" in panel else None,
                matches=_filter(panel["worksite"], records) if "worksite" in panel else None)
