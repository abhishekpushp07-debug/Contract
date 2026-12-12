"""Caller-declared, independently cited board pages. No transport or lookup."""
from collections import Counter
from hashlib import sha256
import re
from urllib.parse import urlsplit

from adapter import replay
from policy.model import fields, require, rows
from rights.schema import canonical_origin
from .documents import bind_documents
from .inspection import _same_scope, _SCOPE
from .listing import ATTACHMENTS, CDN, TITLES, DetailTableReader, ListingReader, header
from .notices import audit, canonicalize, classify, confidence, invitation_results
from .reader import foreign, normalize


def _page(raw, index, warnings):
    fields(raw, "route identity request capture", "access max_bytes budget_ms")
    route = raw["route"]
    require(route in ("current", "archive", "detail"), "Unknown route")
    page = dict(page=index, route=route, status="held")
    if raw.get("access") != "public":
        warnings.append(dict(page=index, code="public_access_required"))
        return page, [], {}
    request = {k: v for k, v in raw.items() if k not in ("access", "route")}
    reader = DetailTableReader() if route == "detail" else ListingReader()
    report = replay(request, reader=reader)
    # Validate URLs and recover printed table coordinates below. The adapter
    # intentionally withholds all off-site targets, including the CDN.
    warnings.extend(dict(w, page=index) for w in report["warnings"]
                    if w["code"] not in ("unknown_column", "unsupported_link"))
    page["status"] = report["status"]
    if page["status"] != "parsed":
        return page, [], {}
    source = report["source"]
    require(all(len(source[k]) <= 256 for k in _SCOPE), "Oversized scope")
    require(len(raw["identity"]["links"]) <= 2048, "Oversized directory")
    page.update(source, access="public")
    links = {}
    for link in raw["identity"]["links"]:
        if _same_scope(source, link) and link["evidence"]["kind"] == "official":
            require(len(link["evidence"]["source"]) <= 512, "Oversized citation")
            links[link["url"]] = link["evidence"]
    return page, report["observations"], links


def _annexure(raw):
    return bool(re.search(r"\bannex(?:ure)?\b|अनुलग्नक", normalize(raw)))


def _target(link, page, name, directory, supplied, cdn):
    """A link never grants permission. Accept only known static declarations."""
    url = link["url"] or cdn.get(link["href_sha256"])
    if not url or name not in TITLES | ATTACHMENTS | {"detail"}:
        return None
    evidence = directory.get(url)
    if url in supplied:
        target = supplied[url]
        if target["status"] != "parsed" or target["route"] != "detail":
            return None
        evidence = target["evidence"]
    if url.lower().endswith(".pdf") and url not in supplied:
        role = "annexure" if name == "annexure" or _annexure(link["label"]) else "file"
        # A same-origin file is a reference from the cited row. CDN URLs
        # additionally require their own exact same-tenant directory entry.
        if link["url"] is None and not evidence:
            return None
        return "files", dict(url=url, host=urlsplit(url).hostname, role=role, sha256=None,
                             citation=evidence, basis="directory" if evidence else "row")
    path = urlsplit(url).path
    if (page["route"] != "detail" and evidence and link["url"] and not foreign(path)
            and not re.search(r"\.[a-z0-9]+$", path, re.I)
            and (name in TITLES or name == "detail" or normalize(link["label"]) in
                 {"details", "view details", "विवरण", "अधिक जानकारी"})):
        return "details", dict(url=url, citation=evidence, target_page=supplied.get(url, {}).get("page"))
    return None


