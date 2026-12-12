"""Expected observations of the sample panels, independent of the resolver."""
from identity.model import encode


EXPECTED = {
    1: dict(source_field=["Work Location", 6], worksite="DB"),
    2: dict(delivery_district="GY", worksite_matches=[]),
    3: dict(clause="1", road=["worksite", "Benipur Road"]),
    4: dict(office=["buyer_office", "DL"], worksite_matches=[]),
    5: dict(venue="meeting_venue", functions=[["meeting", "PAT"]], worksite_matches=[]),
    6: dict(submission=["submission", "MOT"], worksite_matches=[]),
    7: dict(building=["Darbhanga House", "NEW", "DL"], precision="building"),
    8: dict(station=[["01", "railway_context_required", None], ["02", "verified", "PAT"]],
            matched_lots=["02"]),
    9: dict(airport=["Darbhanga Airport", "DAR", "BR"], issuing_city="KOL", matched_lots=["01"]),
    10: dict(notice_fields=["worksites", "worksites"],
             precision=[["district", "PT", None], ["city", "PT", "PAT"]]),
    11: dict(ward=["AN4", "AN"], precision="ward"),
    12: dict(block_matches=["01"], districts=["GY", None], decisions=["verified", "context_conflict"]),
    13: dict(native="दरभंगा", label="Darbhanga", alias="alias"),
    14: dict(spelling="City Darbahnga, District Darbhanga", label="Darbhanga", alias="alias", district="DB"),
    15: dict(lgd=["0091007", "2026-03-01", "2026-06-30", True], district="GY"),
    16: dict(issue_boundary=["2026-04-01", "DB", "2026-04-30"]),
    17: dict(state_field="worksites", precision="state", geography=["BR", None, None], point=False),
    18: dict(corridors=1, endpoints=[["Meadow", "GY"], ["Hill", "DB"]], matched_lots=["01"]),
    19: dict(deliveries=[["delivery", "BR"], ["delivery", "WB"]], matched_lots=["01", "01"]),
    20: dict(scope_field="worksites", geography=["BR", None, None], precision="state", point=False),
    21: dict(support=["nit_clause", "title"], confidence=["direct", "inferred"], matches=["MOT"]),
    22: dict(contact="contact_address", functions=[["contact", "PAT"]], worksite_matches=[]),
    23: dict(selected=[["delivery", "PAT"]], roles=["worksite", "delivery", "submission"]),
    24: dict(disputed=["DB", "GY"], decisions=["conflict", "conflict"], worksite_matches=[]),
    25: dict(bihar_matches=[], worksite="NEW", state="DL"),
    26: dict(measured=20, correct=18, precision=0.9, adjudications=20, misses=["19", "20"]),
}


