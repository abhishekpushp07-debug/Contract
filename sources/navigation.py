"""Check cited navigation observations for verified, inactive source tenants."""

from calendar import monthrange
from datetime import date
from urllib.parse import unquote, urlsplit

from policy.model import fields, require, rows
from . import onboarding
from .graph import _evidence, _host, _label


_SCOPE = "buyer source_id tenant selector"
_EXTRA = {
    "listing": "public",
    "filter": "parameter default",
    "detail": "row_reference reference",
    "amendment": "reference amendment_reference",
    "award": "",
    "archive": "earliest",
    "document": "reference",
}


def _scope(row, entry):
    return tuple(_label(row[key], key) for key in _SCOPE.split()) + (entry,)


def _route(row):
    require(isinstance(row, dict), "Expected a navigation observation")
    role = _label(row.get("role"), "role")
    require(role in _EXTRA, "Unknown navigation role")
    fields(row, f"{_SCOPE} entry_url role from_url url evidence {_EXTRA[role]}")
    for key in ("entry_url", "from_url", "url"):
        _host(row[key])
    for key in _EXTRA[role].split():
        if key != "public":
            _label(row[key], key)
    citation = _evidence(row["evidence"])
    require(citation["kind"] == "official", "Each route needs official evidence")
    return dict(row, evidence=citation)


def _page(url):
    # Reject alternative spellings of a page used to stand in for another role.
    # Matching a recorded parent still requires the exact URL.
    page = urlsplit(url)
    return page.hostname, unquote(page.path).rstrip("/")


def _archive_years(row):
    earliest = date.fromisoformat(row["earliest"])
    observed = date.fromisoformat(row["evidence"]["observed_at"][:10])
    require(earliest.isoformat() == row["earliest"] and earliest < observed,
            "Expected an earlier archive boundary in YYYY-MM-DD")
    # Only report an exact calendar interval. Keep both dates for partial years.
    day = min(observed.day, monthrange(earliest.year, observed.month)[1])
    if (earliest.month, earliest.day) == (observed.month, day):
        return observed.year - earliest.year
    return None


def _project(entry, routes):
    by_role = {role: [] for role in _EXTRA}
    for row in routes:
        by_role[row["role"]].append(row)
    require(len(by_role["listing"]) == 1, "Expected one public listing per tenant")
    listing, = by_role["listing"]
    require(listing["public"] is True, "Expected a public listing")
    for role in ("listing", "award", "archive"):
        require(len(by_role[role]) <= 1, f"Duplicate {role} observation")
        for row in by_role[role]:
            require(row["from_url"] == entry, f"Expected {role} link from verified entry")

    parameters = set()
    for row in by_role["filter"]:
        require(row["from_url"] == row["url"] == listing["url"], "Filter belongs to another listing")
        require(row["parameter"] not in parameters, "Duplicate listing parameter")
        parameters.add(row["parameter"])

    details = {}
    for row in by_role["detail"]:
        ref = row["reference"]
        require(row["from_url"] == listing["url"] and row["row_reference"] == ref,
                "Detail must match its listing and row reference")
        require(ref not in details, "Ambiguous detail reference")
        details[ref] = row["url"]
    for row in by_role["amendment"] + by_role["document"]:
        require(details.get(row["reference"]) == row["from_url"], "Expected a matching detail page")

    ordered = []
    seen = {_page(entry)}
    for role, group in by_role.items():
        for row in sorted(group, key=lambda item: (item["url"], item.get("parameter", ""))):
            if role != "filter":
                page = _page(row["url"])
                require(page not in seen, f"Repeated destination for {role}")
                seen.add(page)
            ordered.append(row)
    archive = by_role["archive"]
    return dict(public_path=[entry, listing["url"]], routes=ordered,
                archive_limit_years=_archive_years(archive[0]) if archive else None,
                document_hosts=sorted({_host(row["url"]) for row in by_role["document"]}),
                downloader_active=False)


def evaluate(panel):
    """Attach observations to the exact verified entries. Omitted routes make no claim."""
    fields(panel, "identity navigation")
    result = onboarding.evaluate(panel["identity"])
    groups = {_scope(profile, profile["url"]): [] for profile in result["profiles"]}
    require(groups, "Navigation requires a verified source tenant")
    for observation in rows(panel["navigation"], "navigation"):
        row = _route(observation)
        scope = _scope(row, row["entry_url"])
        require(scope in groups, "Navigation does not match a verified tenant entry")
        groups[scope].append(row)
    for profile in result["profiles"]:
        entry = profile["url"]
        profile["navigation"] = _project(entry, groups[_scope(profile, entry)])
    return result
