"""Create a detached archive of scoped, evidence-linked lots."""
from datetime import timezone
import json
from pathlib import Path
import re

from geocoder import assign_locations
from geo.directory import day
from indexing import index_projection
from indexing.model import REMOVED, _local, digest, integer, project, scope, string
from policy.model import fields, instant, link, require, rows
from sources.onboarding import _source_key
from validators.metadata import stamp, utc


def _attach(documents, panel):
    """A reviewed city must belong to this invitation, current lot and edition."""
    result = assign_locations(panel)
    identity = result["scope"]
    current = {lot["id"]: lot for lot in result["lots"] if lot["status"] == "active"}
    assertions = {a["id"]: a for a in result["assertions"]}
    matched = 0
    for doc in documents:
        if doc["tender_id"] != identity["tender_id"]:
            continue
        require("geography" not in doc and doc["tenant"] == result["profile"]["tenant"]
                and all(doc[k] == identity[k] for k in ("selector", "source_key", "reference")),
                "Location evidence outside invitation")
        lot = current.get(doc["lot"])
        require(lot and lot["history"][-1]["revision"] == doc["revision"],
                "Location evidence outside lot revision")
        require(all(utc(result["evidence"][r["event"]]["observed_at"]) <= utc(doc["observed_at"])
                    for r in lot["history"]), "Future site evidence")
        matched += 1
        doc["geography"] = result["evidence_sha256"]
        sites = []
        for place in result["locations"]:
            if place["lot"] != doc["lot"] or place["role"] not in ("worksite", "delivery", "issuer"):
                continue
            proof = [assertions[i]["evidence"] for i in place["assertions"]]
            location = dict(place, evidence=proof, citation=proof[0]["citation"])
            if place["role"] == "issuer":
                doc["offices"].append(location)
            else:
                sites.append(location)
        reported = {(s["role"], s["key"]) for s in doc["locations"]}
        resolved = {(s["role"], s["district"]) for s in sites if s["district"]}
        require(not reported or reported == resolved, "Conflicting lot districts")
        doc["sites"] = sites
        if result["warnings"] or result["atlas"]["warnings"] or result["review"]:
            doc["warnings"].append("check_location_review")
    require(matched, "Unbound location panel")


def reviewed(filters):
    for key in ("selector", "tenant", "source_key"):
        string(filters[key])
    require(re.fullmatch(r"src-[0-9a-f]{64}", filters["source_key"]), "Source key")
    # Apply the same revision fence and tombstone policy as the durable index.
    projection = index_projection(dict(revisions=filters["revisions"]))
    documents = [d for d in projection["documents"]
                 if all(d[k] == filters[k] for k in ("source_key", "tenant", "selector"))]
    refs = {}
    for d in documents:
        ref = refs.setdefault(d["tender_id"], d["reference"])
        require(ref == d["reference"], "Conflicting parent reference")
        d["issued"] = d["publication"]["local"] if d["publication"] else None
        d["aliases"], d["offices"] = [], []
        d["sites"] = [dict(s, state=s["key"].split("/")[0], district=s["key"],
                           city=None, precision="district", name=None) for s in d["locations"]]
    panels = rows(filters.get("geography", []), "geography")
    require(len(panels) <= 16, "Location panel limit")
    for panel in panels:
        _attach(documents, panel)
    return documents


def _list(record, field, maximum=32):
    values = rows(record.get(field, []), field)
    require(len(values) <= maximum, "Archive field limit")
    return values


def _labels(record, name):
    return [string(label, 1024) for label in _list(record, name)]


def _citation(evidence):
    fields(evidence, "label url", "note")
    string(evidence["label"])
    if "note" in evidence:
        string(evidence["note"], 2048)
    return link(string(evidence["url"], 1024))


