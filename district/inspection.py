"""Follow only cited, unambiguous navigation in a caller's saved district pages."""
from datetime import date, datetime
import re
from urllib.parse import urlsplit

from adapter import replay
from policy.model import fields, require, rows
from rights.schema import canonical_origin
from .reader import DistrictReader, column, foreign, normalize


_SCOPE = ("buyer", "source_id", "tenant", "selector")
_LABELS = {
    "notices": {"notice", "notices", "notice board", "public notices", "सूचना", "सूचनाएं", "सूचनाएँ",
                "सूचनायें", "सूचना पट्ट", "सूचना फलक"},
    "tender": {"tender", "tenders", "tender notices", "निविदा", "निविदाएं", "निविदाएँ", "निविदायें",
               "निविदा सूचना", "निविदा सूचना पत्र"},
    "archive": {"archive", "archives", "past notices", "past tenders", "tender archive",
                "archived notices", "पुरानी सूचनाएं", "पुरानी सूचनाएँ", "पुरानी निविदाएं",
                "संग्रह", "अभिलेखागार", "संग्रहित सूचना", "मागील सूचना"},
    "recruitment": {"recruitment", "recruitments", "recruitment results", "भर्ती", "भरती"},
}


def _role(label):
    parts = [part.strip() for part in normalize(label).split("/")]
    return next((role for role, names in _LABELS.items() if all(p in names for p in parts)), None)


def _same_scope(home, other):
    return all(home[k] == other[k] for k in _SCOPE)


def _read(page, i, warnings):
    fields(page, "identity request capture", "access max_bytes budget_ms")
    if page.get("access") != "public":
        warnings.append(dict(page=i, code="public_access_required"))
        return dict(page=i, status="held"), []
    report = replay({k: v for k, v in page.items() if k != "access"}, reader=DistrictReader())
    # Additional adapter cells hold local positions and the printed table columns.
    # Unknown table headers are reported below with their original coordinates.
    warnings.extend(dict(w, page=i) for w in report["warnings"] if w["code"] != "unknown_column")
    if report["status"] != "parsed":
        return dict(page=i, status=report["status"]), []
    source = report["source"]
    require(all(len(source[k]) <= 256 for k in _SCOPE), "Oversized scope")
    return dict(source, page=i, status="parsed", access="public", anchors=[]), report["observations"]


def _anchor(row, page, links, by_url, warnings):
    position, text, parent, issue = row["fields"]
    label = text["raw"]
    item = dict(page=page["page"], ordinal=int(position["raw"]), label=label,
                parent=int(parent["raw"]) if parent["raw"] else None, role=_role(label),
                url=None, target_page=None, citation=None)
    problem = issue["raw"]
    if not problem:
        link = text["links"][0]
        url = link["url"]
        target = by_url.get(url)
        # Each destination needs independent official evidence in the same scope.
        # replay() already validated every entry, including extra directory links.
        citation = target["evidence"] if target else links.get(url)
        if item["role"] in ("notices", "tender", "archive") and url and foreign(urlsplit(url).path):
            problem = "unrelated_branch"
        elif citation is None:
            problem = "uncited_target"
        else:
            require(len(citation["source"]) <= 512, "Oversized directory citation")
            item.update(url=url, citation=citation, target_page=target["page"] if target else None)
    if problem:
        item["reason"] = problem
        if item["role"] in ("tender", "archive", "notices") and problem != "control":
            warnings.append(dict(page=item["page"], ordinal=item["ordinal"], code=problem))
    return item


def _belongs(link, anchors, role, section):
    # A generic "Archive" under Recruitment must not acquire a tender role
    # merely because the site-wide menu is also printed on the tender page.
    parent = link["parent"]
    if parent is None:
        return True
    if role == "notices" or parent not in anchors:
        return False
    ancestor = anchors[parent]
    if role == "archive":
        if ancestor["role"] != "tender" or ancestor.get("reason") not in ("control", "self_link"):
            return False
        parent = ancestor["parent"]
        if parent is None:
            return True
        if parent not in anchors:
            return False
        ancestor = anchors[parent]
    return (ancestor["role"] == "notices" and ancestor["parent"] is None
            and (ancestor.get("reason") in ("control", "self_link")
                 or (ancestor["url"] and ancestor["url"] == section["url"])))


def _select(page, role, warnings, *, section=None, nested=False, exclude=()):
    if not page:
        return None
    choices = []
    anchors = {link["ordinal"]: link for link in page["anchors"]}
    for link in anchors.values():
        if nested and link["parent"] is None:
            continue
        if not _belongs(link, anchors, role, section):
            if link["role"] == role:
                warnings.append(dict(page=link["page"], ordinal=link["ordinal"], code="unrelated_branch"))
            continue
        if link["role"] != role:
            if role == "tender" and link["role"] is None:
                warnings.append(dict(page=link["page"], ordinal=link["ordinal"], code="unknown_category"))
            continue
        if link["url"]:
            if link["url"] in exclude:
                warnings.append(dict(page=link["page"], ordinal=link["ordinal"], code="route_cycle"))
            else:
                choices.append(link)
        elif (role == "notices" and link.get("reason") == "control"
              and any(child["parent"] == link["ordinal"] for child in page["anchors"])):
            choices.append(link)
    if len({link["url"] for link in choices}) > 1:
        warnings.append(dict(page=page["page"], code="ambiguous_" + role))
        return None
    if not choices:
        return None
    return dict(choices[0])


