"""Classify dated place claims, retain ambiguity and measure only supplied positives."""
from collections import defaultdict
from itertools import combinations

from gazetteer import apply_reference_release
from gazetteer.release import PARENTS
from geo.directory import LAST_DAY, fingerprint, normalized
from identity.model import key
from lots.model import bounded, code, plain
from policy.model import fields, require

from .source import freeze, read

SITE = ("worksite", "delivery")
ROLES = (*SITE, "issuer", "meeting", "submission", "contact", "payment_office")
INDIRECT = ("title", "work_guess")


def _request(row, text, place):
    """Read a whole name. A named feature supplies its jurisdiction via the lot reader."""
    params = dict(date=row["issued_on"], evidence=row["evidence"]["event"])
    if place and place["feature"]:
        return dict(params, raw=place["label"], kind=place["kind"], key=place["key"])
    name, comma, context = text.partition(",")
    head, _, rest = name.strip().partition(" ")
    if row["field"] in ("work_district", "delivery_states"):
        params["kind"] = "district" if row["field"] == "work_district" else "state"
    elif rest and head.casefold() in PARENTS:
        params["kind"] = head.casefold()
        name = rest
    params["raw"] = plain(name.strip(), 512)
    if comma:
        prefix, _, district = context.strip().partition(" ")
        if prefix.lower() == "district" and district:
            params["district"] = district.strip()
        elif row["status"] == "verified" and row["context"]:
            params["parent"] = row["context"]["key"]
        else:
            return None
    return params


def _projection(row, end):
    """C039 retains both individual lookups when a parsed corridor is uncertain."""
    if end is None:
        return row
    endpoints = row["place"]["endpoints"] if row["place"] else row["candidates"]
    return endpoints[int(end == "end")]


def _expand(row):
    role = "issuer" if row["role"] == "buyer_office" else row["role"]
    reading = dict(assertion=row["id"], role=role, field=row["field"], lot=row["lot"],
                   active=row["active"], endpoint=None, verified_by_code=False, reason=None)
    if role == "eligibility":
        national = normalized(row["raw"]) == "all india"
        yield dict(reading, national=national, reason=None if national else "unknown_scope"), None
        return
    if row["field"] == "road_corridor":
        parts = row["observed"].split(" -> ")
        if len(parts) != 2 or not all(t.strip() for t in parts):
            yield dict(reading, reason="invalid_route"), None
            return
        for end, text in zip(("start", "end"), parts, strict=True):
            endpoint = _projection(row, end)
            request = _request(dict(row, context=endpoint["context"], status=endpoint["status"]),
                               text, endpoint["place"])
            yield dict(reading, endpoint=end), request
    else:
        yield reading, _request(row, row["observed"], row["place"])


def _review_status(item, row):
    result = item.get("lookup")
    if not result:
        return item["reason"] or ("unsupported_context" if item["role"] != "eligibility" else None)
    if item["endpoint"] and row["status"] not in ("verified", "uncertain_route"):
        return row["status"]
    source = _projection(row, item["endpoint"])
    if source["status"] == "context_conflict":
        return "parent_contradiction"
    if result["status"] != "resolved":
        return result["status"]
    if row["field"] in INDIRECT:
        return "name_only"
    if row["status"] == "supplemental":
        if result["precision"] == "block" and "district" not in result["assertion"]:
            return "district_required"
        if result["precision"] == "ward":
            return "local_body_required"
        return None
    # An explicit rural level outside the directory projection is checked by
    # the full dated register. Missing district context still blocks a block.
    if source["status"] == "unmapped" and result["assertion"].get("kind") in (
            "village", "subdivision", "subdistrict", "block"):
        context = source["context"]
        if context and context["kind"] == "district" and context["key"] != result["district"]:
            return "parent_contradiction"
        return None
    if source["status"] != "verified":
        return source["status"]
    if source["place"]["key"] != result["key"]:
        return "different_jurisdiction"
    return None


