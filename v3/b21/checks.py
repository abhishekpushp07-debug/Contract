"""B21 group checks: five scenarios that run each group's controls together on synthetic inputs."""
from v3.b21 import fixtures as F
from v3.b21 import haryana as H
from v3.b21 import himachal as P
from v3.b21 import punjab as B
from v3.b21 import regional as X
from v3.b21 import uttarakhand as U
from v3.b21.common import Rejected


def group1(trial_clause=None):
    """B21-1 A mandi board tender stays with the board across republication, district copies and a renamed corrigendum."""
    notice = dict(F.MANDI_NOTICE, contract_clause=trial_clause) if trial_clause else F.MANDI_NOTICE
    buyer = B.mandi_buyer(notice, F.mandi_postings(agri_banner=True), F.REGISTRY, F.HOSTS)
    register = B.civic_register(F.civic_postings() + [F.MANDI_ORIGINAL_POSTING, F.MANDI_DISTRICT_COPY],
                                F.REGISTRY, F.HOSTS)
    copy = next(p for p in register["postings"] if p["posting"] == F.MANDI_DISTRICT_COPY["id"])
    link = B.corrigendum_link(F.MANDI_CORRIGENDUM, F.PB_ORIGINALS, F.REGISTRY)
    original = next(o for o in F.PB_ORIGINALS if o["id"] == link["original"])
    service = B.service_qualifies(F.PB_REFS + [F.MANDI_REF], F.pb_results(), F.AUDIT_WINDOW)
    canal = B.irrigation_example(F.irrigation_invitation(), F.DIVISIONS, F.CANALS, F.PB_PLACES)
    return {"buyer": buyer["buyer"], "publishers": buyer["publishers"], "banner_mentions": buyer["banner_mentions"],
            "copy": {"tag": copy["tag"], "signer": copy["signer"], "same_as": copy["same_as"]},
            "corrigendum": {"original": link["original"], "office": original["office"]},
            "service": {r["ref"]: r["status"] for r in service["references"]}, "service_qualifies": service["qualifies"],
            "canal_division": canal["division"]}


GGN_STATE = [{"source": "HR-ETENDERS", "buyer": "HR-MCG", "invitation": "EE-1/2026/45", "year": 2026,
              "url": "https://etenders.hr.invalid/view/2026_HRY_413001_1", "posted_on": "2026-11-18"},
             {"source": "HR-ETENDERS", "buyer": "HR-GMDA", "invitation": "EE-1/2026/45", "year": 2026,
              "url": "https://etenders.hr.invalid/view/2026_HRY_413007_1", "posted_on": "2026-11-18"}]
GGN_LOCAL = [{"source": "HR-MCG-SITE", "buyer": "HR-MCG", "invitation": "EE-1 / 2026 / 45", "year": 2026,
              "url": "https://mcg.hr.invalid/tenders/45.pdf", "posted_on": "2026-11-17"}]
GGN_MANDATES = [{"mandate_id": "SYN-HR-MND-11", "body": "HR-MCG", "mandate": "roads-and-drains",
                 "office": "Executive Engineer, Synthetic Municipal Corporation Gurugram"},
                {"mandate_id": "SYN-HR-MND-12", "body": "HR-GMDA", "mandate": "master-roads",
                 "office": "Executive Engineer, Infrastructure-I, Synthetic Gurugram Metropolitan Development Authority"}]
GGN_WARDS = [{"mandate_id": "SYN-HR-MND-11", "ward": "GGN-W45"}, {"mandate_id": "SYN-HR-MND-12", "ward": "GGN-W45"}]