def _date(raw):
    value = raw.strip()
    try:
        if re.fullmatch("[0-9]{2}/[0-9]{2}/[0-9]{4}", value):
            return datetime.strptime(value, "%d/%m/%Y").date()
        if re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return date.fromisoformat(value)
    except ValueError:
        pass
    return None


def _item(page, row, warnings):
    position, *cells = row["fields"]
    table, index = map(int, position["raw"].split(":"))
    where = dict(page=page["page"], table=table, row=index)
    evidence, values = [], {}
    for j, entry in enumerate(cells, 1):
        name = column(entry["label"])
        evidence.append(dict(column=j, name=name, label=entry["label"], raw=entry["raw"]))
        if name:
            values[name] = entry["raw"]
        else:
            warnings.append(dict(where, code="unknown_column", column=j))
    observed = date.fromisoformat(page["observed_at"][:10])
    end = _date(values["end"])
    start = _date(values.get("start", ""))
    status = normalize(values.get("status", ""))
    expired = None
    if end is None:
        warnings.append(dict(where, code="unknown_end_date"))
    elif (start and start > end) or (values.get("start", "").strip() and not start):
        warnings.append(dict(where, code="inconsistent_dates"))
    elif status and status not in ("expired", "closed", "समाप्त"):
        warnings.append(dict(where, code="status_unresolved"))
    elif end < observed:
        expired = True
    else:
        warnings.append(dict(where, code="expiry_unconfirmed"))
    return dict(where, reference=row["reference"], title=values["title"],
                end_date=end.isoformat() if end else None, expired=expired, fields=evidence)


def inspect(panel):
    """Read a navigation panel or a set of scoped, directly cited board captures."""
    if isinstance(panel, dict) and "boards" in panel:
        from .boards import inspect_boards
        return inspect_boards(panel)
    fields(panel, "pages")
    inputs = rows(panel["pages"], "pages")
    require(1 <= len(inputs) <= 16, "Expected 1 to 16 pages")
    warnings, pages, entries, by_url = [], [], {}, {}
    supplied_urls = set()
    for i, supplied in enumerate(inputs, 1):
        page, entries[i] = _read(supplied, i, warnings)
        pages.append(page)
        capture = supplied["capture"]
        if isinstance(capture, dict) and isinstance(capture.get("url"), str):
            require(capture["url"] not in supplied_urls, "Duplicate capture")
            supplied_urls.add(capture["url"])
        if page["status"] == "parsed":
            by_url[page["url"]] = page
    result = dict(status="held", pages=pages, fetch_allowed=False, publish_allowed=False, coverage=None,
                  warnings=warnings, notices=None, tender=None, archive=None)
    home = pages[0]
    if home["status"] != "parsed":
        return result
    for page in by_url.values():
        require(_same_scope(page, home) and canonical_origin(page["url"]) == canonical_origin(home["url"]),
                "Unrelated district capture")
        i = page["page"]
        # A failed or restricted target cannot be restored by a directory-only link.
        links = {link["url"]: link["evidence"] for link in inputs[i - 1]["identity"]["links"]
                 if link["url"] not in supplied_urls and _same_scope(link, home)
                 and link["evidence"]["kind"] == "official"}
        for row in entries[i]:
            if row["fields"][0]["label"] == "Anchor":
                page["anchors"].append(_anchor(row, page, links, by_url, warnings))

    notices = result["notices"] = _select(home, "notices", warnings)
    if not notices:
        warnings.append(dict(page=1, code="notices_unresolved"))
        return result
    result["status"] = "parsed" if len(pages) == len(by_url) else "partial"
    linked = by_url.get(notices["url"])
    category = _select(linked, "tender", warnings, section=notices, exclude=(home["url"],))
    nested = _select(home, "tender", warnings, section=notices, nested=True,
                     exclude=(home["url"], notices["url"]))
    if (category and nested and category["url"] != nested["url"]
            or any(w["code"] == "ambiguous_tender" for w in warnings)):
        warnings.append(dict(page=1, code="category_conflict"))
        return result
    tender = result["tender"] = category or nested
    if not tender and (linked or not notices["url"]):
        warnings.append(dict(page=(linked or home)["page"], code="tender_unresolved"))
    current = by_url.get(tender["url"]) if tender else None
    archive = result["archive"] = _select(current, "archive", warnings, section=notices,
                                          exclude=(home["url"], notices["url"]))
    if archive:
        archive["items"] = []
        past = by_url.get(archive["url"])
        if past:
            records = [row for row in entries[past["page"]] if row["fields"][0]["label"] == "Position"]
            if len({row["raw_id"].split(":")[0] for row in records}) == 1:
                archive["items"] = [_item(past, row, warnings) for row in records]
            else:
                warnings.append(dict(page=past["page"], code="archive_rows_unresolved"))
        else:
            warnings.append(dict(page=current["page"], code="archive_not_supplied"))
    return result
