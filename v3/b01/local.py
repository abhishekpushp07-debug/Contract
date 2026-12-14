"""B01 group 2 controls: jurisdiction codes, dated LGD names, enterprise rosters, local register and reorganisations."""
from v3.b01.common import Rejected, digest, norm, within

EXPECTED_TYPES = {"State": 28, "UT": 8}


# B01.06 -----------------------------------------------------------------------------------------------
def load_jurisdictions(edition):
    """B01.06 Text codes from one edition must reconcile to 28 states and eight UTs with no duplicate code."""
    rows = edition["rows"]
    reasons = []
    if any(r.get("edition") != edition["edition"] for r in rows):
        reasons.append("mixed-edition")
    if any(not isinstance(r["code"], str) or len(r["code"]) != 2 or not r["code"].isdigit() for r in rows):
        reasons.append("code-not-text")
    codes = [str(r["code"]) for r in rows]
    duplicates = sorted({c for c in codes if codes.count(c) > 1})
    if duplicates:
        reasons.append("duplicate-code")
    counts = {t: sum(r["type"] == t for r in rows) for t in EXPECTED_TYPES}
    distinct = {t: len({str(r["code"]) for r in rows if r["type"] == t}) for t in EXPECTED_TYPES}
    if counts != EXPECTED_TYPES or distinct != EXPECTED_TYPES or len(rows) != sum(EXPECTED_TYPES.values()):
        reasons.append("type-count")
    if reasons:
        raise Rejected(reasons[0], reasons=reasons, counts=counts, duplicates=duplicates, rows=len(rows))
    codes_by_type = {t: sorted(r["code"] for r in rows if r["type"] == t) for t in EXPECTED_TYPES}
    return {"edition": edition["edition"], "counts": counts, "codes": codes_by_type, "digest": digest(rows)}


# B01.07 -----------------------------------------------------------------------------------------------
def freeze_lgd(snapshot, changes):
    """B01.07 Close superseded local names on the dated change record; entities stay keyed by LGD code."""
    history = {}
    for row in snapshot["rows"]:
        if row["code"] in history:
            raise Rejected("duplicate-code", code=row["code"])
        history[row["code"]] = {"code": row["code"], "level": row["level"], "start": row["start"],
                                "closed_on": row.get("closed_on"),
                                "names": [{"name": row["name"], "from": row["start"], "to": None, "record": "snapshot"}]}
    for change in sorted(changes, key=lambda c: (c["effective"], c["code"])):
        entity = history.get(change["code"])
        if entity is None:
            raise Rejected("unknown-code", code=change["code"])
        current = entity["names"][-1]
        if norm(current["name"]) != norm(change["old"]) or change["effective"] <= current["from"]:
            raise Rejected("change-mismatch", code=change["code"], record=change["record"])
        current["to"] = change["effective"]
        entity["names"].append({"name": change["new"], "from": change["effective"], "to": None,
                                "record": change["record"]})
    return {"as_of": snapshot["as_of"], "entities": history, "digest": digest(history)}


def resolve_local(frozen, name, day):
    key = norm(name)
    current = sorted(c for c, e in frozen["entities"].items()
                     if any(norm(n["name"]) == key and within(day, n["from"], n["to"]) for n in e["names"]))
    if current:
        return {"codes": current, "status": "name-at-date"}
    retired = sorted(c for c, e in frozen["entities"].items()
                     if any(norm(n["name"]) == key and n["to"] and n["to"] <= day for n in e["names"]))
    return {"codes": retired, "status": "retired-name" if retired else "unknown"}


def active_count(frozen, day):
    return sum(1 for e in frozen["entities"].values() if within(day, e["start"], e["closed_on"]))


# B01.10 (used by B01.08 for utility restructuring) ----------------------------------------------------
def reorganise(bodies, edges):
    """B01.10 Split and merger orders become dated predecessor-successor edges, one start date per successor."""
    index = {b["body_id"]: dict(b) for b in bodies}
    for edge in edges:
        for key in ("predecessor", "successor"):
            if edge[key] not in index:
                raise Rejected("unknown-body", body_id=edge[key])
        successor = index[edge["successor"]]
        if successor.get("start") != edge["effective"]:
            raise Rejected("successor-start-mismatch", body_id=edge["successor"])
    seen = {}
    for edge in edges:
        seen.setdefault(edge["successor"], set()).add(edge["effective"])
    if any(len(v) != 1 for v in seen.values()):
        raise Rejected("successor-has-two-starts")
    return {"bodies": index, "edges": sorted(edges, key=lambda e: (e["effective"], e["successor"]))}


