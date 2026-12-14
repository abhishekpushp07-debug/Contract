"""B23 group checks: five scenarios that run each group's controls together, plus a builder-side review record."""
from v3.b23 import dnhdd as D
from v3.b23 import fixtures as F
from v3.b23 import gujarat as G
from v3.b23 import maharashtra as M
from v3.b23 import rajasthan as R
from v3.b23 import regional as X
from v3.b23.common import Rejected, digest


def review_record(check, first, again):
    """B23 Private diff of an unchanged replay: top-level keys whose canonical bytes differ, plus both digests."""
    keys = sorted(set(first) | set(again))
    return {"check": check, "first": digest(first), "again": digest(again),
            "diff": [k for k in keys if digest(first.get(k)) != digest(again.get(k))]}


def group1(schedule=None):
    """B23-1 One water invitation spans several districts: one SPPP row, one buyer, one history, every district."""
    table = R.district_table(F.WATER_INVITATION, schedule or F.water_schedule(third=True), F.DISTRICTS_RJ)
    coverage = R.sppp_coverage(F.SPPP_ROWS[:1], F.eproc_rows(), F.EPROC_DETAILS)
    buyer = R.agency_buyer({"id": F.WATER_INVITATION["id"], "title": "Regional water supply works",
                            "contracting_party": "Employer: Synthetic Rajasthan Public Health Engineering Department",
                            "scope": "Pipelines and pumping stations."}, F.REGISTRY)
    presence = {}
    for district in table["by_line"]["1"]:
        index = {"district": district, "queried_at": "2026-11-06T11:00:00+05:30",
                 "rows": [{"issuer": "RJ-PHED", "ref": F.WATER_INVITATION["id"]}]}
        sample = {"sample_id": "SYN-RJ-WATER-S1", "board": "RJ-PHED", "frozen_at": "2026-11-05T09:00:00+05:30",
                  "rows": [{"ref": F.WATER_INVITATION["id"]}]}
        presence[district] = R.city_comparison(sample, index)["rows"][0]["status"]
    base = {"bid": F.WATER_INVITATION["id"], "cutoff": "2026-11-24T15:00:00+05:30"}
    ext = R.extension_history(base, [{"rev": "SYN-EXT-W1", "prior": base["cutoff"], "new": "2026-12-01T15:00:00+05:30",
                                      "published": "2026-11-21"}],
                              [{"register": "SPPP", "rev": "SYN-EXT-W1", "seen_at": "2026-11-21T12:00:00+05:30"},
                               {"register": "eProc", "rev": "SYN-EXT-W1", "seen_at": "2026-11-21T12:30:00+05:30"}])
    return {"invitations": table["invitations"], "districts": table["by_line"]["1"], "presence": presence,
            "buyer": buyer["buyer"], "online": coverage["rows"][0]["online_submission"],
            "extensions": len(ext["history"]), "cutoff": ext["current_cutoff"]}


def group2(trial_platform_buyer=True):
    """B23-2 Platform operator versus buyer across tenants, bids, estates, the Surat register and corrections."""
    access = G.tenant_access(F.GJ_TENANTS, F.gj_probes())
    bids = [G.bid_buyer(b, F.REGISTRY, F.OFFICERS, F.PLATFORMS) for b in (F.gj_bid(branded=True), F.GJ_SIBLING_BID)]
    estate = G.estate_contract(F.estate_contract(), F.REGISTRY)
    register = G.municipal_reconcile(F.smc_register(), F.SMC_DIVISION_ROWS, F.smc_history())
    events = G.correction_events(F.correction_posts())
    buyers = sorted({b["buyer"] for b in bids} | {estate["buyer"]} | {e["issuer"] for e in events["events"]})
    refused = None
    if trial_platform_buyer:
        trial = dict(F.gj_bid(), attached_bid={"department": "nProcure", "officer": "Helpdesk"})
        try:
            G.bid_buyer(trial, F.REGISTRY, F.OFFICERS, F.PLATFORMS)
        except Rejected as err:
            refused = err.reason
    return {"buyers": buyers, "platforms": sorted({b["platform"] for b in bids}),
            "tenant_outcomes": {h: v["outcome"] for h, v in access.items()},
            "register": [r["status"] for r in register["rows"]], "platform_buyer_trial": refused,
            "platform_is_buyer": any(F.REGISTRY[b]["kind"] == "platform" for b in buyers)}