def _history(unit):
    for e in _list(unit, "evidence"):
        _citation(e)
    last = None
    for c in _list(unit, "changes"):
        fields(c, "from to evidence")
        _citation(c["evidence"])
        for name in ("from", "to"):
            _local(string(c[name]))
        require(last is None or last == c["from"], "Discontinuous correction")
        last = c["to"]
    if "status" in unit:
        require(unit["status"] in REMOVED and "deadline" not in unit, "Invalid removal")
    elif last:
        require(last == unit.get("deadline"), "Inconsistent correction")
    if "submissionStart" in unit or "submissionStartEvidence" in unit:
        _local(string(unit.get("submissionStart")))
        _citation(unit.get("submissionStartEvidence"))
    if "emd" in unit:
        integer(unit["emd"], 0)


def _states():
    # The website's directory is a label index at its own snapshot date.
    # Never infer a historic district key or city code from a printed name.
    source = Path(__file__).resolve().parents[1] / "geo/data/directory.json"
    directory = json.loads(source.read_bytes())
    current = directory["snapshot"]
    return {r["label"]: r["kind"] + ":" + r["state_code"].removeprefix("IN-")
            for r in directory["regions"]
            if r["kind"] in ("state", "ut") and r["verified"] and r["start"] <= current
            and (not r["end"] or current <= r["end"])}


def _sites(unit, states, source):
    names = _labels(unit, "workDistricts")
    if "workDistricts" in unit:
        require(names and len(set(names)) == len(names) and "district" not in unit,
                "Invalid work districts")
    elif "district" in unit:
        names.append(string(unit["district"]))
    if "city" in unit:
        names.append(string(unit["city"]))
    if "state" not in unit:
        require(not names, "Missing worksite state")
        return []
    label = string(unit["state"])
    return [dict(name=name, role="worksite", citation=source, state=states.get(label),
                 state_label=label, district=None, city=None, precision="printed_label")
            for name in names or [label]]


def _archive_lot(tender, unit, states, buyer, observed):
    fields(unit, "id title changes evidence notes",
           "state district city workDistricts aliases status deadline estimate emd "
           "submissionStart submissionStartEvidence")
    _history(unit)
    # These keys identify the local edition, without claiming a publisher ID.
    scope_id = (buyer, "catalogue", "archive")
    row = dict(buyer=buyer, tenant="archive", selector="notice", source_id="catalogue",
               source_key=_source_key(scope_id), tender_id=tender["id"], lot=unit["id"],
               reference=tender["reference"], title=unit["title"], observed_at=observed,
               lifecycle=unit.get("status", "unknown"), deadline=unit.get("deadline"),
               estimate_inr=unit.get("estimate"), revision=1,
               warnings=_labels(unit, "notes"))
    row["evidence"] = dict(scope=scope(row), revision=1, citation=tender["source"])
    doc = project(row)
    doc.update(issued=tender.get("issued"), notice=tender["title"], issuer=tender["buyer"],
               subject=tender["category"], checked=tender["checked"], offices=[],
               aliases=_labels(tender, "aliases") + _labels(unit, "aliases"),
               sites=_sites(unit, states, tender["source"]), original_lot=unit)
    # A bare URL supplies a citation. It never amounts to a download grant.
    doc["files"] = [dict(document=e["url"], role=e["label"], access="link_only",
                         downloadable=False) for e in unit["evidence"]]
    return doc


def catalogue(archive):
    """Accept the checked public Tender[] shape in its own local namespace."""
    seen, documents, states = set(), [], _states()
    for tender in rows(archive, "archive"):
        fields(tender, "id reference buyer source checked title category lots", "aliases issued")
        name = string(tender["id"], 128)
        require(name not in seen, "Duplicate catalogue tender")
        seen.add(name)
        link(string(tender["source"], 1024))
        for key in ("reference", "buyer", "title", "category"):
            string(tender[key], 2048)
        observed = instant(string(tender["checked"])).astimezone(timezone.utc)
        if "issued" in tender:
            day(tender["issued"])
        buyer = "publisher-" + digest([tender["buyer"], tender["source"]])
        lots = _list(tender, "lots", 64)
        require(lots and len(documents) + len(lots) <= 1024, "Archive lot limit")
        for unit in lots:
            documents.append(_archive_lot(tender, unit, states, buyer,
                                          stamp(observed.replace(microsecond=0))))
    require(len({doc["key"] for doc in documents}) == len(documents), "Duplicate lot")
    return documents