def _check_support(dossier, group, support, lot):
    direct = [i for i in group if i["field"] not in INDIRECT]
    reason = None
    if len(direct) != 1:
        reason = "unbound_support"
    else:
        reading = direct[0]
        area = reading.get("lookup", {}).get("key")
        if "work_key" in support:
            if support["work_key"]["raw"] == area:
                reading["verified_by_code"] = True
            else:
                reason = "code_contradiction"
        if "work_pin" in support:
            links = support["work_pin"]["links"]
            if len(links) != 1 or not links[0]["verified"]:
                reason = "uncertain_pin"
            elif links[0]["target"] != area:
                reason = "pin_contradiction"
    if reason:
        dossier["warnings"].append(dict(lot=lot, code=reason))
        for item in group:
            item["reason"] = item["reason"] or reason


def _consistent(left, right):
    a = left["lookup"]["candidates"][0]
    b = right["lookup"]["candidates"][0]
    return (a["key"] == b["key"] or a["key"] in {r["key"] for r in b["ancestors"]}
            or b["key"] in {r["key"] for r in a["ancestors"]})


def _reconcile(group, rows):
    """Parallel explicit sites are intentional. Other sources must agree."""
    for a, b in combinations(group, 2):
        ra, rb = rows[a["assertion"]], rows[b["assertion"]]
        if a["assertion"] == b["assertion"]:
            continue
        if ra["evidence"]["field"] == rb["evidence"]["field"] == "worksites":
            continue
        if ra["field"] == rb["field"] == "delivery_states":
            continue
        indirect = a["field"] in INDIRECT or b["field"] in INDIRECT
        if all(i.get("lookup", {}).get("key") for i in (a, b)):
            if not _consistent(a, b):
                for i in (a, b):
                    if i["reason"] in (None, "name_only"):
                        i["reason"] = "conflicting_hints"
        elif not indirect:
            for i in (a, b):
                i["reason"] = i["reason"] or "uncertain_site"
    # A single unresolved parallel clause keeps the whole claim under review.
    disputed = any(i["reason"] and i["field"] not in INDIRECT for i in group)
    fields_seen = set()
    for item in group:
        if item["field"] not in INDIRECT:
            evidence = rows[item["assertion"]]["evidence"]
            fields_seen.add(evidence.get("label", evidence["field"]))
    if disputed and len(fields_seen) > 1:
        for i in group:
            i["reason"] = i["reason"] or "uncertain_site"

    # A lot has at most one road_corridor field. Recheck it as a pair *after*
    # considering all parallel hints so no independently valid half can leak.
    ends = [i for i in group if i["endpoint"]]
    if ends:
        start, end = ends
        row = rows[start["assertion"]]
        if (start["reason"] or end["reason"] or
                (row["status"] == "uncertain_route" and start["lookup"]["key"] == end["lookup"]["key"])):
            start["reason"] = end["reason"] = "uncertain_route"


def _assign(dossier, readings):
    rows = {row["id"]: row for row in dossier["assertions"]}
    groups = defaultdict(list)
    for item in readings:
        row = rows[item["assertion"]]
        item["reason"] = _review_status(item, row)
        groups[item["lot"], item["role"]].append(item)
    review = []
    for lot, support in dossier["support"].items():
        group = groups[lot, "worksite"]
        _check_support(dossier, group, support, lot)
        if not group:
            review.extend(dict(lot=lot, role="support", assertion=row["id"], endpoint=None,
                               reason="unbound_support") for row in support.values() if row["active"])
    for group in groups.values():
        if group and group[0]["role"] in SITE:
            _reconcile(group, rows)
    locations, eligibility = {}, []
    for i in readings:
        row = rows[i["assertion"]]
        if not i["active"]:
            i["reason"] = "withdrawn"
        if i["reason"]:
            i["confidence"] = "low"
            if i["active"]:
                review.append({field: i[field] for field in
                               ("lot", "role", "assertion", "endpoint", "reason")})
            continue
        i["confidence"] = "exact_code" if i["verified_by_code"] else "direct"
        if i["role"] == "eligibility":
            eligibility.append(dict(lot=i["lot"], scope="national", country="India",
                                    assertion=i["assertion"]))
            continue
        result = i["lookup"]
        candidate, = result["candidates"]
        feature = (_projection(row, i["endpoint"])["place"] or {}).get("feature")
        ident = key("location", row["lot_id"], i["role"], result["key"], i["endpoint"], feature)
        if ident not in locations:
            locations[ident] = dict(id=ident, lot=i["lot"], lot_id=row["lot_id"], role=i["role"],
                                    key=result["key"], name=candidate["name"], state=result["state"],
                                    district=result["district"], city=result["city"], feature=feature,
                                    precision=result["precision"], endpoint=i["endpoint"],
                                    ancestors=[p["key"] for p in candidate["ancestors"]],
                                    confidence=i["confidence"], assertions=[])
        locations[ident]["assertions"].append(i["assertion"])
    dossier.update(readings=readings, locations=list(locations.values()), review=review,
                   eligibility=eligibility)


