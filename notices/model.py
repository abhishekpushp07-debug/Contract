"""Build an evidence-linked, lot-scoped view from a checked local catalogue."""
from base64 import b64decode
from copy import deepcopy
from datetime import timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from cards.model import _clean, _link
from indexing.model import _local, bounded, digest, integer, scope, string
from policy.model import fields, instant, require, rows
from sources.trace import _check
from .page import render


ROOT = Path(__file__).resolve().parents[1]
IST = timezone(timedelta(minutes=330))


def _read(path):
    return json.loads((ROOT / path).read_bytes())


def _citation(url):
    parts = urlsplit(_link(url))
    require(re.fullmatch(r"[a-zA-Z0-9.-]+", parts.hostname)
            and (not parts.fragment or re.fullmatch(r"page=[1-9][0-9]{0,5}", parts.fragment))
            and not re.search(r"(?i)(;|\\|[\x00-\x1f]|(?:^|/)(?:token|session|ticket|login)(?:/|$))",
                              unquote(parts.path)), "Unstable citation")
    for key, value in parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True):
        require(key.casefold() in {"tenderd", "cor", "id", "tenderid", "page"}
                and re.fullmatch(r"[a-zA-Z0-9._-]{1,128}", value), "Unstable source parameter")
    return url


def _public_route(tender):
    # Attach hand-checked instructions only to the unchanged archived record.
    if tender not in _read("data/sample.json"):
        return None, None
    trace = _read("sources/data/traces.json").get(tender["id"])
    if not trace:
        return None, None
    _check(tender, trace)
    if not trace["destination"]:
        return trace, None
    entry, = [r for r in _read("public/portals.json")["entries"] if r["id"] == "state-br"]
    require(entry["area"] == "Bihar" and entry["name"].startswith(trace["destination"])
            and urlsplit(entry["url"]).hostname == "eproc2.bihar.gov.in", "Unbound listing")
    return trace, dict(destination=trace["destination"], instructions=_citation(trace["instructionsUrl"]),
                       listing=_citation(entry["url"]), transaction=None)


def _retained(record, file, tender, unit):
    fields(record, "body_b64 sha256 kind", "grant")
    body = b64decode(string(record["body_b64"], 8192), validate=True)
    checksum = sha256(body).hexdigest()
    require(body.startswith(b"%PDF-") and body.rstrip().endswith(b"%%EOF")
            and checksum == record["sha256"] and record["kind"] in ("original", "signed-original"),
            "Retained PDF disagrees with evidence")
    require(file["filename"] and file["filename"].lower().endswith(".pdf"), "Expected PDF file")
    file.update(sha256=checksum, kind=record["kind"])
    if "grant" in record:
        expected = dict(tenant="archive", issuer=tender["buyer"], source=tender["source"],
                        canonical_id=tender["id"], lot=unit["id"], citation=file["url"],
                        sha256=checksum, purpose="download-original")
        require(record["grant"] == expected, "Download grant outside file or lot")
        file.update(access="downloadable", download="data:application/pdf;base64," + record["body_b64"])


def _locate(locator, file):
    fields(locator, "label", "physical_page sheet cell")
    name = string(locator["label"])
    base = file["url"].split("#")[0]
    path = urlsplit(base).path
    if "physical_page" in locator:
        fields(locator, "label physical_page")
        number = integer(locator["physical_page"], 1, 100000)
        require(path.lower().endswith(".pdf"), "Physical page requires a PDF")
        file["locator"] = dict(label=name, location=f"Physical page {number}", url=f"{base}#page={number}")
    else:
        fields(locator, "label sheet cell")
        sheet, cell = string(locator["sheet"], 31), string(locator["cell"], 10)
        address = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]{0,6})", cell)
        require(re.search(r"(?i)\.xlsx?$", path) and not re.search(r"[!\[\]*?:/\\]", sheet)
                and address and (len(address[1]) < 3 or address[1] <= "XFD")
                and int(address[2]) <= 1048576, "Expected a worksheet cell")
        file["locator"] = dict(label=name, location=f"{sheet}!{cell}", url=base)


