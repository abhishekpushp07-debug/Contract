"""B27 group checks: five scenarios that run each group's controls together, plus a builder-side review record."""
from v3.b27 import arunachal as R
from v3.b27 import assam as A
from v3.b27 import fixtures as F
from v3.b27 import meghalaya as M
from v3.b27 import regional as X
from v3.b27 import sikkim as S
from v3.b27.common import digest


def review_record(check, first, again):
    """B27 Private diff of an unchanged replay: top-level keys whose canonical bytes differ, plus both digests."""
    keys = sorted(set(first) | set(again))
    return {"check": check, "first": digest(first), "again": digest(again),
            "diff": [k for k in keys if digest(first.get(k)) != digest(again.get(k))]}


# ---------------------------------------------------------------- B27-1 Assam
COUNCIL_NOTICE = {"id": "AS-INV-AC-11", "subject": "Synthetic embankment protection in the council area",
                  "body": "Sealed bids are invited for the work below.",
                  "bid_terms": {"closes": "2026-11-27T14:00:00+05:30", "emd": 50000}}
COUNCIL_DOC = {"contract_id": "SYN/HAC/PWD/2026-27/11", "signature": "Principal Secretary, Synthetic Hills "
               "Autonomous Council", "schedule": {"kind": "construction", "asset": "SYN-EMB-HILL-2"}}
DISTRICT_DOC = {"contract_id": "SYN/DC-HILL/DEV/2026-27/04", "signature": "Deputy Commissioner, Synthetic Hill "
                "District Administration", "schedule": {"kind": "construction", "asset": "SYN-EMB-HILL-2"}}
HILL_TENDERS = [{"id": "AS-INV-AC-11", "division": "AS-AC-HILLS-PWD", "year": "2026-27", "serial": "11",
                 "terms": {"closes": "2026-11-27T14:00:00+05:30"}},
                {"id": "AS-INV-DC-11", "division": "AS-DC-HILL-DEV", "year": "2026-27", "serial": "11",
                 "terms": {"closes": "2026-11-25T14:00:00+05:30"}}]
HILL_AMENDMENT = {"id": "AS-AMD-HAC-1", "division": "AS-AC-HILLS-PWD", "ref_verbatim": "পৰিষদ/লোককাৰ্য/২০২৬-২৭/১১",
                  "changes": {"closes": "2026-12-02T14:00:00+05:30"}}


def group1(mirror=True):
    """B27-1 A council invitation served from the district board stays the council's in every Assam control."""
    attrs = [A.attribute(F.council_observation(mirror), F.AS_REGISTER, F.AS_BOARDS),
             A.attribute(F.DISTRICT_OBSERVATION, F.AS_REGISTER, F.AS_BOARDS)]
    published = {"AS-INV-AC-11": "2026-11-06", "AS-INV-DC-04": "2026-11-07"}
    sample = A.freeze_sample([{"id": a["invitation"], "department": a["purchaser"], "ref": a["ref"],
                               "published_on": published[a["invitation"]]} for a in attrs], F.WINDOW, F.AS_FROZEN_ON)
    misses = A.index_misses(sample, [{"ref": "SYN/DC-HILL/DEV/2026-27/04", "listed_on": "2026-11-08"}])
    flood = A.flood_control([COUNCIL_NOTICE], F.AS_OF)
    pairs = A.contract_pairs([COUNCIL_DOC, DISTRICT_DOC], F.AS_REGISTER)
    amendment = A.resolve_amendment(HILL_AMENDMENT, HILL_TENDERS)
    by_id = {a["invitation"]: a for a in attrs}
    return {"council_invitation": {"purchaser": by_id["AS-INV-AC-11"]["purchaser"],
                                   "host": by_id["AS-INV-AC-11"]["host"]["body"]},
            "tally": A.purchaser_tally(attrs),
            "misses": {r["department"]: r["status"] for r in misses["rows"]},
            "flood_eligible": flood["eligible"],
            "contract_buyers": {c["contract_id"]: c["buyer"] for c in pairs["contracts"]},
            "amendment_parent": amendment["parent"]}


# ---------------------------------------------------------------- B27-2 Arunachal Pradesh
def group2(segment=False):
    """B27-2 A verified division channel never stands in for the worksite of a cross-district road."""
    channels = R.channel_checks(F.AR_ROUTES, F.AR_SAMPLED, F.ar_observations(), F.WINDOW)
    site = R.road_worksite(F.road_invitation(segment), F.ROUTE_MAP)
    parties = R.scheme_parties(F.RE_AWARD, F.re_supply(), F.AR_REGISTER)
    board = R.board_timeline("AR-DB-NEW", F.new_board_entries(), F.MONTHS)
    deadline = R.reconcile_extension(F.AR_TENDER, F.ar_extension("2026-11-20T17:00:00+05:30"))
    return {"division_channel": channels["routes"]["AR-PWD"]["status"], "worksite": site["status"],
            "district": site["district"], "reason": site["reason"], "candidates": site["candidates"],
            "scheme_body": parties["contracting_body"], "new_board_unknown": board["unknown"],
            "submission_date": deadline["submission_date"]}


