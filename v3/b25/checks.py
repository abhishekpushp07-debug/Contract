"""B25 group checks: five scenarios that run each group's controls together, plus a builder-side review record."""
from v3.b25 import andhra as A
from v3.b25 import fixtures as F
from v3.b25 import goa as G
from v3.b25 import karnataka as K
from v3.b25 import regional as X
from v3.b25 import telangana as T
from v3.b25.common import Rejected, digest, party


def review_record(check, first, again):
    """B25 Private diff of an unchanged replay: top-level keys whose canonical bytes differ, plus both digests."""
    keys = sorted(set(first) | set(again))
    return {"check": check, "first": digest(first), "again": digest(again),
            "diff": [k for k in keys if digest(first.get(k)) != digest(again.get(k))]}


def group1(shell=True, legacy_extension=True):
    """B25-1 A complete legacy archive, a portal shell and an archive-only extension never stand in for KPPP."""
    matrix = K.route_matrix(F.KA_ROUTES, F.ka_records(shell), F.WINDOW)
    match = K.kppp_match(F.kppp_extract(), F.KA_INVITATIONS)
    depot = K.depot_contract(F.depot_notice(), F.KA_REGISTER)
    civic = K.civic_index(F.civic_entries(mandya=True))
    ext = K.extension_status(F.KA_TENDERS, F.ka_proposals(legacy_extension))["SYN-KPPP-2026-PWD-0418"]
    archive = [r for r in matrix["rows"] if r["system"] == "legacy-eproc"]
    return {"current_service": matrix["current_coverage"], "legacy_only": matrix["legacy_only"],
            "archive_credit": sorted({r["credit"] for r in archive}),
            "pwd_route": next(r["reason"] for r in matrix["rows"] if r["route"] == "KA-R1"),
            "kppp_matched": match["matched"], "deadline": ext["deadline"], "deadline_status": ext["status"],
            "depot_buyer": depot["buyer"], "civic_counts": civic["counts"]}


LEGACY_REVISIONS = [
    {"id": "SYN-AP-PKG-1-C1", "seq": 1, "predecessor": "SYN-AP-PKG-1",
     "scope": {"state": "AP", "division": "AP-WRD-DIV-KNL", "year": "2008-09", "legacy_code": "IRR/PKG-23/2008"}},
    {"id": "SYN-AP-PKG-1-C2", "seq": 2, "predecessor": "SYN-AP-PKG-1-C1",
     "scope": {"state": "AP", "division": "AP-WRD-DIV-KNL", "year": "2008-09", "legacy_code": "IRR/PKG-23/2008"}},
    {"id": "SYN-TS-PKG-9-C1", "seq": 1, "predecessor": "SYN-TS-PKG-9",
     "scope": {"state": "TS", "division": "TS-ID-DIV-MBNR", "year": "2008-09", "legacy_code": "IRR/PKG-23/2008"}}]


def group2(revisions=None, telangana=True):
    """B25-2 A Telangana job reusing an Andhra legacy number stays a separate package with its own chain."""
    packages = A.namespace_packages(F.ap_packages(telangana))
    by_key = {p["key"]: p for p in packages["packages"]}
    routed = {}
    for rev in revisions or LEGACY_REVISIONS:
        key = A.package_key(dict(rev["scope"], id=rev["id"]))
        if key not in by_key:
            raise Rejected("revision-without-package", rev=rev["id"])
        routed.setdefault(key, []).append(rev)
    chains = {}
    for key, revs in sorted(routed.items()):
        pkg = by_key[key]
        chain = A.amendment_chain({"id": pkg["ids"][0]}, revs)
        chains[pkg["state"] + ":" + pkg["ids"][0]] = {"latest": chain["latest"], "complete": chain["complete"],
                                                      "revisions": len(chain["chain"])}
    host = A.ap_host(F.AP_CONTROL, F.AP_SAMPLE, F.AP_AMENDMENT)
    order = A.supply_order(F.supply_order(), F.AP_REGISTER)
    copies = A.district_copy(F.AP_MUNICIPAL, F.district_copies())
    return {"packages": packages["count"], "shared_codes": packages["shared_codes"], "chains": chains,
            "host": host["host"], "listing_access": host["listing_access"], "supply_buyer": order["buyer"],
            "copies": [c["status"] for c in copies["copies"]]}