def _matches(locations, query):
    matches = []
    for place in locations:
        if place["role"] not in (SITE if query["role"] == "site" else [query["role"]]):
            continue
        if query.get("lot", place["lot"]) != place["lot"]:
            continue
        if query["place"] in [place["key"], *place["ancestors"]]:
            matches.append(place)
    return dict(query=query, locations=[m["id"] for m in matches],
                lots=list(dict.fromkeys(m["lot"] for m in matches)))


def _audit(locations, truth):
    areas = defaultdict(list)
    for case in truth:
        hits = _matches(locations, dict(role="site", lot=case["lot"], place=case["district"]))
        areas[case["district"]].append(dict(case, found=bool(hits["lots"]), matches=hits["locations"]))

    def score(rows):
        found = sum(item["found"] for item in rows)
        return dict(found=found, total=len(rows), recall=found / len(rows) if rows else None)

    return dict(scope="supplied_lot_district_pairs", **score([x for xs in areas.values() for x in xs]),
                districts=[dict(district=k, **score(v), sample=v) for k, v in areas.items()])


def assign_locations(tender_evidence):
    """Resolve one local invitation. Geography never authorizes publication or access."""
    panel = freeze(tender_evidence)
    dossier, directory = read(panel)
    lots = {lot["id"]: lot for lot in dossier["lots"]}
    requests, readings = [], []
    for row in dossier["assertions"]:
        for reading, request in _expand(row):
            if request is not None:
                reading["index"] = len(requests)
                requests.append(dict(request, id=f"claim-{len(requests)}"))
            readings.append(reading)
    truth = bounded(panel.get("truth", []), "truth", 64)
    pairs = set()
    for case in truth:
        fields(case, "lot district citation")
        lot, district = lots.get(code(case["lot"])), plain(case["district"], 128)
        plain(case["citation"])
        pair = (case["lot"], district)
        require(lot and lot["status"] == "active" and pair not in pairs, "Invalid truth sample")
        pairs.add(pair)
        issued = lot["history"][0]["issued_on"]
        ref = next((r for r in directory if r["key"] == district and r["kind"] == "district"
                    and r["start"] <= issued <= (r["end"] or LAST_DAY)), None)
        require(ref, "Missing dated truth district")
        requests.append(dict(id=f"truth-{len(pairs)}", evidence=ref["evidence"], date=issued,
                             kind="district", raw=ref["name"], key=district))
    results = apply_reference_release(dict(panel["atlas"], queries=requests))["results"]
    require(all(q["status"] == "resolved" for q in results if q["id"].startswith("truth-")),
            "Unverified truth district")
    for reading in readings:
        if "index" in reading:
            reading["lookup"] = results[reading.pop("index")]
    _assign(dossier, readings)
    queries = bounded(panel.get("queries", []), "queries", 64)
    valid = {r["key"] for r in directory}
    for q in queries:
        fields(q, "role place", "lot")
        require(q["role"] in (*ROLES, "site") and plain(q["place"], 128) in valid
                and ("lot" not in q or code(q["lot"]) in lots), "Invalid location filter")
    return dict(**dossier, evidence_sha256=fingerprint(panel),
                results=[_matches(dossier["locations"], q) for q in queries],
                audit=_audit(dossier["locations"], truth), fetch_allowed=False,
                download_allowed=False, publication_allowed=False, alerts_sent=False)