SAME_NUMBER = [{"issuer": "MH-PMRDA", "local_no": "ENG/12/2026-27", "portal_id": "2026_PMRDA_118204_1"},
               {"issuer": "MH-PMC", "local_no": "ENG/12/2026-27", "portal_id": "2026_PMC_118311_1"}]


def group3(observations=None):
    """B23-3 An urban authority's own number keys its bid beside the portal ID; equal numbers stay apart."""
    bids = M.bid_identifiers(observations or SAME_NUMBER)
    contracts = M.authority_contracts(F.mh_tenders(copied_title=True), F.REGISTRY)
    coverage = M.city_coverage(F.MH_FROZEN, F.mh_results())
    lighting = M.lighting_purchaser(F.lighting_contract(), F.REGISTRY)
    refs = [M.marathi_reference(c, F.MH_REFERENCES) for c in F.marathi_corrigenda()]
    return {"bids": sorted([b["issuer"], b["local_no"], b["portal_current"]] for b in bids["bids"].values()),
            "bid_count": bids["count"], "contracts": [c["authority"] for c in contracts["contracts"]],
            "pune": coverage["cities"]["Pune"]["coverage"], "purchaser": lighting["purchaser"],
            "references": [r["target"] for r in refs]}


HISTORIC = [("SYN-DNHDD-N1", "U.T. of Dadra & Nagar Haveli", "DNHDD-PWD-DIV-SLV"),
            ("SYN-DNHDD-N2", "Daman", "DNHDD-PWD-DIV-DMN"), ("SYN-DNHDD-N3", "Diu", "DNHDD-PWD-DIV-DIU"),
            ("SYN-DNHDD-N4", "Silvassa", "DNHDD-PWD-DIV-SLV"), ("SYN-DNHDD-N5", "DADRA AND NAGAR HAVELI",
                                                                 "DNHDD-PWD-DIV-SLV")]


def group4(extra=()):
    """B23-4 Historic district spellings across hosts, copies and corrections never add a territory."""
    access = D.access_outcomes(F.DNH_TARGETS, F.dnh_checks())
    notices = [{"id": i, "date": "2026-11-12", "division": d, "district_text": text}
               for i, text, d in HISTORIC + list(extra)]
    works = D.works_tenders(notices, F.ALIASES)
    civic = D.civic_trace(F.SMC_SOURCES, F.ut_copies(admin_heading=True), F.REGISTRY)
    split = D.district_split(F.DD_HOST, ["Daman", "Diu"], F.dd_responses())
    fixed = D.legacy_correction(F.LEGACY_CORRECTION, F.alias_sets(shared_serial=True), F.procurements())
    samples = X.local_samples(F.samples(), [], F.JURIS_ALIASES)
    return {"territories": works["territories"], "districts": works["districts"],
            "spellings": [t["original_spelling"] for t in works["tenders"]], "access": len(access),
            "civic_buyers": [c["buyer"] for c in civic], "split": {k: v["outcome"] for k, v in split.items()},
            "changed": fixed["changed"], "jurisdictions": sorted(samples["jurisdictions"]),
            "ut_samples": samples["jurisdictions"]["DNHDD"]["samples"]}


def group5(entries=None):
    """B23-5 A Gujarati or Marathi repost links to its tender and adds no procurement."""
    linked = X.reference_variants(entries or F.variants())
    packages = X.package_overlaps(F.packages())
    owner = X.contracting_buyer(F.purchase_terms(), F.REGISTRY)
    samples = X.local_samples(F.samples(), [], F.JURIS_ALIASES)
    missing = X.missing_authorities(F.ROSTERS, F.PAST_NAMES, F.VERIFIED, F.listed_missing(), "2026-11-15")
    tenders = len(linked["links"]) + len([v for v in linked["variants"]
                                          if not any(v["id"] in g["ids"] for g in linked["links"])])
    return {"posts": len(linked["variants"]), "tenders": tenders, "held": [h["ids"] for h in linked["held"]],
            "procurements": packages["count"], "package_rows": len(F.packages()),
            "duplicates": packages["duplicates"], "buyer": owner["buyer"], "samples_complete": samples["complete"],
            "missing_reconciled": all(v["reconciled"] for v in missing.values())}