def group3(ts_grant=False):
    """B25-3 Andhra and Telangana share one listing format, yet reuse is decided per host and action."""
    rights = T.host_listing_rights(F.TS_DIRECTORY, F.ts_terms(ts_grant), F.WHEN)
    streams = X.permitted_streams(F.stream_inputs(), F.stream_terms(ts_grant=ts_grant), F.WHEN)
    service = T.service_intervals(F.ts_service())
    buyer = T.industrial_buyer(F.industrial_order(), F.TS_ROSTER)
    repost = T.hyderabad_repost(F.HYD_NOTICE, F.hyd_reposts(), F.TS_PLACES, F.TS_ROSTER)
    filing = T.filing_revision(F.TS_FILING, F.ts_filing_revision(online=True))
    feeds = streams["inputs"]
    return {"shared_format": feeds["ap-eproc-feed"]["format"] == feeds["ts-eproc-feed"]["format"],
            "ts_host": rights["host"], "ts_reuse": rights["reuse"]["reason"],
            "ts_feed": [feeds["ts-eproc-feed"]["status"], feeds["ts-eproc-feed"]["rows"] is not None],
            "ap_feed": [feeds["ap-eproc-feed"]["status"], len(feeds["ap-eproc-feed"]["rows"] or [])],
            "available": streams["available"], "performance_days": service["performance"]["days"],
            "buyer": buyer["buyer"], "authority": repost["authority"], "channel": filing["filing"]["channel"],
            "closes": filing["closes"]}


PORT_INVITATION = {"id": "SYN-MPA/CE/2026-27/33", "inviting": "Chief Engineer, Synthetic Mormugao Port Authority",
                   "description": "Improvement of the beach access path at Calangute beach"}
PORT_DOC = {"issuer": "IN-PORT-MRM", "ref": "SYN-GA-PWD/WD-VI/2026-27/33", "lot": "1"}


def group4(port=True):
    """B25-4 A national port's invitation never counts as, or corrects, a Goa state works invitation."""
    directory = G.department_total(F.ga_directory(port), F.GA_ROSTER)
    works = G.works_division(F.ga_works(), F.GA_DIVISIONS, F.GA_PLACES)
    port_body = party(PORT_INVITATION["inviting"], F.GA_ROSTER, "inviting-body")
    try:
        G.works_division(PORT_INVITATION, F.GA_DIVISIONS, F.GA_PLACES)
        port_as_division = "accepted"
    except Rejected as err:
        port_as_division = err.reason
    order = G.agency_project(F.ga_order(), F.GA_ROSTER)
    coverage = G.district_coverage(F.GA_SAMPLES, F.ga_observations(), F.GA_CHANNELS)
    docs = dict(F.GA_DOCS, **{"DOC-MPA-33": PORT_DOC})
    port_fix = G.apply_corrigendum(F.GA_PARENT, {"id": "SYN-MPA-CORR-1", "link": "DOC-MPA-33",
                                                  "changes": {"emd": 90000}}, docs)
    return {"state_total": directory["state_total"], "outside_state": [r["id"] for r in directory["outside_state"]],
            "state_invitation": [works["division"], works["department"]],
            "port_invitation": [port_body["id"], port_body["control"], port_as_division],
            "shared_site": [s["place"] for s in works["sites"]], "port_correction": [port_fix["applied"],
                                                                                     port_fix["mismatch"]],
            "state_terms": port_fix["terms"], "water_buyer": order["buyer"],
            "districts": {d: v["status"] for d, v in coverage.items()}}


def group5(cross_state=True):
    """B25-5 The same project, lot, legacy number or transliterated name across states never merges records."""
    lots = X.lot_schedules(F.lot_observations(other_state=cross_state))
    packages = A.namespace_packages(F.ap_packages(telangana=cross_state))
    names = X.alias_index(F.aliases(collide=cross_state))
    services = X.service_sample(F.service_invitations())
    complete = X.state_completeness(F.FRAMES, F.results())
    ka_lot = lots["lots"]["KA|KA-PWD-DIV-HSN|PRJ-118|2"]
    return {"lot_keys": sorted(lots["lots"]), "ka_lot2_changes": len(ka_lot["changes"]),
            "ka_lot2_closes": ka_lot["closes"], "packages": packages["count"],
            "shared_codes": packages["shared_codes"], "offices": names["office_count"],
            "pending_review": [p["candidates"] for p in names["pending_review"]],
            "qualified_services": services["qualified"],
            "state_totals": {s: v["weighted_total"] for s, v in complete["states"].items()}}
