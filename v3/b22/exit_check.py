"""B22 exit (offline): local government footprint of four UTs, national offices in the same cities kept apart,
two similar titles from different issuers, and the rollback that quarantines uncertain locations."""
from v3.b22 import delhi
from v3.b22.common import Rejected, fold, government

LOCAL_LEVELS = {"ut", "local", "council"}


def exit_check(parts, registry, areas, cities, authorities, ledger):
    """B22-exit Footprints from verified issuer identity only; uncertain locations and unknown issuers are quarantined."""
    footprint = {a: set() for a in areas}
    national = {a: set() for a in areas}
    other = {a: set() for a in areas}
    seen, q_issuers, q_locations = set(), [], []
    for n in sorted(parts["sample"], key=lambda n: n["id"]):
        try:
            g = government(registry, n["office"])
        except Rejected:
            q_issuers.append(n["id"])
            continue
        if n["location"]["basis"] != "site-schedule":
            q_locations.append(n["id"])
        seen.add(n["office"])
        root = registry[g["government"]]
        city_area = next((a for a, cs in cities.items() if n["city"] in cs), None)
        if root["level"] in LOCAL_LEVELS and root["area"] in areas:
            footprint[root["area"]].add(g["buyer"])
        elif root["level"] == "national" and city_area:
            national[city_area].add(n["office"])
        elif city_area:
            other[city_area].add(g["government"])
    gaps = {a: sorted(o for o in parts["register"][a] if o not in seen) for a in sorted(areas)}
    titles = delhi.authority_records(parts["titles"], authorities)
    same_title = len({fold(t["title"]) for t in parts["titles"]}) == 1
    national_ids = {o for v in national.values() for o in v}
    checks = {
        "four_ut_footprints": all(footprint[a] for a in areas),
        "national_offices_separate": all(national[a] for a in areas)
        and not any(government(registry, b)["level"] == "national" for v in footprint.values() for b in v)
        and not national_ids & {b for v in footprint.values() for b in v},
        "similar_titles_distinct": same_title and len(titles["authorities"]) == len(parts["titles"]),
        "issuers_verified": not q_issuers,
        "locations_certain": not q_locations,
    }
    result = {
        "checks": checks, "offline_pass": all(checks.values()),
        "footprint": {a: sorted(footprint[a]) for a in sorted(areas)},
        "national_same_city": {a: sorted(national[a]) for a in sorted(areas)},
        "other_governments_in_city": {a: sorted(other[a]) for a in sorted(areas)},
        "gap_log": gaps, "titles": titles["records"],
        "quarantine": {"issuers": q_issuers, "locations": q_locations},
    }
    return result, ledger.put("b22-exit", result)