def facts(n, report):
    rows = report["assertions"]
    first = rows[0]
    place = first.get("place") or {}
    evidence = first.get("evidence") or {}
    matches = [next(r for r in rows if r["id"] == ref) for ref in report["matches"]]
    matched = [r["lot"] for r in matches]
    functions = [[r.get("role"), (r.get("place") or {}).get("city")] for r in rows]

    if n == 1:
        return dict(source_field=[evidence.get("label"), evidence.get("cell", {}).get("row")],
                    worksite=place["key"] if first.get("role") == "worksite" else None)
    if n == 2:
        return dict(delivery_district=place.get("district") if first.get("role") == "delivery" else None,
                    worksite_matches=matched)
    if n == 3:
        return dict(clause=evidence.get("clause"), road=[first["role"], place["feature"]["label"]])
    if n == 4:
        return dict(office=[first["role"], place.get("state_code")], worksite_matches=matched)
    if n in (5, 22):
        return {"venue" if n == 5 else "contact": evidence.get("label"),
                "functions": functions, "worksite_matches": matched}
    if n == 6:
        return dict(submission=[first["role"], place.get("city")], worksite_matches=matched)
    if n in (7, 9):
        location = [place["feature"]["label"], place.get("city"), place["state_code"]]
        if n == 7:
            return dict(building=location, precision=place["precision"])
        return dict(airport=location, issuing_city=rows[1]["place"]["city"], matched_lots=matched)
    if n == 8:
        return dict(station=[[r["lot"], r["status"], (r["place"] or {}).get("city")] for r in rows],
                    matched_lots=matched)
    if n == 10:
        return dict(notice_fields=[r.get("evidence", {}).get("field") for r in rows],
                    precision=[[r["place"][k] for k in ("precision", "district", "city")] for r in rows])
    if n == 11:
        return dict(ward=[place.get("key"), place.get("city")], precision=place["precision"])
    if n == 12:
        return dict(block_matches=matched, districts=[(r["place"] or {}).get("district") for r in rows],
                    decisions=[r["status"] for r in rows])
    if n == 13:
        return dict(native=first["raw"], label=place["label"], alias=place["matched_by"])
    if n == 14:
        return dict(spelling=first.get("observed"), label=place["label"], alias=place["matched_by"],
                    district=place["district"])
    if n == 15:
        return dict(lgd=[place.get("lgd", {}).get(k) for k in ("code", "start", "end", "approved")],
                    district=place["district"])
    if n == 16:
        return dict(issue_boundary=[first["issued_on"], place.get("district"), place["end"]])
    if n in (17, 20):
        return {"state_field" if n == 17 else "scope_field": evidence.get("field"),
                "precision": place["precision"], "geography": [place[k] for k in ("state_code", "district", "city")],
                "point": any(k in place for k in ("lat", "lon", "latitude", "longitude", "coordinates"))}
    if n == 18:
        return dict(corridors=sum(r["place"]["precision"] == "corridor" for r in rows),
                    endpoints=[[r["place"]["feature"]["label"], r["place"]["district"]]
                               for r in place["endpoints"]], matched_lots=matched)
    if n == 19:
        return dict(deliveries=[[r["role"], (r["place"] or {}).get("state_code")] for r in rows],
                    matched_lots=matched)
    if n == 21:
        return dict(support=[r.get("evidence", {}).get("label", r.get("evidence", {}).get("field"))
                             for r in rows], confidence=[r["confidence"] for r in rows],
                    matches=[r["place"]["city"] for r in matches])
    if n == 23:
        return dict(selected=[[r["role"], r["place"]["city"]] for r in matches],
                    roles=[r["role"] for r in rows])
    if n == 24:
        return dict(disputed=[r["place"]["district"] for r in rows],
                    decisions=[r["status"] for r in rows], worksite_matches=matched)
    if n == 25:
        return dict(bihar_matches=matched, worksite=place["city"], state=place["state_code"])
    if n == 26:
        audit = report["audit"]
        return dict(measured=audit["measured"], correct=audit["correct"], precision=audit["precision"],
                    adjudications=len(audit["sample"]), misses=[r["lot"] for r in audit["sample"] if not r["correct"]])
    raise ValueError("Unknown example")


def verify(n, report):
    actual = facts(n, report)
    for name, expected in EXPECTED[n].items():
        if encode(actual[name]) != encode(expected):
            raise AssertionError("Mismatch in " + name)
    rows = report["assertions"]
    if n in (1, 3, 7, 10, 11, 13, 14, 15, 16, 17, 20, 26):
        if not rows or report["matches"] != [r["id"] for r in rows]:
            raise AssertionError("Missing verified worksite")
    if len({r["id"] for r in rows}) != len(rows):
        raise AssertionError("Repeated observation")
    for row in rows:
        source = row["evidence"]
        if "event" in source:
            if row["lot"] not in report["evidence"][source["event"]]["targets"] or not source["citation"]:
                raise AssertionError("Unbound lot evidence")
        elif source["sha256"] != report["details"][row["lot"]]["source"]["sha256"]:
            raise AssertionError("Unbound detail evidence")
        if row["id"] in report["matches"] and (
            row["status"] != "verified" or row["role"] != report["query"]["role"]
            or not row["active"] or row["confidence"] != "direct"
        ):
            raise AssertionError("Unsupported match")