def _document(item, extra, tender, unit):
    url = _citation(item["url"])
    path = urlsplit(url).path
    filename = unquote(path.rsplit("/", 1)[-1]) if re.search(r"(?i)\.(pdf|xlsx?|zip|csv|dwg|docx?)$", path) else None
    if filename:
        require("/" not in string(filename, 1024), "Ambiguous filename")
    file = dict(role=item["label"], url=url, access="source-only", filename=filename, note=item.get("note"))
    fields(extra, "", "url retained restricted locator version supersedes reply size_bytes")
    if "restricted" in extra:
        fields(extra, "url restricted")
        file.update(access="restricted", reason=string(extra["restricted"]))
    if "retained" in extra:
        _retained(extra["retained"], file, tender, unit)
        require(file["access"] != "downloadable" or item.get("access") == "mirrored",
                "Source-only citation cannot authorize redistribution")
    if "locator" in extra:
        _locate(extra["locator"], file)
    if "version" in extra:
        file.update(version=string(extra["version"]), status="current")
    if "supersedes" in extra:
        require("version" in file, "Unversioned replacement")
        file["supersedes"] = string(extra["supersedes"])
    if "reply" in extra:
        reply = extra["reply"]
        fields(reply, "question response")
        require("minutes" in file["role"].casefold(), "Unattributed reply")
        file["reply"] = dict(question=string(reply["question"]), response=string(reply["response"], 1024))
    if "size_bytes" in extra:
        file["size_bytes"] = integer(extra["size_bytes"])
    return file


def _documents(tender, unit, review):
    files, lookup, versions = [], {}, {}
    for extra in rows(review.get("documents", []), "documents"):
        fields(extra, "url", "retained restricted locator version supersedes reply size_bytes")
        name = string(extra["url"], 1024)
        require(name not in lookup, "Duplicate document review")
        lookup[name] = extra
    items = list(unit["evidence"])
    if "submissionStartEvidence" in unit and unit["submissionStartEvidence"] not in items:
        items.append(unit["submissionStartEvidence"])
    for item in items:
        file = _document(item, lookup.pop(item["url"], {}), tender, unit)
        if "version" in file:
            key = file["role"], file["version"]
            require(key not in versions, "Duplicate version")
            versions[key] = file
        files.append(file)
    require(not lookup, "Document outside lot")
    # Page anchors cannot bypass a restriction imposed on the same physical file.
    restricted = {f["url"].split("#")[0] for f in files if f["access"] == "restricted"}
    for file in files:
        require(file["access"] == "restricted" or file["url"].split("#")[0] not in restricted,
                "Conflicting document access")
    for change in unit["changes"]:
        require(change["evidence"]["url"].split("#")[0] not in restricted, "Restricted correction")
    for key, file in versions.items():
        if "supersedes" in file:
            earlier = versions.get((key[0], file["supersedes"]))
            require(earlier and earlier["status"] == "current" and earlier["url"] != file["url"],
                    "Unbound or repeated replacement")
            earlier["status"] = "historical"
    for role in {key[0] for key in versions}:
        chain = [f for (name, _), f in versions.items() if name == role]
        current = [f for f in chain if f["status"] == "current"]
        require(len(current) == 1, "Ambiguous current version")
        cursor, visited = current[0], set()
        while cursor["version"] not in visited:
            visited.add(cursor["version"])
            if "supersedes" not in cursor:
                break
            cursor = versions[role, cursor["supersedes"]]
        require(len(visited) == len(chain), "Disconnected version chain")
    return files


def _package(tender, unit, doc, review, trace, route):
    fields(review, "", "id documents missing deposit_sources active files_unavailable")
    files = _documents(tender, unit, review)
    citations = {f["url"] for f in files if f["access"] != "restricted"}
    gaps = []
    for attachment in rows(review.get("missing", []), "missing"):
        fields(attachment, "name cited_by")
        name = string(attachment["name"])
        require(string(attachment["cited_by"], 1024) in citations and
                all(f["role"] != name for f in files), "Unbound or contradicted attachment gap")
        gaps.append(dict(attachment, status="missing"))
    if route:
        require(unit["evidence"][0]["url"] in citations, "Restricted bidding instructions")
        gaps.append(dict(name="BOQ", status="unverified", cited_by=unit["evidence"][0]["url"]))
    amounts = []
    for claim in rows(review.get("deposit_sources", []), "deposit_sources"):
        fields(claim, "amount url")
        require(string(claim["url"], 1024) in citations, "Missing EMD source")
        amounts.append(dict(amount=integer(claim["amount"], 0), url=claim["url"]))
    if amounts:
        require(len({a["amount"] for a in amounts}) > 1 and len({a["url"] for a in amounts}) == len(amounts),
                "Expected conflicting EMD sources")
    status = unit.get("status", "unknown")
    if "active" in review:
        require(review["active"] is True and status == "unknown", "Conflicting lot status")
        status = "active at observation"
    for c in unit["changes"]:
        _citation(c["evidence"]["url"])
    health = "unknown"
    if "files_unavailable" in review:
        event = review["files_unavailable"]
        fields(event, "listing file checked")
        require(event["listing"] == tender["source"] and string(event["file"], 1024) in citations
                and event["checked"] == tender["checked"], "Unbound outage")
        health = "listing available, document route unavailable"
    return dict(scope=scope(doc), id=unit["id"], title=unit["title"], status=status,
                deadline=unit.get("deadline"), time_zone=unit.get("timeZone", "IST" if trace else None),
                start=unit.get("submissionStart"), changes=unit["changes"], documents=files, missing=gaps,
                estimate=unit.get("estimate"), emd=None if amounts else unit.get("emd"),
                emd_conflicts=amounts, notes=unit["notes"], health=health, bidding_route=route,
                warnings=doc["warnings"], **({"emd_percent": unit["emdPercent"]} if "emdPercent" in unit else {}))