def group2(gmda_title=None):
    """B21-2 Gurugram and Gurgaon notices keep municipal and development authorities apart in every control."""
    gmda = dict(F.GMDA_NOTICE, title=gmda_title) if gmda_title else F.GMDA_NOTICE
    notices = [H.urban_notice(n, F.REGISTRY, F.HR_CITIES) for n in (F.MCG_NOTICE, gmda)]
    offices = H.purchasing_offices(GGN_MANDATES, GGN_WARDS)
    bids = H.reconcile_posting(GGN_STATE, GGN_LOCAL)
    search = H.register_search(dict(F.hr_search(), search_id="SYN-HR-Q-GGN"))
    lots = H.lot_extension({"tender": "2026_HRY_413007_1", "lots": {"1": {"closing": F.t("11-28", "15:00")}}},
                           [{"id": "SYN-HR-CORR-21", "tender": "2026_HRY_413001_1", "lots": "All lots",
                             "new_closing": F.t("12-04", "15:00")}])
    return {"authorities": sorted(n["authority"] for n in notices),
            "kinds": sorted(n["authority_kind"] for n in notices),
            "cities": sorted({n["location"]["city"] for n in notices}), "offices": offices["count"],
            "ward": offices["wards"]["GGN-W45"], "bids": [(b["buyer"], len(b["publications"])) for b in bids["bids"]],
            "search": search["outcome"], "gmda_lots_changed": lots["changed_lots"], "gmda_ignored": lots["ignored"]}


def group3(town="Kotlu"):
    """B21-3 A hill section is placed by chainage; the town it passes neither moves its district nor its publisher."""
    section = P.hill_section(F.hill_package(town), F.ROAD_DISTRICTS, F.TOWNS)
    omissions = P.pwd_omissions(F.HP_PWD_EXTRACT, F.hp_portal_extract(drop=(F.HILL_REF,)), F.HP_OFFICE_MAP)
    agencies = P.river_agencies(F.river_notices(same_river=True), F.REGISTRY)
    rural = P.rural_board_notice(F.rural_notice(F.DC_HEADING), F.REGISTRY, F.HOSTS)
    chain = P.revision_chain(F.HP_BASE, F.hp_deliveries(redeliver=True))
    town_row = section["nearby_town"]
    return {"section": section["section"]["key"], "districts": section["districts"], "town": town_row,
            "basis": section["worksite_basis"],
            "hill_ref_status": [o["status"] for o in omissions["omissions"] if o["ref"] == F.HILL_REF],
            "entities": agencies["entities"], "rural_issuer": rural["issuer"], "terms": chain["terms"]}


def group4(site=False):
    """B21-4 Project and bridge names alone never assign a district; schedules, IDs and enclosures decide."""
    bridge = U.bridge_district(F.bridge_project(site=site), F.UK_DISTRICTS, F.NAMED_BRIDGES)
    water = U.bridge_district(F.WATER_PROJECT, F.UK_DISTRICTS, F.NAMED_BRIDGES)
    amendment = U.amendment_match(F.uk_amendment("2"), F.UK_CANDIDATES)
    copies = U.district_copies(F.uk_uploads())
    boards = U.board_contracts(F.reservoir_notices(reuse=True))
    roster = U.buyer_roster(F.UK_ROSTER, F.uk_portal())
    return {"bridge": [bridge["district"], bridge["status"]], "bridge_candidates": bridge["name_candidates"],
            "water": [water["district"], water["citation"]["page"]], "water_name_candidates": water["name_candidates"],
            "amendment": [amendment["match"], amendment["title_only_candidates"]],
            "copy_issuers": [i["issuer"] for i in copies["invitations"]], "contracts": boards["count"],
            "departments": roster["departments"]}


def group5(paused=True):
    """B21-5 A paused mountain utility is an access exception, never an empty source, across the regional controls."""
    status = X.utility_exceptions(F.UTIL_ROUTES, F.util_attempts(paused=paused))
    hp = status["SYN-HP-JSV-SML"]
    directory = X.directory_reconcile(F.EXPECTED_OFFICES, F.observed_offices(drop=("HP-JSV-SHIMLA",) if paused else ()))
    sample = X.non_works_sample(F.nonworks_invitations(), F.STATES_AVAILABLE)
    packages = X.road_packages(F.road_segments(second=True))
    names = X.script_names(F.name_records(), F.NAME_ORDERS)
    return {"status": hp["status"], "reported_empty": hp["reported_empty"], "district": hp["district"],
            "last_verified": hp["last_verified"], "failures": [f["outcome"] for f in hp["failures"]],
            "hp_missing": directory["HP"]["missing"], "sample_complete": sample["complete"],
            "packages": packages["count"], "buyers": names["count"],
            "uk_status": status["SYN-UK-JS-NTL"]["status"]}


def refused(call, *args, **kwargs):
    """B21 Run a control expected to refuse and return its reason code."""
    try:
        call(*args, **kwargs)
    except Rejected as err:
        return err.reason
    return None

