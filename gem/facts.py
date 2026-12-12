"""Validate field-level evidence without following any destination."""
from datetime import datetime
from hashlib import sha256
import json
import re

from policy.model import fields, require, rows, text
from rights.schema import canonical_origin
from validators.metadata import utc
from .reader import BUYER, TIMES, label


_DOCS = ("bid_pdf", "annexure", "amendment", "specification", "attachment")


def page(review):
    at, total = review["page"], review["pages"]
    require(type(at) is int and type(total) is int and 1 <= at <= total <= 100000,
            "Invalid page citation")
    require(re.fullmatch("[a-f0-9]{64}", text(review["sha256"], "digest")), "Invalid digest")


def clock(raw):
    require(re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00))",
        text(raw, "clock")) and not raw.endswith("-00:00"), "Expected an explicit offset")
    return datetime.fromisoformat(raw)


def _locations(values):
    require(len(rows(values, "consignees")) <= 128, "Too many locations")
    for site in values:
        fields(site, "location", "name quantity unit")
        for key in ("location", "name", "unit"):
            if key in site:
                label(site[key])
        if "quantity" in site:
            value = site["quantity"]
            require(type(value) is int and 0 < value <= 10**15, "Invalid quantity")
    return values


def _documents(values, source, number, warn):
    require(len(rows(values, "documents")) <= 64, "Too many document references")
    result = []
    for pos, doc in enumerate(values, 1):
        fields(doc, "kind label access", "url number effective_at")
        role, access = doc["kind"], doc["access"]
        require(role in _DOCS, "Unsupported document class")
        require(access in ("public", "bidder_only", "unknown"), "Unknown visibility")
        item = dict(index=pos, kind=role, label=label(doc["label"]), access=access,
                    visibility="restricted" if access == "bidder_only" else access,
                    url=None, fetch_allowed=False, contents_verified=False)
        if role == "amendment":
            require(doc.get("number") == number, "Unrelated amendment")
            item.update(number=number, effective_at=None)
            if "effective_at" in doc:
                clock(doc["effective_at"])
                item["effective_at"] = doc["effective_at"]
            else:
                warn("unknown_effective_time", "documents", pos)
        else:
            require("number" not in doc and "effective_at" not in doc,
                    "Only amendments may state their target and effective time")
        if access != "public":
            warn(item["visibility"] + "_access", "documents", pos)
        elif "url" not in doc:
            warn("missing_url", "documents", pos)
        if "url" in doc:
            url = text(doc["url"], "file URL")
            try:
                require(access == "public" and len(url) <= 2048 and
                        canonical_origin(url) == canonical_origin(source["url"]), "Unsafe URL")
                item["url"] = url
            except ValueError:
                item["url_sha256"] = sha256(url.encode()).hexdigest()
                warn("withheld_url", "documents", pos)
        result.append(item)
    return result


def _proof(raw, documents, roles, pins):
    index = raw["document"]
    require(type(index) is int and 1 <= index <= len(documents), "Invalid document number")
    doc = documents[index - 1]
    require(doc["kind"] in roles and doc["visibility"] == "public" and doc["url"],
            "Expected a public document citation")
    page(raw)
    pin = raw["sha256"], raw["pages"]
    require(pins.setdefault(doc["url"], pin) == pin, "Conflicting document citations in one row")
    return dict(document=index, page=raw["page"], pages=raw["pages"], url=doc["url"],
                sha256=raw["sha256"], basis="caller_page_review")


def appearance(row, source, warnings):
    ref = row["reference"]
    cells = {f["label"]: f["cell"] for f in row["fields"]}
    raw = {f["label"]: json.loads(f["raw"]) for f in row["fields"] if f["name"] is None}

    def warn(code, key, index=None):
        item = dict(code=code, observation=ref, field=key)
        if index is not None:
            item["index"] = index
        warnings.append(item)

    listing = raw["listing_class"]
    require(listing in ("domestic", "global", "all"), "Unknown GeM view")
    require((source["channel"] == "gem") or "search_visible_at" not in raw,
            "Only the GeM register measures GeM search visibility")
    facts = dict(reference=ref, number=row["raw_id"], title=row["title"], listing_class=listing,
                 evidence=cells, search_lag_seconds=None, pdf_closing=None, specification=None)
    for key in (*BUYER, "status"):
        facts[key] = label(raw[key]) if key in raw else None
    for key in TIMES:
        if key in raw:
            clock(raw[key])
        facts[key] = raw.get(key)
    if facts["search_visible_at"]:
        visible = clock(facts["search_visible_at"])
        require(visible <= utc(source["observed_at"]), "Future visibility")
        if facts["issuer_published_at"]:
            lag = (visible - clock(facts["issuer_published_at"])).total_seconds()
            if lag >= 0:
                facts["search_lag_seconds"] = int(lag)
            else:
                warn("inconsistent_search_clocks", "search_visible_at")
        else:
            warn("missing_publication_clock", "issuer_published_at")
    facts["consignees"] = _locations(raw["consignees"]) if "consignees" in raw else None
    docs = facts["documents"] = _documents(raw.get("documents", []), source, facts["number"], warn)
    pins = {}
    if "specification" in raw:
        spec = raw["specification"]
        fields(spec, "document page pages sha256 version minimum")
        citation = _proof(spec, docs, ("specification", "bid_pdf", "amendment"), pins)
        facts["specification"] = dict(version=label(spec["version"]), minimum=label(spec["minimum"]),
                                      evidence=citation)
    if "pdf_closing" in raw:
        close = raw["pdf_closing"]
        fields(close, "document page pages sha256 closes_at")
        citation = _proof(close, docs, ("bid_pdf", "amendment"), pins)
        when = clock(close["closes_at"])
        facts["pdf_closing"] = dict(closes_at=close["closes_at"], evidence=citation)
        if facts["closes_at"] and clock(facts["closes_at"]) != when:
            warn("conflicting_closing_clocks", "closes_at")
    if not facts["closes_at"] and not facts["pdf_closing"]:
        warn("closing_unknown", "closes_at")
    if facts["closes_at"] and facts["opens_at"] and clock(facts["opens_at"]) < clock(facts["closes_at"]):
        warn("opening_before_close", "opens_at")
    return facts
