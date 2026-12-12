"""Interpret cited, current location fields without guessing from unrelated addresses."""
from collections import defaultdict
from itertools import combinations
import json
import re

import detail
import lots
from identity.model import MAX_INPUT, encode, key
from lots.model import bounded, code, plain
from policy.model import fields, require
from rights.schema import canonical_origin
from .locations import Gazetteer

# Only these reviewed field semantics support location claims.
ROLES = {
    "work_location": "worksite", "work_district": "worksite", "nit_clause": "worksite",
    "railway_station_code": "worksite", "station_code": "worksite",
    "road_corridor": "worksite", "title": "worksite",
    "consignee_address": "delivery", "delivery_states": "delivery",
    "buyer_office": "buyer_office", "meeting_venue": "meeting",
    "submission_address": "submission", "contact_address": "contact",
}
_DETAIL = {"work_location": "work_location", "issuer_address": "buyer_office"}
_LABELS = {
    "consignee address": "consignee_address", "delivery address": "consignee_address",
    "head office": "buyer_office", "buyer office": "buyer_office",
    "pre-bid venue": "meeting_venue", "meeting venue": "meeting_venue",
    "submission address": "submission_address", "contact address": "contact_address",
    "work district": "work_district", "railway station code": "railway_station_code",
    "station code": "station_code",
}


def _details(panel, tree):
    """A detail value must identify the invitation and one exact lot itself."""
    found = {}
    parent = tree["parent"]
    portal = [f["raw"] for f in panel["invitation"]["delivery"]["observation"]["fields"]
              if f["name"] == "portal_id"]
    for capture in bounded(panel.get("details", []), "details", 16):
        fields(capture, "identity request capture", "budget_ms max_bytes")
        page = detail.inspect(capture)
        source, facts = page["source"], page["fields"]
        require(page["status"] == "parsed"
                and all(source[k] == parent["profile"][k] for k in
                        ("source_key", "tenant", "buyer", "selector", "source_id"))
                and canonical_origin(source["url"]) == canonical_origin(parent["profile"]["url"]),
                "Different or unreadable detail source")
        require(portal == [facts["official_id"]["raw"]]
                and facts.get("reference", {}).get("raw") == parent["scope"]["reference"],
                "Unbound detail identifier")
        labels = [entry for entry in page["unmapped"] if entry["label"].strip().casefold() == "lot"]
        require(len(labels) == 1, "Need one exact detail lot")
        local = code(labels[0]["raw"])
        lot = next((r for r in tree["lots"] if r["id"] == local), None)
        date = facts.get("issue_date", {}).get("time", {}).get("date")
        require(lot and local not in found and date == lot["history"][0]["issued_on"],
                "Unknown, repeated or misdated detail lot")
        found[local] = page
    return found


def _claims(lot, page, warnings):
    # A revision may change just one field. A later deadline, for example, is
    # not a new location citation.
    origins = {field: change for change in lot["history"] for field in change["after"]}

    def evidence(field, **extra):
        row = origins[field]
        return dict(event=row["event"], revision_id=row["revision_id"],
                    citation=row["citation"], field=field, issued_on=row["issued_on"], **extra)

    sites = lot["worksites"] or []
    for number, raw in enumerate(sites, start=1):
        yield "work_location", raw, evidence("worksites", position=number, count=len(sites))
    for name, raw in (lot["extra"] or {}).items():
        if name not in ROLES or name == "title":
            warnings.append(dict(code="unmapped_label", lot=lot["id"], label=name,
                                 raw=raw, evidence=evidence("extra")))
            continue
        yield name, raw, evidence("extra", label=name)
    if lot["title"] and re.search(r"\s+at\s+", lot["title"], re.I):
        yield "title", lot["title"], evidence("title")
    if page:
        def cell(item, field):
            return dict(item["evidence"], field=field, label=item["label"],
                        issued_on=lot["history"][0]["issued_on"])

        for name, item in page["fields"].items():
            if name in _DETAIL:
                yield _DETAIL[name], item["raw"], cell(item, name)
        for item in page["unmapped"]:
            label = " ".join(item["label"].casefold().split())
            if label in _LABELS:
                yield _LABELS[label], item["raw"], cell(item, "unmapped")


def _read(gazetteer, name, raw, date, evidence):
    """Return one or more readings of a single source field."""
    kind = None
    if name == "nit_clause":
        clause = re.fullmatch(r"Clause ([0-9]+(?:\.[0-9]+)*): Worksite: (.+)", raw)
        require(clause, "Unreadable location clause")
        evidence["clause"] = clause[1]
        raw = clause[2]
    elif name == "title":
        raw = re.split(r"\s+at\s+", raw, flags=re.I)[-1]
    elif name == "station_code":
        # A verified station dictionary is not evidence that this notice refers
        # to railways. An unqualified code cannot select any system.
        return [(raw, dict(status="railway_context_required", place=None, context=None, candidates=[]))]
    elif name == "railway_station_code":
        kind = "station"
    elif name == "work_district":
        kind = "district"
    elif name == "road_corridor":
        return [(raw, gazetteer.corridor(raw, date))]
    elif name == "delivery_states":
        states = raw.split(";")
        require(1 <= len(states) <= 36 and all(s.strip() for s in states), "Invalid state list")
        return [(s.strip(), gazetteer.locate(s.strip(), date, kind="state")) for s in states]
    return [(raw, gazetteer.locate(raw, date, kind=kind))]


def _covers(place, target):
    if place["precision"] == "corridor":
        return any(_covers(end["place"], target) for end in place["endpoints"])
    return place["key"] == target or target in place["ancestors"]