def _records(page, entries, directory, supplied, warnings):
    cdn = {sha256(url.encode()).hexdigest(): url for url in directory if CDN.fullmatch(url)}
    detail = page["route"] == "detail"
    for entry in entries:
        table, index = map(int, entry["raw_id"].split(":"))
        where = dict(page=page["page"], table=table, row=index)
        item = dict(where, fields=[], titles=[], files=[], details=[], unresolved=[],
                    route=page["route"], observed_at=page["observed_at"], reference=entry["reference"],
                    start=None, end=None, deadline=None)
        for j, cell in enumerate(entry["fields"][2 if detail else 1:], 1):
            name, value = header(cell["label"]), cell["raw"]
            item["fields"].append(dict(column=j, name=name, label=cell["label"], raw=value))
            if not name:
                warnings.append(dict(where, code="unknown_column", column=j))
            elif name in TITLES and value.strip():
                language = name if name != "title" else None
                item["titles"].append(dict(column=j, language=language, raw=value))
            elif name in ("start", "end"):
                item[name] = value
            for anchor in cell.get("links", []):
                pointer = dict(where, column=j, ordinal=anchor["ordinal"], label=anchor["label"])
                result = _target(anchor, page, name, directory, supplied, cdn)
                if result is None:
                    item["unresolved"].append(pointer)
                    warnings.append(dict(where, column=j, ordinal=anchor["ordinal"], code="unresolved_link"))
                else:
                    kind, target = result
                    item[kind].append(dict(pointer, **target))
        if not detail:
            item["classification"] = classify(item["titles"], item["fields"])
        yield item


def _attach_details(items, attachments, warnings):
    counts = Counter(link["target_page"] for item in items for link in item["details"])
    for item in items:
        for link in item["details"]:
            index = link["target_page"]
            if index is None or counts[index] != 1:
                code = "detail_not_supplied" if index is None else "detail_ambiguous"
                warnings.append(dict(page=item["page"], ordinal=link["ordinal"], code=code))
                item["unresolved"].append(dict(page=item["page"], ordinal=link["ordinal"]))
                continue
            link["rows"] = []
            for record in attachments[index]:
                link["rows"].append({k: record[k] for k in ("table", "row", "reference", "fields")})
                if any(_annexure(title["raw"]) for title in record["titles"]):
                    for file in record["files"]:
                        file["role"] = "annexure"
                item["files"].extend(record["files"])
                item["unresolved"].extend(record["unresolved"])
        # Declared links and even supplied bytes cannot prove a complete bundle.
        item["files_complete"] = False
        item["file_state"] = "references_only" if item["files"] and not item["unresolved"] else "pending"


def _board(board):
    fields(board, "channel pages", "sample documents")
    require(board["channel"] in ("district", "municipal"), "Invalid board type")
    inputs = rows(board["pages"], "pages")
    require(1 <= len(inputs) <= 16, "Expected 1 to 16 pages")
    warnings, pages, supplied, parsed = [], [], {}, []
    scope = None
    for index, raw in enumerate(inputs, 1):
        page, entries, directory = _page(raw, index, warnings)
        pages.append(page)
        capture = raw["capture"]
        if isinstance(capture, dict) and isinstance(capture.get("url"), str):
            url = capture["url"]
            require(url not in supplied, "Duplicate capture URL")
            supplied[url] = page
        if page["status"] == "parsed":
            if scope is None:
                scope = page
            require(_same_scope(page, scope) and canonical_origin(page["url"]) == canonical_origin(scope["url"]),
                    "Unrelated capture")
            parsed.append((page, entries, directory))
    items, attachments = [], {}
    for page, entries, directory in parsed:
        records = list(_records(page, entries, directory, supplied, warnings))
        if page["route"] == "detail":
            attachments[page["page"]] = records
        else:
            items.extend(records)
    _attach_details(items, attachments, warnings)
    bind_documents(board.get("documents", []), items, warnings)
    source_key = scope["source_key"] if scope else None
    notices = canonicalize(items, source_key, warnings)
    status = "held" if not items else "parsed" if len(parsed) == len(pages) else "partial"
    routes = {page["route"] for page, _, _ in parsed}
    return dict(channel=board["channel"], status=status, source_key=source_key, pages=pages,
                warnings=warnings, notices=notices, invitations=invitation_results(notices),
                confidence=confidence(notices), audit=audit(board.get("sample", []), items, routes))


def inspect_boards(panel):
    fields(panel, "boards")
    inputs = rows(panel["boards"], "boards")
    require(1 <= len(inputs) <= 8, "Expected 1 to 8 boards")
    boards = [_board(board) for board in inputs]
    keys = [board["source_key"] for board in boards if board["source_key"]]
    require(len(keys) == len(set(keys)), "Repeated channel scope")
    states = {board["status"] for board in boards}
    status = states.pop() if len(states) == 1 else "partial"
    return dict(boards=boards, status=status, fetch_allowed=False, publish_allowed=False, coverage=None)