# ---------------------------------------------------------------- B27-3 Meghalaya
MIRROR_CHECK = {"council": "ML-ADC-JH", "url": "https://ml-health.invalid/notices/state-0412",
                "checked_on": "2026-11-08", "result": "notice-seen", "access": "ok"}


def group3(mirror=True):
    """B27-3 A department mirror counts once in comparison and never evidences an autonomous council board."""
    observations = M.comparison_set(F.ml_observations(mirror=mirror))
    checks = [c for c in F.adc_checks() if c["council"] != "ML-ADC-JH"] + [MIRROR_CHECK if mirror else
                                                                           F.adc_checks()[1]]
    councils = M.council_evidence(F.ADC_DIRECTORY, checks)
    local = M.local_register_coverage("ML-ADC-JH", F.jh_local_register(repost_only=mirror), F.ML_STATE_LIST,
                                      F.ML_REGISTER)
    supply = M.supply_parties(F.hospital_tender(), F.ML_REGISTER)
    correction = M.link_correction(F.ml_correction(), F.ML_INVITATIONS)
    return {"observation_count": observations["count"],
            "mirrors": {o["ref"]: len(o["mirrors"]) for o in observations["observations"]},
            "councils": {c: r["status"] for c, r in councils["councils"].items()},
            "jh_local": [local["coverage"], local["reason"]], "supply_office": supply["contracting_office"],
            "correction_parent": correction["parent"]}


# ---------------------------------------------------------------- B27-4 Sikkim
def group4(old_labels=True):
    """B27-4 Old and new district labels reconcile to one current geography each; no duplicate area appears."""
    directories = S.directory_validity(F.sk_directories(), F.SK_ORDER, F.SK_AS_OF)
    wording = S.district_wording(F.sk_infra_notice("North Sikkim District" if old_labels else "Mangan District"),
                                 F.SK_CROSSWALK)
    rows = F.municipal_rows(repost=True)
    if not old_labels:
        rows = [dict(r, district_label="Gangtok") if r["district_label"] == "East Sikkim" else r for r in rows]
    postings = S.municipal_postings(rows, F.SK_PREDECESSORS)
    agency = S.signing_agency(F.tourism_invitation(), F.SK_ROSTER)
    amendment = S.resolve_by_parent(F.sk_amendment(), F.SK_REGISTER)
    geographies = sorted({wording["current"]} | set(postings["districts"]))
    return {"current_directory": directories["current"], "printed": wording["printed"],
            "geographies": geographies, "geography_count": len(geographies), "bids": postings["count"],
            "labels": sorted({lbl for b in postings["bids"] for lbl in b["labels"]}),
            "tourism_buyer": agency["buyer"], "amendment_parent": amendment["parent"]}


# ---------------------------------------------------------------- B27-5 regional
NEC_LINKS = [{"from": "SYN/NEC/PLG/2026-27/08", "to": "NEC-PLANNING", "kind": "purchasing"},
             {"from": "NEC-PLANNING", "to": "NEC", "kind": "purchasing"},
             {"from": "SYN/NEC/PLG/2026-27/08", "to": "as-portal.invalid", "kind": "hosting"},
             {"from": "SYN/NEC/PLG/2026-27/08", "to": "ml-portal.invalid", "kind": "hosting"}]
NEC_ORDER = {"id": "SYN/NEC/PLG/2026-27/08", "obligation": "Complete the work within 18 months", "consignee": None,
             "lines": [{"item": "Construction of synthetic ring road, package 1", "qty": 1, "unit": "job",
                        "rate": 41000000.0}]}
NEC_GAPS = [{"route": "NEC-R-PORTAL", "jurisdiction": "NEC", "status": "inaccessible", "checked_on": "2026-11-05"},
            {"route": "NEC-R-PORTAL", "jurisdiction": "NEC", "status": "inaccessible", "checked_on": "2026-11-12"}]


def group5(second_state=True):
    """B27-5 One regional invitation spans several states: one record, one purchaser, several supported locations."""
    nec = X.nec_invitations(F.NEC_POSTINGS, F.nec_annexes(second_state))
    tree = X.hierarchies(["SYN/NEC/PLG/2026-27/08"], NEC_LINKS)
    site = X.site_district("SYN-SITE-KM31", "2026-11-05", F.BOUNDARY_VERSIONS)
    order = X.classify_order(NEC_ORDER, F.NE_ROSTER)
    gaps = X.unverified_counts(NEC_GAPS + F.gap_checks())
    first = nec["invitations"][0]
    return {"records": nec["count"], "nec_08_states": first["states"],
            "nec_08_postings": [p["portal"] for p in first["postings"]],
            "purchasing_root": list(tree["roots"]), "hosts": tree["hosting"]["SYN/NEC/PLG/2026-27/08"],
            "ar_site_district": site["district"], "class": order["class"],
            "gap_channels": gaps["channels"]["total"], "gap_areas": gaps["areas"]["jurisdictions"]}
