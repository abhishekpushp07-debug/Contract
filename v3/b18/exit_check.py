"""B18 exit (offline): runs the KPPP, alert, VTU and Vijayanagara parts, then counts headings, units and open
route gaps, each gap with an owner and a retest date."""
from v3.b18 import calls as C
from v3.b18 import directory as D
from v3.b18 import kppp as K
from v3.b18 import local as L
from v3.b18 import omissions as O
from v3.b18.common import after_days


def rollback(channels, today, days=14):
    """Rollback rule: disable only failed channels, keep confirmed history, and log each gap with a retest date."""
    failed = sorted(c for c, ok in channels.items() if not ok)
    return {"disabled": failed, "kept": sorted(c for c, ok in channels.items() if ok),
            "gaps": [{"channel": c, "retest": after_days(today, days)} for c in failed]}


def _kppp(p):
    search = K.verify_search(p["response"], p.get("export"))
    wins = K.reconcile_windows(p["windows"])
    audit = K.audit_links(p["links"], p["observations"], p["current_rows"])
    subs = O.submission_channels(p["notices"], p["portal_index"])
    joined = sorted(k for k, v in audit["links"].items() if v["joined_detail"])
    vtu = subs["notices"]["T-752"]
    ok = (search["state"] in ("verified-rendered", "verified-export") and not wins["excluded"] and bool(joined)
          and vtu["channel"] == "kppp-portal" and vtu["listing"] == "listed")
    return ok, {"search": search["state"], "windows": wins["combined_distinct"], "joined": joined,
                "vtu_detail": vtu["portal_detail_id"],
                "unavailable": sorted(k for k, v in audit["links"].items() if v["status"] == "unavailable")}


def _dedup(p, ledger):
    first = C.bundle_check(p["documents"], p["original"], p["ref"], ledger)
    again = C.bundle_check(p["documents"], p["original"], p["ref"], ledger)
    ok = len(first["alerts"]) == 1 and set(again["writes"]) <= {"duplicate"} and bool(first["restated"])
    return ok, {"alerts": [a["at"] for a in first["alerts"]], "restated": first["restated"],
                "replay_writes": again["writes"]}


def _college(p):
    notice = L.read_campus_notice(p["pdf"], p["listing"])
    sched = C.read_schedule(p["schedule"])
    calls = C.link_calls(p["calls"])
    rid = "VTU:%s:call-%d" % (notice["reference"], notice["call"]["ordinal"])
    ok = notice["state"] == "recovered" and rid in calls["rounds"]
    req = calls["rounds"].get(rid, {}).get("requirement")
    return ok, {"reference": notice["reference"], "call": notice["call"]["ordinal"],
                "campus": notice["campus"]["city"], "deadline": sched["deadline"], "round": rid,
                "unresolved_calls": calls["requirements"][req]["unresolved_calls"] if req else None}


def _district(p):
    check = L.vijayanagara_check(p["routes"], p["observations"], p["offices"], p["current"], p["archive"], p["as_of"])
    routes = L.check_routes(p["routes"], p["observations"], p["offices"])
    ok = check["state"] == "verified" and check["via"] == "own-board" and not check["ballari_link_named_vijayanagara"]
    return ok, {"via": check["via"], "open": check["own_board_notices"], "historical": check["historical"],
                "unverified_routes": routes["unverified"], "routes": len(routes["routes"])}