def _record(archive, canonical_id):
    records = rows(archive, "archive")
    require(1 <= len(records) <= 64, "Archive size")
    ids = set()
    selected = None
    for tender in records:
        require(isinstance(tender, dict), "Expected invitation")
        name = string(tender.get("id"), 128)
        require(name not in ids, "Ambiguous canonical ID")
        ids.add(name)
        if name == canonical_id:
            selected = tender
    require(selected, "Unknown canonical ID")
    return selected, ids


def render_detail(canonical_id, *, archive=None, lot=None, review=None):
    """Resolve an exact canonical ID. Use the public sample unless an archive is supplied."""
    bounded([canonical_id, archive, lot, review])
    string(canonical_id, 128)
    if lot is not None:
        string(lot, 128)
    source = _read("data/sample.json") if archive is None else archive
    tender, ids = _record(source, canonical_id)
    docs = _clean(tender)
    _citation(tender["source"])
    trace, route = _public_route(tender)
    observed = instant(tender["checked"])
    if review is None:
        review = {}
    else:
        fields(review, "tender_sha256", "portal_id first_seen published_ist predecessor successor retired "
               "lots ticket_expires revision cached_revision")
        require(review["tender_sha256"] == digest(tender), "Review outside invitation edition")
    issued = tender.get("issued") or (trace and trace["issuedOn"])
    if issued:
        require(issued <= observed.astimezone(IST).date().isoformat(), "Future issue date")
    if "published_ist" in review:
        local = string(review["published_ist"])
        _, utc = _local(local, False)
        require(instant(utc) <= observed, "Future publication")
    if "first_seen" in review:
        require(instant(review["first_seen"]) <= observed, "Reversed observations")
    if "ticket_expires" in review:
        require(instant(review["ticket_expires"]) > observed, "Expired ticket")
    if "portal_id" in review:
        string(review["portal_id"], 128)
    if "revision" in review:
        integer(review["revision"])
    if "cached_revision" in review:
        require(integer(review["cached_revision"]) <= integer(review.get("revision")), "Future cache")
    retired = review.get("retired", False)
    require(type(retired) is bool and ("successor" not in review or retired), "Invalid retirement")
    relations = {}
    for role in ("predecessor", "successor"):
        if role in review:
            edge = review[role]
            fields(edge, "id citation")
            related = string(edge["id"], 128)
            require(related in ids - {canonical_id} and related not in [v["id"] for v in relations.values()]
                    and _citation(edge["citation"]) == tender["source"], "Unbound relation")
            other, _ = _record(source, related)
            _clean(other)
            require(other["buyer"] == tender["buyer"], "Unrelated issuer")
            relations[role] = dict(id=related, url="/?" + urlencode({"tender": related}), citation=edge["citation"])
    lookup = {}
    for item in rows(review.get("lots", []), "lots"):
        require(isinstance(item, dict), "Expected lot review")
        code = string(item.get("id"), 128)
        require(code not in lookup, "Duplicate lot review")
        lookup[code] = item
    packages = []
    for unit, doc in zip(tender["lots"], docs, strict=True):
        package = _package(tender, unit, doc, lookup.pop(unit["id"], {}), trace, route)
        if issued and package["deadline"]:
            require(issued <= package["deadline"][:10], "Issue after closing")
        require(not retired or package["status"] != "active at observation", "Retired active lot")
        if lot is None or package["id"] == lot:
            packages.append(package)
    require(packages and not lookup, "Unknown lot")
    selector = dict(tender=canonical_id)
    if lot is not None:
        selector["lot"] = lot
    view = dict(mode="archive", canonical_id=canonical_id, permalink="/?" + urlencode(selector),
                title=tender["title"], issuer=tender["buyer"], reference=tender["reference"],
                portal_id=review.get("portal_id"), source=tender["source"], issued=issued,
                published_ist=review.get("published_ist"), first_seen=review.get("first_seen"),
                checked=tender["checked"], evidence_sha256=digest(tender), revision=review.get("revision"),
                stale_cache=review.get("cached_revision") is not None and review["cached_revision"] != review["revision"],
                relations=relations, retired=retired, lots=packages)
    view["html"] = render(view)
    return deepcopy(view)
