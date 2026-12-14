"""B19 exit (offline): direct chain, both training IDs, separate department, district and utility checks, transition."""
from v3.b19 import bulletins as B
from v3.b19 import departments as D
from v3.b19 import events as E
from v3.b19 import fixtures as F
from v3.b19 import instances as I
from v3.b19 import omissions as O
from v3.b19.common import digest


def run(store, kolkata_redirect=False, extra_mover=False):
    """B19-exit Assemble the chain on synthetic inputs and account for every department, delegated unit and route."""
    snap = D.import_directory(F.directory_html(), F.OBSERVED_ON, F.DIRECTORY_URL)
    report = D.compare_filter(snap, F.filter_html())
    deps = {p["id"]: p["label"] for p in snap["pairs"]}
    keys = D.department_keys(snap, report, D.map_alternate(deps, F.alternate_directory(shared_planning_link=True)))
    routes = D.route_register(deps, F.route_evidence() + D.filter_entries(report), F.REVIEWER, "2026-12-21")
    auths = D.classify_authorities(F.authorities())
    chains = I.map_chains(F.buyer_chains(), F.office_records(), {"WBSED": "AUTH-WBSEDCL"})
    offices = I.enumerate_offices(F.org_exports(), F.PRIOR_SNAPSHOTS)

    trace = I.TraceRegister(store / "traces.jsonl").record(F.KAKDWIP_PDF_URL, F.KAKDWIP_PDF, F.kakdwip_text(),
                                                           F.KAKDWIP_CHAIN, F.DESTINATION)
    tenders = E.TenderStore()
    tenders.add(F.KAKDWIP_DATES)
    change = tenders.apply(F.kakdwip_corrigendum())
    kakdwip = tenders.view(F.KAKDWIP_ID)
    training = E.common_schedule([F.training_nit(), F.TRAINING_B_NIT],
                                 [F.bulletin_listing(), F.bulletin_listing(F.TRAINING_B_ID)],
                                 [F.corrigendum(), F.corrigendum(F.TRAINING_B_ID)])

    coverage = O.coverage_audit(F.DEPARTMENTS, F.portal_buyers(), F.district_link_rows(), F.route_checks())
    districts = B.inspect_districts(F.district_links(kolkata_redirect))
    utility = B.utility_rows(F.utility_html(), F.UTILITY_FILES, F.UTILITY_URL)
    rounds = E.Rounds()
    rounds.run(F.utility_events())
    instances = I.instance_report(F.responses(), F.host_sightings(extra_mover), F.MIGRATION_NOTICES)
    exceptions = O.coverage_exceptions(F.EXCEPTION_ROUTES, F.attempts())
    refs = E.resolve_references(F.publications(), F.UTILITY_TENDERS)
    held = O.hold_missing(keys["keys"], {"filter": set(report["matched_ids"]), "routes": set(routes["rows"]),
                                         "coverage": set(coverage["rows"])})

    named = sorted({n["authority"] for n in F.MIGRATION_NOTICES})
    transition = {"named": named, "moved": [m["authority"] for m in instances["moves"]],
                  "unverified": instances["unverified_moves"]}
    other_authority = [(d["district"], d["lang"]) for d in districts["destinations"] if d["authority"] != "district"]
    kinds = {nit: sorted(f["kind"] for f in row["files"]) for nit, row in utility.items()}
    proofs = {
        "direct_chain": trace.get("trace", {}).get("tender_id") == F.KAKDWIP_ID and change["outcome"] == "applied"
        and kakdwip["original"] == {k: F.KAKDWIP_DATES[k] for k in ("submission", "technical_opening")}
        and kakdwip["current"]["submission"] == "2026-12-23T14:00",
        "training_ids_preserved": sorted(training["records"]) == sorted([F.NSTIAM_ID, F.TRAINING_B_ID])
        and all(h["corrigendum"].startswith(t) for t, r in training["records"].items() for h in r["history"]),
        "departmental_check": coverage["counts"]["departments"] == 54 and routes["accounted"],
        "district_check": districts["districts"] == 23 and not other_authority,
        "utility_check": all(k == ["cancellation", "extension", "nit"] for k in kinds.values())
        and rounds.view()["cancellations"] == {"WBSEDCL/KKD/705": "WBSEDCL/KKD/643",
                                               "WBSEDCL/KKD/706": "WBSEDCL/KKD/644"},
        "transition_scope": set(transition["moved"]) <= set(named) and not transition["unverified"],
        "every_department_key": keys["count"] == 54 and keys["distinct"] and not held["held"],
    }
    unresolved = {}

    def add(item, why):
        unresolved.setdefault(item, set()).add(why)
    for q in routes["queue"]:
        add("dept:" + q["department"], "route-%s:%s" % (q["role"], q["reason"]))
    for f in coverage["flags"]:
        add("dept:" + f["department"], "coverage:" + f["flag"])
    for r in auths["review"]:
        add(r["node"], "affiliation:" + r["reason"])
    for u in chains["unmatched"]:
        add(u["chain"], "buyer-chain:" + u["reason"])
    for route, e in exceptions.items():
        if e["state"] == "open":
            add(route, "exception:next-verification " + e["next_verification"])
    for d in districts["destinations"]:
        for flag in d["flags"]:
            add("district:%s/%s" % (d["district"], d["lang"]), flag)
    for p in refs["pending"]:
        add(p["pub"], "reference:" + p["reason"])
    for h, row in instances["hosts"].items():
        if row["state"] != "verified":
            add(h, "host:unverified")
    for u in transition["unverified"]:
        add(u["authority"], "transition:" + u["reason"])
    failed = sorted(k for k, ok in proofs.items() if not ok)
    out = {"verdict": "offline-complete" if not failed else "limited", "failed": failed, "proofs": proofs,
           "chain": {"trace": trace.get("trace"), "tender": kakdwip},
           "training": {t: r["current"] for t, r in training["records"].items()},
           "checks": {"departmental": coverage["counts"], "district": {"districts": districts["districts"],
                                                                       "other_authority": other_authority},
                      "utility": kinds},
           "transition": transition,
           "departments": {did: coverage["rows"][did]["state"] for did in keys["keys"]},
           "delegated": {"authorities": {k: v["state"] for k, v in auths["nodes"].items()},
                         "units": chains["units"], "offices": {k: v["current"]["count"] for k, v in offices.items()}},
           "unresolved": {k: sorted(v) for k, v in sorted(unresolved.items())}}
    out["digest"] = digest({k: v for k, v in out.items() if k != "digest"})
    return out
