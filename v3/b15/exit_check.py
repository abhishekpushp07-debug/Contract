"""B15 exit (offline): direct DJB chain, DJB multi-reference join, municipal quotation, Union filter and full register."""
from copy import deepcopy

from v3.b15 import directory as D
from v3.b15 import eproc as E
from v3.b15 import fixtures as F
from v3.b15 import omissions as O
from v3.b15 import records as RC
from v3.b15 import routes as R
from v3.b15.common import Rejected


def direct_chain(classes, juris, traced, schedule):
    """B15-exit DJB from directory label to signed-NIT type, GNCTD group, confirmed portal issuer and schedule."""
    body = classes["bodies"].get("DJB", {})
    portal = traced["located"].get(F.DJB_ID)
    chain = {"directory": body.get("label"), "type": body.get("type"),
             "basis": (body.get("basis") or {}).get("ref"), "group": juris["buyers"]["DJB"]["group"],
             "portal_id": F.DJB_ID if portal else None, "issuer": portal["issuer"] if portal else None,
             "submission": schedule["submission"], "technical_opening": schedule["technical_opening"]}
    chain["state"] = "proven" if all(chain.values()) and chain["group"] == "gnctd" else "incomplete"
    return chain


def exit_register(classes, aliases, budget, juris, portal, traced, low_value, rfq, council, ndmc, joined, chain,
                  health, edu, infra, districts, coverage, filters):
    """B15-exit Count every department and delegated unit; list each unresolved route once with its reason."""
    exceptions = [{"kind": "unclassified-office", "id": o, "reason": "no-charter-evidence"} for o in classes["unclassified"]]
    exceptions += [{"kind": "alias-pair", "id": "+".join(p["ids"]), "reason": "identity-unproven"}
                   for p in aliases["pairs"] if p["decision"] == "review"]
    exceptions += [{"kind": "budget-unit", "id": u["unit"], "reason": "budget-only"}
                   for rows in budget["units"].values() for u in rows if u["status"] == "budget-only"]
    exceptions += [{"kind": "education-issuer", "id": i, "reason": "not-in-directory"}
                   for i in budget["education_only_issuers"]]
    exceptions += [{"kind": "buyer", "id": b, "reason": "jurisdiction-unresolved"} for b in juris["groups"]["unresolved"]]
    exceptions += [{"kind": "portal-org", "id": r["org_id"], "reason": "portal-only"} for r in portal["portal_only"]]
    exceptions += [{"kind": "directory-office", "id": o, "reason": "not-on-portal"} for o in portal["directory_only"]]
    if not portal["completeness"]["declared"]:
        exceptions.append({"kind": "portal-list", "id": portal["observed"], "reason": portal["completeness"]["reason"]})
    exceptions += [{"kind": "portal-id", "id": g["id"], "reason": g["reason"]} for g in traced["gaps"]]
    if low_value["maintenance"] != "maintained":
        exceptions.append({"kind": "low-value-service", "id": low_value["destination_host"],
                           "reason": low_value["maintenance"]})
    if not low_value["cutoff"]["applied"]:
        exceptions.append({"kind": "value-cutoff", "id": low_value["link"], "reason": low_value["cutoff"]["reason"]})
    exceptions += [{"kind": "rfq", "id": h["id"], "reason": h["reason"]} for h in rfq["held"]]
    exceptions += [{"kind": "ndmc-notice", "id": k, "reason": v["reason"]} for k, v in sorted(ndmc.items())
                   if v["state"] == "unresolved"]
    exceptions += [{"kind": "health-unit", "id": u, "reason": health["sample"][u]["reason"]} for u in health["gaps"]]
    exceptions += [{"kind": "education-unit", "id": c["unit"], "reason": "no-own-publication"}
                   for c in edu["checks"] if c["state"] != "verified"]
    exceptions += [{"kind": "infra-buyer", "id": b, "reason": infra["buyers"][b]["reasons"][0]} for b in infra["gaps"]]
    exceptions += [{"kind": "district", "id": d["code"], "reason": "coverage-unresolved"} for d in districts["absent"]]
    exceptions += [{"kind": "coverage", "id": "exhaustive-claim", "reason": b} for b in coverage["blockers"]]
    quotation = council["opportunities"].get("council:D/2024")
    etender = council["opportunities"].get("portal:2026_NDMC_301903_1")
    q_state = ("proven" if quotation and etender and quotation["mode"] == "physical" and etender["mode"] == "online"
               and quotation["deadline"] != etender["deadline"] and ndmc["NN-2"]["buyer"] == "L-NDMC" else "incomplete")
    opp = next(iter(joined["opportunities"].values()), None) if joined.get("opportunities") else None
    j_state = ("proven" if opp and len(opp["listings"]) == 3 and all(opp["references"].values()) else "incomplete")
    union_ok = filters["gnctd_delhi"] == ["N-DJB"] and "N-POL" in filters["union"] and "N-POL-2" in filters["union"]
    delegated = {"health": sorted(health["sample"]), "education": [c["unit"] for c in edu["checks"]],
                 "districts": sorted(r["office"] for r in districts["matched"].values()),
                 "rfq_branches": sorted({k["branch"] for k in rfq["keys"].values()})}
    verdict = ("chain-join-quotation" if chain["state"] == j_state == q_state == "proven" and union_ok else "limited")
    return {"direct": chain, "join": {"state": j_state, "references": opp["references"] if opp else None,
                                      "listings": opp["listings"] if opp else [], "error": joined.get("error")},
            "quotation": {"state": q_state, "council": quotation, "etender": etender},
            "union_filter": {"independent": union_ok, **filters},
            "accounted": {"directory_bodies": len(classes["bodies"]), "by_type": classes["counts"],
                          "unclassified": len(classes["unclassified"]),
                          "delegated": {k: len(v) for k, v in delegated.items()},
                          "buyer_groups": {g: len(v) for g, v in juris["groups"].items()}},
            "delegated": delegated, "exceptions": exceptions, "verdict": verdict}