def _compatible(left, right):
    if "corridor" in (left["precision"], right["precision"]):
        return left == right
    if left["feature"] and right["feature"] and left["feature"] != right["feature"]:
        return False
    return _covers(left, right["key"]) or _covers(right, left["key"])


def _review(rows, warnings):
    """Compare direct evidence only within the same lot and function."""
    groups = defaultdict(list)
    for row in rows:
        if row["confidence"] == "direct":
            groups[row["lot"], row["role"]].append(row)
    for group in groups.values():
        # A list asserts multiple locations, not competing descriptions of
        # one site. A parallel source must be aligned upstream before use.
        listed = [r for r in group
                  if r["field"] == "delivery_states" or r["evidence"].get("count", 1) > 1]
        if len(listed) == len(group):
            continue
        if listed:
            reason = "unaligned_sites"
        elif any(r["status"] != "verified" for r in group):
            reason = "uncertain_site"
        elif any(not _compatible(a["place"], b["place"]) for a, b in combinations(group, 2)):
            reason = "conflict"
        else:
            continue
        for row in group:
            if row["status"] == "verified":
                row["status"] = reason
    for row in rows:
        if row["status"] != "verified":
            warnings.append(dict(code=row["status"], lot=row["lot"], assertion=row["id"]))
        elif row["place"].get("lgd_review"):
            warnings.append(dict(code="lgd_review", lot=row["lot"], assertion=row["id"]))


def _audit(rows, sample, gazetteer):
    """One distinct adjudicated worksite city per sampled lot, independent of filters."""
    results = []
    seen = set()
    for item in bounded(sample, "adjudications"):
        fields(item, "lot city citation")
        local = code(item["lot"])
        plain(item["citation"])
        claims = [r for r in rows if r["lot"] == local and r["role"] == "worksite"
                  and r["status"] == "verified" and r["active"] and r["place"].get("city")]
        cities = {r["place"]["city"] for r in claims}
        require(local not in seen and len(cities) == 1, "Need one adjudicated city per distinct lot")
        seen.add(local)
        truth = gazetteer.by_key(plain(item["city"], 128), claims[0]["issued_on"])
        require(truth and truth["kind"] == "city" and truth["chain_verified"], "Invalid city adjudication")
        city, = cities
        predicted = gazetteer.by_key(city, claims[0]["issued_on"])
        require(predicted and predicted["kind"] == "city", "Prediction is not a city")
        results.append(dict(item, predicted=city, correct=city == item["city"],
                            assertions=[r["id"] for r in claims]))
    correct = sum(r["correct"] for r in results)
    return dict(correct=correct, measured=len(results), precision=correct / len(results) if results else None,
                sample=results)


def select(report, query):
    """Filter a trusted, freshly resolved report. Returns assertion IDs only."""
    fields(query, "role", "place lot")
    require(query["role"] in ROLES.values(), "Unknown location function")
    if "lot" in query:
        known = {i for doc in report["evidence"].values() for i in doc["targets"]}
        require(code(query["lot"]) in known, "Unknown query lot")
    if "place" in query:
        plain(query["place"], 128)
    return [r["id"] for r in report["assertions"]
            if r["active"] and r["status"] == "verified" and r["confidence"] == "direct"
            and r["role"] == query["role"] and r["lot"] == query.get("lot", r["lot"])
            and ("place" not in query or _covers(r["place"], query["place"]))]


def resolve(panel):
    """Return a private decision. Only matches respond to the role and place filter."""
    fields(panel, "invitation directory", "details features lgd query adjudications")
    payload = encode(panel).encode()
    require(len(payload) <= MAX_INPUT, "Input too large")
    panel = json.loads(payload)
    fields(panel["invitation"], "delivery events")
    tree = lots.inspect(panel["invitation"])
    gazetteer = Gazetteer(panel)
    details = _details(panel, tree)
    query = panel.get("query", {"role": "worksite"})
    rows, warnings = [], []
    budget = 4 * MAX_INPUT
    for lot in tree["lots"]:
        date = lot["history"][0]["issued_on"]
        if lot["status"] != "active":
            warnings.append(dict(code="withdrawn", lot=lot["id"]))
        before = len(rows)
        for name, raw, evidence in _claims(lot, details.get(lot["id"]), warnings):
            for index, (observed, reading) in enumerate(_read(gazetteer, name, raw, date, evidence), 1):
                require(len(rows) < 512, "Too many location assertions")
                inferred = name == "title"
                if inferred:
                    reading["inference_status"] = reading["status"]
                    reading["status"] = "inferred"
                rows.append(dict(id=key("place", lot["lot_id"], evidence, raw, index),
                                 lot=lot["id"], lot_id=lot["lot_id"], active=lot["status"] == "active",
                                 issued_on=date, field=name, role=ROLES[name], raw=raw, observed=observed,
                                 confidence="inferred" if inferred else "direct", evidence=evidence, **reading))
                budget -= len(encode(rows[-1]).encode())
                require(budget >= 0, "Location assertions too large")
        if not any(r["role"] in ("worksite", "delivery") and r["confidence"] == "direct"
                   for r in rows[before:]):
            warnings.append(dict(code="no_direct_site", lot=lot["id"]))
    _review(rows, warnings)
    report = dict(scope=tree["parent"]["scope"], profile=tree["parent"]["profile"],
                  evidence=tree["evidence"], details=details, directory=gazetteer.edition,
                  assertions=rows, query=query, warnings=warnings,
                  audit=_audit(rows, panel.get("adjudications", []), gazetteer),
                  fetch_allowed=False, download_allowed=False, publication_allowed=False)
    report["matches"] = select(report, query)
    return report