def holder_on(org, scope, day):
    """B01.10 Which body holds a territorial scope on a day; a gap between predecessor end and successor start stays open."""
    hits = sorted(b["body_id"] for b in org["bodies"].values()
                  if scope in b["scopes"] and within(day, b["start"], b.get("end")))
    if len(hits) == 1:
        return {"body_id": hits[0], "status": "active"}
    return {"body_id": None, "status": "unassigned-interval" if not hits else "overlap", "candidates": hits}


def notice_owners(notices):
    """B01.10 Notice owners are preserved as issued; reorganisation never re-attributes history."""
    owners = {}
    for notice in notices:
        owners.setdefault(notice["owner"], []).append(notice["notice_id"])
    return {k: sorted(v) for k, v in sorted(owners.items())}


# B01.08 -----------------------------------------------------------------------------------------------
def union_rosters(rosters, exclusions):
    """B01.08 Union department, board and enterprise rosters by verified entity ID; keep origins and two-way gaps."""
    entities, unverified, excluded = {}, [], []
    for roster in rosters:
        for row in roster["rows"]:
            if not row.get("entity_id") or not row.get("verified"):
                unverified.append({"roster": roster["roster"], "name": row["name"]})
                continue
            if row.get("district") in exclusions:
                excluded.append({"entity_id": row["entity_id"], "roster": roster["roster"],
                                 "reason": "original-comparison-exclusion", "district": row["district"]})
                continue
            entity = entities.setdefault(row["entity_id"], {"entity_id": row["entity_id"], "kind": row["kind"],
                                                            "names": [], "acronyms": [], "origins": []})
            if row["kind"] != entity["kind"]:
                raise Rejected("kind-conflict", entity_id=row["entity_id"])
            for field, value in (("names", row["name"]), ("acronyms", row.get("acronym")),
                                 ("origins", roster["roster"])):
                if value and value not in entity[field]:
                    entity[field].append(value)
    gaps = []
    for eid, entity in sorted(entities.items()):
        if entity["kind"] in ("corporation", "board"):
            if "enterprises" in entity["origins"] and "departments" not in entity["origins"]:
                gaps.append({"entity_id": eid, "gap": "missing-from-departments"})
            if "departments" in entity["origins"] and "enterprises" not in entity["origins"]:
                gaps.append({"entity_id": eid, "gap": "missing-from-enterprises"})
    acronym_clashes = {}
    for eid, entity in entities.items():
        for acr in entity["acronyms"]:
            acronym_clashes.setdefault(norm(acr), []).append(eid)
    return {"entities": entities, "gaps": gaps, "unverified": unverified,
            "excluded": sorted(excluded, key=lambda e: (e["entity_id"], e["roster"])),
            "acronym_clashes": {k: sorted(v) for k, v in sorted(acronym_clashes.items()) if len(v) > 1}}


# B01.09 -----------------------------------------------------------------------------------------------
def local_register(lgd_rows, links, routes):
    """B01.09 Left-join every LGD local body to buyer IDs; a parent publication route never counts as a match."""
    linked = {}
    for link in links:
        linked.setdefault(link["lgd_code"], set()).add(link["buyer_id"])
    publishers = {}
    for route in routes:  # separate relation: who publishes for whom
        publishers.setdefault(route["for_code"], set()).add(route["publisher_code"])
    register = {}
    for row in lgd_rows:
        ids = sorted(linked.get(row["code"], ()))
        register[row["code"]] = {"code": row["code"], "level": row["level"], "parent": row.get("parent"),
                                 "buyer_ids": ids, "status": "matched" if len(ids) == 1 else
                                 ("ambiguous" if ids else "unmatched"),
                                 "published_via": sorted(publishers.get(row["code"], ()))}
    by_level = {}
    for row in register.values():
        by_level.setdefault(row["level"], {"matched": 0, "unmatched": 0, "ambiguous": 0})[row["status"]] += 1
    return {"register": register, "size": len(register), "by_level": dict(sorted(by_level.items()))}


# B01-2 ------------------------------------------------------------------------------------------------
def local_evidence(register, state_portal_codes, local_checks):
    """B01-2 A state portal listing is not local evidence; each local body needs its own check or stays open."""
    report = {}
    for code, row in sorted(register["register"].items()):
        if row["level"] == "state":
            continue
        report[code] = {"on_state_portal": code in state_portal_codes,
                        "local_evidence": local_checks.get(code),
                        "status": "evidenced" if local_checks.get(code) else "open"}
    return {"bodies": report, "open": sorted(c for c, r in report.items() if r["status"] == "open"),
            "state_portal_only": sorted(c for c, r in report.items()
                                        if r["on_state_portal"] and r["status"] == "open")}