def exit_check(parts, today, ledger, owner="data-owner role"):
    """B18-exit Run each part through its own control, then reconcile heading, unit and open-route counts."""
    kppp_ok, kppp = _kppp(parts["kppp"])
    dedup_ok, dedup = _dedup(parts["dedup"], ledger)
    college_ok, college = _college(parts["college"])
    district_ok, district = _district(parts["district"])
    r = parts["roster"]
    heads = D.register_headings(r["en_html"], r["kn_html"])
    blanks = D.review_placeholders(r["en_links"] + r["kn_links"], r["candidates"], r["issuers"])
    cover = O.coverage_register(heads["headings"], r["imported"], r["en_links"], blanks["tracked"], r["evidence"], owner,
                                r["checked"])
    base = O.snapshot(r["en_links"], r["kn_links"])
    diff = O.refresh_diff(base, base, [])
    claim = O.roster_claim(cover, diff, r["resolutions"])
    gem = L.match_gem_ids(r["gem_notices"], r["gem_register"], r["suppliers"])
    results = O.classify_results(r["results"], r["control"])
    retest = after_days(today, 14)
    items = []

    def item(ident, kind, evidence):
        items.append({"id": ident, "kind": kind, "owner": owner, "retest": retest, "evidence": evidence})

    for key, row in blanks["tracked"].items():
        if row["lang"] == "en" and row["state"] != "verified-replacement":
            item("EX-BLANK-" + key.split(":", 1)[1].upper(), "blank-link", "KA01-KA02")
    for t, row in cover["rows"].items():
        if "no-child-offices" in row["gaps"]:
            item("EX-EMPTY-" + t.upper(), "empty-department", "KA01")
        for gap in row["gaps"]:
            if gap.startswith("unchecked-route:"):
                host = gap.split("//", 1)[1].split(".")[0].upper()
                item("EX-UNCHECKED-%s-%s" % (t.upper(), host), "unchecked-route", "KA01-KA02")
    for link in kppp["unavailable"]:
        item("EX-LEGACY-" + link, "unavailable-legacy-link", "KA03")
    for u in gem["unresolved"]:
        item("EX-GEM-" + u["id"].rsplit("/", 1)[1], "unresolved-gem-id", "KA06")
    for name, page in results["pages"].items():
        if page["state"] not in ("listed", "confirmed-empty"):
            item("EX-RESULT-" + name.upper(), page["state"], "KA08")
    for route in district["unverified_routes"]:
        item("EX-ROUTE-" + route.upper().replace("|", "-").replace(" ", "-"), "unverified-route", "KA07")
    unit_gaps = sorted(x["id"] for x in diff["unresolved"] if "en" in x["missing"] and x["id"] not in r["resolutions"])
    for unit in unit_gaps:
        item("EX-KN-ONLY-" + unit.split("//")[1].split(".")[0].upper(), "unresolved-kannada-name", "KA10")
    ids = [i["id"] for i in items]
    kinds = {}
    for i in items:
        kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
    expected_routes = (blanks["counts"].get("en:open-gap", 0) + len(kppp["unavailable"]) + len(gem["unresolved"])
                       + sum(1 for v in results["pages"].values() if v["state"] not in ("listed", "confirmed-empty"))
                       + len(district["unverified_routes"]) + cover["unchecked_routes"])
    route_kinds = sum(n for k, n in kinds.items() if k not in ("empty-department", "unresolved-kannada-name"))
    named = [k for k, v in base.items() if v["en"]]
    checks = {
        "direct_kppp_chain": kppp_ok,
        "repeat_event_dedup": dedup_ok,
        "college_check": college_ok,
        "district_check": district_ok,
        "unresolved_kannada_names_shown": kinds.get("unresolved-kannada-name", 0) == len(unit_gaps),
        "departments_accounted": cover["headings"] == 40 and not cover["missing_headings"]
        and all(row["owner"] and row["last_evidence"] for row in cover["rows"].values()),
        "units_accounted": len(named) + len(unit_gaps) + len(claim["resolved"]) == len(base),
        "routes_accounted": route_kinds == expected_routes and len(set(ids)) == len(ids),
    }
    channels = {"kppp-direct": kppp_ok, "alerts-dedup": dedup_ok, "college-vtu": college_ok,
                "district-vijayanagara": district_ok}
    return {"checks": checks, "offline_pass": all(checks.values()), "kppp": kppp, "dedup": dedup,
            "college": college, "district": district,
            "accounting": {"departments": cover["headings"], "units": len(base), "unit_gaps": unit_gaps,
                           "unresolved_routes": route_kinds, "exceptions": len(ids), "exception_kinds": kinds,
                           "exception_ids": ids},
            "claim": {"complete_roster": claim["complete"], "blocking": claim["blocking"]},
            "rollback": rollback(channels, today)}