def run(unsigned=False, quotation_online=False, police_unlinked=False):
    """B15-exit Wire the synthetic fixtures through the group controls and build the exit register."""
    rows = F.directory_rows()
    classes = D.classify_bodies(rows, F.charters(), F.CATEGORY_TYPES)
    aliases = D.review_aliases(rows, F.IDENTITY, F.NAME_PAIRS)
    budget = D.reconcile_budget(F.budget_pages(), rows, F.EDUCATION_ISSUERS)
    register = deepcopy(F.BUYERS)
    if police_unlinked:
        register["POLICE"]["evidence"] = None
    juris = D.jurisdiction(register)
    portal = E.compare_portal(F.portal_snapshot(), rows, F.EPROC_EXPECTED)
    traced = E.trace_references([F.DJB_ID, F.DE_ID], F.lookups().get, F.EXPECTED_ISSUERS)
    low_value = R.low_value_service(F.LOW_VALUE_LINK, F.LOW_VALUE_HOPS, F.LOW_VALUE_NOTICES, F.THRESHOLD_ORDERS,
                                    F.AS_OF)
    rfq = R.rfq_keys(F.rfqs())
    quotation = dict(F.QUOTATION)
    if quotation_online:
        quotation["clause"] = "Quotations shall be submitted online by 03:00 PM on 10-12-2026."
    council = R.index_council([quotation], [F.ETENDER])
    ndmc = RC.resolve_ndmc(F.ndmc_notices(), F.NDMC_EDITION, F.LEGAL_NAMES, F.ACRONYMS)
    nit = dict(F.SIGNED_NIT, signed=not unsigned)
    try:
        joined = RC.join_references(nit, F.LISTINGS + [F.RFP_ONLY_LISTING])
    except Rejected as err:
        joined = {"error": err.reason}
    schedule = RC.parse_schedule(F.schedule())
    chain = direct_chain(classes, juris, traced, schedule)
    health = O.health_sample(F.HEALTH_UNITS, F.health_evidence(), F.BOARD_LINKS, rows)
    edu = O.education_sample(F.EDU_STRATA, F.edu_observations())
    infra = O.infra_checks(F.INFRA_REQUIRED, F.infra_checks(), F.INFRA_PREFIX)
    districts = O.district_coverage(rows, F.DISTRICT_OFFICES, F.revenue_editions(), F.AS_OF)
    coverage = O.coverage_report(F.roster(), F.route_checks(), juris)
    filters = {"gnctd_delhi": E.worksite_filter(F.WORKSITE_NOTICES, juris, group="gnctd", place="Delhi"),
               "union": E.worksite_filter(F.WORKSITE_NOTICES, juris, group="union"),
               "delhi_worksite": E.worksite_filter(F.WORKSITE_NOTICES, juris, place="Delhi")}
    return exit_register(classes, aliases, budget, juris, portal, traced, low_value, rfq, council, ndmc, joined, chain,
                         health, edu, infra, districts, coverage, filters)
