"""B27 synthetic fixtures modelled on the phase examples; no value here was observed on a real portal or board."""
import hashlib

SYNTHETIC = True
WINDOW = {"start": "2026-11-01", "end": "2026-11-30"}
AS_OF = "2026-11-15T12:00:00+05:30"


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- group 1: Assam
AS_SAMPLE = [
    {"id": "AS-S1", "department": "AS-WRD", "board": "wrd-board", "ref": "SYN/WRD/EE-DBR/2026-27/31",
     "published_on": "2026-11-03"},
    {"id": "AS-S2", "department": "AS-PWRD", "board": "pwrd-board", "ref": "SYN/PWRD/EE-JRT/2026-27/58",
     "published_on": "2026-11-09"},
    {"id": "AS-S3", "department": "AS-PHED", "board": "phed-board", "ref": "SYN/PHED/EE-NGN/2026-27/12",
     "published_on": "2026-11-17"}]
AS_FROZEN_ON = "2026-12-01"


def as_index(late=False):
    return [{"ref": "SYN/WRD/EE-DBR/2026-27/31", "listed_on": "2026-11-04"},
            {"ref": "SYN / PWRD / EE-JRT / 2026-27 / 58", "listed_on": "2026-12-01" if late else "2026-11-30"},
            {"ref": "SYN/PHED/EE-NGN/2025-26/12", "listed_on": "2026-11-18"}]


def embankment_notices(warning=False):
    rows = [
        {"id": "AS-E1", "subject": "Raising and strengthening of a synthetic embankment, reach 3",
         "body": "Sealed bids are invited from registered contractors for the work below.",
         "bid_terms": {"closes": "2026-11-28T14:00:00+05:30", "emd": 120000, "form_fee": 1500}},
        {"id": "AS-E2", "subject": "Anti-erosion spur on a synthetic river bank",
         "body": "The Executive Engineer invites online bids for the work below.",
         "bid_terms": {"closes": "2026-11-10T14:00:00+05:30", "emd": 90000}},
        {"id": "AS-E4", "subject": "Construction of a synthetic school boundary wall",
         "body": "Tenders are invited for the work below.",
         "bid_terms": {"closes": "2026-11-26T14:00:00+05:30", "emd": 30000}}]
    if warning:
        rows.append({"id": "AS-E3", "subject": "Flood warning: synthetic embankment reach 3 under watch",
                     "body": "Water level above danger mark; residents near the embankment are advised to move.",
                     "bid_terms": None})
    return rows


AS_REGISTER = {
    "Synthetic Assam Public Works Department": {"id": "AS-PWD", "kind": "public-works", "entry": "REG-AS-01"},
    "Synthetic Guwahati Drainage Utility": {"id": "AS-UTIL-GDU", "kind": "utility", "entry": "REG-AS-02"},
    "Synthetic Hills Autonomous Council": {"id": "AS-AC-HILLS", "kind": "autonomous-council", "entry": "REG-AS-03"},
    "Synthetic Hill District Administration": {"id": "AS-DC-HILL", "kind": "district", "entry": "REG-AS-04"}}


def drain_documents(utility=False):
    rows = [{"contract_id": "SYN-PWD/GHY/DR/2026-27/07", "signature": "Executive Engineer, Synthetic Assam "
             "Public Works Department", "schedule": {"kind": "construction", "asset": "SYN-DRAIN-GHY-14"}},
            {"contract_id": "SYN-PWD/GHY/DR/2026-27/09", "signature": "Executive Engineer, Synthetic Assam "
             "Public Works Department", "schedule": {"kind": "construction", "asset": "SYN-DRAIN-GHY-22"}}]
    if utility:
        rows.append({"contract_id": "SYN-GDU/MNT/2026-27/03", "signature": "Manager (Maintenance), Synthetic "
                     "Guwahati Drainage Utility", "schedule": {"kind": "maintenance", "asset": "SYN-DRAIN-GHY-14"}})
    return rows


AS_BOARDS = {"council-hills.invalid": "AS-AC-HILLS", "district-hill.invalid": "AS-DC-HILL"}
COUNCIL_FILE = sha("synthetic council invitation SYN/HAC/PWD/2026-27/11")


def council_observation(mirror=False):
    base = "https://district-hill.invalid/notices/" if mirror else "https://council-hills.invalid/tenders/"
    return {"id": "AS-INV-AC-11", "ref": "SYN/HAC/PWD/2026-27/11", "url": base + "hac-11.pdf",
            "file_sha256": COUNCIL_FILE, "issuer_text": "Principal Secretary, Synthetic Hills Autonomous Council"}


DISTRICT_OBSERVATION = {"id": "AS-INV-DC-04", "ref": "SYN/DC-HILL/DEV/2026-27/04",
                        "url": "https://district-hill.invalid/notices/dc-04.pdf",
                        "file_sha256": sha("synthetic district invitation SYN/DC-HILL/DEV/2026-27/04"),
                        "issuer_text": "Deputy Commissioner, Synthetic Hill District Administration"}

AS_TENDERS = [
    {"id": "AS-T-45", "division": "AS-WRD-DIV-DBR", "year": "2026-27", "serial": "45",
     "ref": "SYN/WRD/DBR/2026-27/45", "terms": {"closes": "2026-11-27T14:00:00+05:30", "emd": 150000}},
    {"id": "AS-T-45-NLB", "division": "AS-WRD-DIV-NLB", "year": "2026-27", "serial": "45",
     "ref": "SYN/WRD/NLB/2026-27/45", "terms": {"closes": "2026-11-24T14:00:00+05:30", "emd": 80000}},
    {"id": "AS-T-46", "division": "AS-WRD-DIV-DBR", "year": "2026-27", "serial": "46",
     "ref": "SYN/WRD/DBR/2026-27/46", "terms": {"closes": "2026-11-29T14:00:00+05:30", "emd": 60000}}]


def as_amendment(year_digit="৬"):
    return {"id": "AS-AMD-1", "division": "AS-WRD-DIV-DBR",
            "ref_verbatim": "জলসম্পদ/ডিব্ৰুগড়/টেণ্ডাৰ/২০২" + year_digit + "-২৭/৪৫",
            "changes": {"closes": "2026-12-04T14:00:00+05:30"}}


# ---------------------------------------------------------------- group 2: Arunachal Pradesh
AR_ROUTES = [{"route": "AR-IDX", "kind": "state-index", "department": None},
             {"route": "AR-PWD", "kind": "department", "department": "AR-PWD"},
             {"route": "AR-RWD", "kind": "department", "department": "AR-RWD"},
             {"route": "AR-WRD", "kind": "department", "department": "AR-WRD"}]
AR_SAMPLED = ["AR-IDX", "AR-PWD", "AR-RWD"]


def ar_observations(index=True):
    rows = [{"route": "AR-PWD", "checked_on": "2026-11-05", "found": "SYN/AR-PWD/EE-ITN/2026-27/14"},
            {"route": "AR-RWD", "checked_on": "2026-11-06", "found": "SYN/AR-RWD/EE-ZIR/2026-27/03"}]
    if index:
        rows.append({"route": "AR-IDX", "checked_on": "2026-11-05", "found": "SYN/AR-PWD/EE-ITN/2026-27/14"})
    return rows


ROUTE_MAP = {"map": "SYN-AR-ROUTEMAP-2026-10", "dated": "2026-10-01",
             "roads": {"SYN-AR-RD-27": [{"from_km": 0, "to_km": 22, "district": "AR-D-PARENT"},
                                        {"from_km": 22, "to_km": 48, "district": "AR-D-NEW"}],
                       "SYN-AR-RD-09": [{"from_km": 0, "to_km": 30, "district": "AR-D-PARENT"}]}}


def road_invitation(segment=True):
    row = {"id": "SYN/AR-PWD/HWY-DIV/2026-27/14", "division": "AR-PWD-DIV-HWY", "road": "SYN-AR-RD-27",
           "division_districts": ["AR-D-PARENT", "AR-D-NEW"], "published_on": "2026-11-05"}
    if segment:
        row["segment"] = {"from_km": 24, "to_km": 31}
    return row


ROAD_SIBLING = {"id": "SYN/AR-PWD/HWY-DIV/2026-27/15", "division": "AR-PWD-DIV-HWY", "road": "SYN-AR-RD-09",
                "division_districts": ["AR-D-PARENT", "AR-D-NEW"], "published_on": "2026-11-05",
                "segment": {"from_km": 3, "to_km": 8}}

AR_REGISTER = {
    "Synthetic Arunachal Rural Works Department": {"id": "AR-RWD", "kind": "rural-works"},
    "Synthetic Arunachal Department of Power": {"id": "AR-DOP", "kind": "power"},
    "Synthetic Siang Hydro Power Company": {"id": "AR-HYD-SIANG", "kind": "hydropower"},
    "Synthetic Kameng Hydro Power Company": {"id": "AR-HYD-KAMENG", "kind": "hydropower"}}
RE_AWARD = {"scheme": "SYN-AR-RE-2026-07", "award_id": "SYN/AR-RWD/RE/2026-27/07",
            "signatory": "Superintending Engineer, Synthetic Arunachal Rural Works Department"}


def re_supply(operator="Synthetic Siang Hydro Power Company"):
    return {"scheme": "SYN-AR-RE-2026-07", "arrangement": "SYN-SUPPLY-RE-07", "station": "SYN-SHP-11",
            "operator": operator}


RE_SIBLING_AWARD = {"scheme": "SYN-AR-RE-2026-08", "award_id": "SYN/AR-DOP/RE/2026-27/08",
                    "signatory": "Chief Engineer, Synthetic Arunachal Department of Power"}
RE_SIBLING_SUPPLY = {"scheme": "SYN-AR-RE-2026-08", "arrangement": "SYN-SUPPLY-RE-08", "station": "SYN-SHP-04",
                     "operator": "Synthetic Siang Hydro Power Company"}
MONTHS = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]


def new_board_entries(later=False):
    return [{"id": "NB-0", "published_on": "2026-06-20", "verified": False},
            {"id": "NB-1", "published_on": "2026-09-14" if later else "2026-08-14", "verified": True},
            {"id": "NB-2", "published_on": "2026-09-02", "verified": True},
            {"id": "NB-3", "published_on": "2026-11-03", "verified": True}]


OLD_BOARD_ENTRIES = [{"id": "OB-1", "published_on": "2026-06-03", "verified": True},
                     {"id": "OB-2", "published_on": "2026-10-21", "verified": True}]
AR_TENDER = {"id": "SYN/AR-PWD/EE-ITN/2026-27/21", "closes": "2026-11-20T15:00:00+05:30"}


def ar_extension(new_close="2026-11-20T15:00:00+05:30"):
    return {"id": "SYN-AR-EXT-1", "tender": "SYN/AR-PWD/EE-ITN/2026-27/21", "new_close": new_close}


LATE_TENDER = {"id": "SYN/AR-PWD/EE-ITN/2026-27/22", "closes": "2026-11-20T23:00:00+05:30"}


# ---------------------------------------------------------------- group 3: Meghalaya
def ml_observations(mirror=False):
    rows = [{"url": "https://ml-eproc.invalid/list/0412", "kind": "state-listing",
             "ref": "SYN/ML-PHE/EE-SHG/2026-27/12"},
            {"url": "https://ml-eproc.invalid/list/0415", "kind": "state-listing",
             "ref": "SYN/ML-PWD/EE-JWI/2026-27/07"},
            {"url": "https://ml-phe.invalid/tenders/12", "kind": "department-copy",
             "ref": "SYN/ML-PHE/EE-SHG/2026-27/12",
             "upstream": "https://ml-eproc.invalid/list/0412"},
            {"url": "https://ml-phe.invalid/tenders/19", "kind": "department-original",
             "ref": "SYN/ML-PHE/EE-TURA/2026-27/19"}]
    if mirror:
        rows.append({"url": "https://ml-health.invalid/notices/state-0412", "kind": "department-copy",
                     "ref": "SYN / ML-PHE / EE-SHG / 2026-27 / 12", "upstream": "https://ml-eproc.invalid/list/0412"})
    return rows


ML_REGISTER = {
    "Synthetic PHE Shillong Division": {"id": "ML-PHE-DIV-SHG", "kind": "office"},
    "Synthetic Shillong Civil Hospital": {"id": "ML-HOSP-SHG", "kind": "hospital"},
    "Synthetic Tura Civil Hospital": {"id": "ML-HOSP-TURA", "kind": "hospital"},
    "Synthetic Jaintia Hills ADC": {"id": "ML-ADC-JH", "kind": "autonomous-council"},
    "Synthetic Meghalaya PWD Jowai Division": {"id": "ML-PWD-DIV-JWI", "kind": "office"}}


def hospital_tender(second=False):
    rows = [{"row": 1, "item": "Water supply line and storage tank", "consignee": "Synthetic Shillong Civil Hospital"}]
    if second:
        rows.append({"row": 2, "item": "Water supply line and storage tank",
                     "consignee": "Synthetic Tura Civil Hospital"})
    return {"id": "SYN/ML-PHE/EE-SHG/2026-27/12", "signature": "Executive Engineer, Synthetic PHE Shillong Division",
            "schedule": rows}


HOSPITAL_SIBLING = {"id": "SYN/ML-PHE/EE-SHG/2026-27/13", "signature": "Executive Engineer, Synthetic PHE "
                    "Shillong Division", "schedule": [{"row": 1, "item": "Overhead reservoir repair",
                                                       "consignee": "Synthetic Tura Civil Hospital"}]}
ADC_DIRECTORY = [{"council": "ML-ADC-KH", "board": "https://khadc.invalid/"},
                 {"council": "ML-ADC-JH", "board": "https://jhadc.invalid/"},
                 {"council": "ML-ADC-GH", "board": "https://ghadc.invalid/"}]


def adc_checks(swap=False):
    return [{"council": "ML-ADC-KH", "url": "https://khadc.invalid/tenders", "checked_on": "2026-11-07",
             "result": "notice-seen", "access": "ok"},
            {"council": "ML-ADC-JH",
             "url": "https://khadc.invalid/tenders" if swap else "https://jhadc.invalid/notices",
             "checked_on": "2026-11-08", "result": "notice-seen", "access": "ok"},
            {"council": "ML-ADC-GH", "url": "https://ghadc.invalid/", "checked_on": "2026-11-09",
             "result": "access-gap", "access": "tls-error"}]


ML_STATE_LIST = ["SYN/ML-PWD/EE-JWI/2026-27/07", "SYN/ML-PHE/EE-SHG/2026-27/12"]


def jh_local_register(repost_only=False):
    second = ({"id": "JH-L2", "ref": "SYN/ML-PHE/EE-SHG/2026-27/12", "signature": None} if repost_only else
              {"id": "JH-L2", "ref": "SYN/JHADC/EE/2026-27/04", "signature": "Executive Member, Synthetic Jaintia "
               "Hills ADC"})
    return [{"id": "JH-L1", "ref": "SYN/ML-PWD/EE-JWI/2026-27/07", "signature": None}, second]


ML_INVITATIONS = [{"id": "ML-INV-JWI-07", "office": "ML-PWD-DIV-JWI", "number": "07/2026-27",
                   "title": "Improvement of synthetic Jowai bypass road"},
                  {"id": "ML-INV-TURA-07", "office": "ML-PWD-DIV-TURA", "number": "07/2026-27",
                   "title": "Improvement of synthetic Tura market road"}]


def ml_correction(heading="Corrigendum: Improvement of synthetic Jowai bypass road"):
    return {"id": "SYN-ML-CORR-3", "office": "ML-PWD-DIV-JWI", "heading": heading,
            "body": "In partial modification of NIT No. 07/2026-27 dated 02.11.2026, the bid due date is revised."}


ML_SIBLING_CORRECTION = {"id": "SYN-ML-CORR-4", "office": "ML-PWD-DIV-TURA",
                         "heading": "Corrigendum: Improvement of synthetic Tura market road",
                         "body": "Reference NIT No. 07/2026-27: the EMD amount is revised."}


# ---------------------------------------------------------------- group 4: Sikkim
# The boundary order, its dates and the label crosswalk below are synthetic placeholders, not a gazette reading.
SK_ORDER = {"order": "SYN-SK-BOUNDARY-ORDER-1", "effective": "2022-01-01"}
SK_AS_OF = "2026-11-15"


def sk_directories(successor=True):
    rows = [{"route": "SK-DIR-LEGACY", "scope": "district", "valid_from": "2016-04-01", "online": True,
             "successor": "SK-DIR-CURRENT"},
            {"route": "SK-DIR-MUNI", "scope": "municipal", "valid_from": "2023-04-01", "online": True,
             "successor": None}]
    if successor:
        rows.append({"route": "SK-DIR-CURRENT", "scope": "district", "valid_from": "2022-02-15", "online": True,
                     "successor": None})
    return rows


SK_CROSSWALK = [
    {"label": "Mangan", "current": "SK-MGN", "order": "SYN-SK-BOUNDARY-ORDER-1", "effective": "2022-01-01"},
    {"label": "North Sikkim", "current": "SK-MGN", "order": "SYN-SK-BOUNDARY-ORDER-1", "effective": "2022-01-01"},
    {"label": "Gangtok", "current": "SK-GTK", "order": "SYN-SK-BOUNDARY-ORDER-1", "effective": "2022-01-01"},
    {"label": "Namchi", "current": "SK-NMC", "order": "SYN-SK-BOUNDARY-ORDER-1", "effective": "2022-01-01"}]


def sk_infra_notice(printed="Mangan District"):
    return {"id": "SYN/SK-RMD/EE-MGN/2026-27/05", "district_printed": printed, "published_on": "2026-11-06"}


SK_INFRA_SIBLING = {"id": "SYN/SK-RMD/EE-NMC/2026-27/06", "district_printed": "Namchi District",
                    "published_on": "2026-11-06"}
SK_ROSTER = {"Synthetic Sikkim Tourism Department": {"id": "SK-TOUR", "kind": "tourism"},
             "Synthetic Sikkim Power Department": {"id": "SK-POWER", "kind": "power"}}


def tourism_invitation(power_approval=False):
    return {"id": "SYN/SK-TOUR/EE/2026-27/09", "signatory": "Chief Engineer, Synthetic Sikkim Tourism Department",
            "schedule": [{"item": "Viewpoint shelter", "trade": "civil"},
                         {"item": "Floodlighting and cabling", "trade": "electrical"}],
            "approvals": ([{"role": "technical-approval", "by": "Superintending Engineer, Synthetic Sikkim Power "
                            "Department"}] if power_approval else [])}


POWER_INVITATION = {"id": "SYN/SK-POWER/EE/2026-27/14", "signatory": "Chief Engineer, Synthetic Sikkim Power "
                    "Department", "schedule": [{"item": "Feeder line", "trade": "electrical"}], "approvals": []}
SK_PREDECESSORS = {"East Sikkim": {"current": "SK-GTK", "order": "SYN-SK-BOUNDARY-ORDER-1"},
                   "Gangtok": {"current": "SK-GTK", "order": "SYN-SK-BOUNDARY-ORDER-1"},
                   "South Sikkim": {"current": "SK-NMC", "order": "SYN-SK-BOUNDARY-ORDER-1"},
                   "Namchi": {"current": "SK-NMC", "order": "SYN-SK-BOUNDARY-ORDER-1"}}


def municipal_rows(repost=False):
    rows = [{"id": "SK-P1", "board": "district-east", "district_label": "East Sikkim",
             "municipality": "SK-MUN-SYN-HILLTOWN", "ref": "SYN/HTNP/2026-27/03",
             "original_published_on": "2026-11-02"},
            {"id": "SK-P2", "board": "district-namchi", "district_label": "Namchi",
             "municipality": "SK-MUN-SYN-VALLEY", "ref": "SYN/VMC/2026-27/11", "original_published_on": "2026-11-04"}]
    if repost:
        rows.append({"id": "SK-P3", "board": "district-gangtok", "district_label": "Gangtok",
                     "municipality": "SK-MUN-SYN-HILLTOWN", "ref": "SYN / HTNP / 2026-27 / 03",
                     "original_published_on": "2026-11-02"})
    return rows


SK_REGISTER = {"SK-RMD-DIV-GTK": [
    {"ref": "SYN/RMD/GTK/2026-27/118", "title": "Repair of synthetic link road at km 4"},
    {"ref": "SYN/RMD/GTK/2026-27/119", "title": "Drainage works on synthetic ridge road"}]}


def sk_amendment(cites="SYN/RMD/GTK/2026-27/118"):
    return {"id": "SYN-SK-AMD-2", "issuer": "SK-RMD-DIV-GTK", "cites": cites,
            "title": "Repair of synthetic link road at km 4"}


SK_SIBLING_AMENDMENT = {"id": "SYN-SK-AMD-3", "issuer": "SK-RMD-DIV-GTK", "cites": "SYN/RMD/GTK/2026-27/119",
                        "title": "Drainage works on synthetic ridge road"}


# ---------------------------------------------------------------- group 5: regional
HIER_INVITATIONS = ["AS-INV-AC-11", "AS-INV-DC-04"]


def hier_links(attach=False):
    rows = [{"from": "AS-INV-AC-11", "to": "AS-AC-HILLS-PWD", "kind": "purchasing"},
            {"from": "AS-AC-HILLS-PWD", "to": "AS-AC-HILLS", "kind": "purchasing"},
            {"from": "AS-INV-DC-04", "to": "AS-DC-HILL", "kind": "purchasing"},
            {"from": "AS-DC-HILL", "to": "AS-GOV", "kind": "purchasing"},
            {"from": "AS-INV-AC-11", "to": "BOARD-AC-HILLS", "kind": "hosting"},
            {"from": "AS-INV-DC-04", "to": "BOARD-DC-HILL", "kind": "hosting"},
            {"from": "BOARD-DC-HILL", "to": "AS-DC-HILL", "kind": "hosting"}]
    if attach:
        rows.append({"from": "AS-INV-AC-11", "to": "BOARD-DC-HILL", "kind": "hosting"})
    return rows


NEC_POSTINGS = [{"nec_ref": "SYN/NEC/PLG/2026-27/08", "portal": "as-portal.invalid", "state": "AS"},
                {"nec_ref": "SYN / NEC / PLG / 2026-27 / 08", "portal": "ml-portal.invalid", "state": "ML"},
                {"nec_ref": "SYN/NEC/PLG/2026-27/09", "portal": "nec.invalid", "state": "AR"}]


def nec_annexes(second_state=False):
    first = [{"row": 1, "state": "AS", "place": "Synthetic Haflong ring road", "citation": "Annex A row 1"}]
    if second_state:
        first.append({"row": 2, "state": "ML", "place": "Synthetic Jowai link road", "citation": "Annex A row 2"})
    return {"SYN/NEC/PLG/2026-27/08": first,
            "SYN/NEC/PLG/2026-27/09": [{"row": 1, "state": "AR", "place": "Synthetic Ziro bridge",
                                        "citation": "Annex A row 1"},
                                       {"row": 2, "state": "NL", "place": "Synthetic hill road", "citation": None}]}


BOUNDARY_VERSIONS = [
    {"version": "SYN-AR-BND-V1", "effective_from": "2019-01-01",
     "mapping": {"SYN-SITE-KM31": "AR-D-PARENT", "SYN-SITE-KM05": "AR-D-PARENT"}},
    {"version": "SYN-AR-BND-V2", "effective_from": "2024-09-01",
     "mapping": {"SYN-SITE-KM31": "AR-D-NEW", "SYN-SITE-KM05": "AR-D-PARENT"}}]
NE_ROSTER = {"Synthetic PHE Stores Division Nagaon": {"id": "AS-PHE-STORES-NGN", "kind": "stores-division"},
             "Synthetic PWD Works Division Nagaon": {"id": "AS-PWD-WORKS-NGN", "kind": "works-division"}}


def goods_order(consignee="Synthetic PHE Stores Division Nagaon"):
    return {"id": "SYN/AS-PHED/STORES/2026-27/22", "obligation": "Supply and deliver within 60 days of order",
            "consignee": consignee,
            "lines": [{"item": "Ductile iron pipes 100 mm", "qty": 1200, "unit": "m", "rate": 1450.0},
                      {"item": "Sluice valves 100 mm", "qty": 40, "unit": "nos", "rate": 8200.0}]}


WORKS_ORDER = {"id": "SYN/AS-PWD/NGN/2026-27/31", "obligation": "Complete the work within 9 months",
               "consignee": "Synthetic PWD Works Division Nagaon",
               "lines": [{"item": "Construction of synthetic culvert at km 7", "qty": 1, "unit": "job",
                          "rate": 2400000.0}]}


def gap_checks(second=False):
    rows = [{"route": "AR-R-DB-NEW", "jurisdiction": "AR-D-NEW", "status": "inaccessible", "checked_on": "2026-11-05"},
            {"route": "AR-R-DB-NEW", "jurisdiction": "AR-D-NEW", "status": "inaccessible", "checked_on": "2026-11-12"},
            {"route": "ML-R-ADC-GH", "jurisdiction": "ML-ADC-GH", "status": "access-gap", "checked_on": "2026-11-09"},
            {"route": "SK-R-DB-GTK", "jurisdiction": "SK-GTK", "status": "timeout", "checked_on": "2026-11-06"},
            {"route": "SK-R-DB-GTK", "jurisdiction": "SK-GTK", "status": "verified", "checked_on": "2026-11-10"},
            {"route": "AS-R-DB-HILL", "jurisdiction": "AS-DC-HILL", "status": "verified", "checked_on": "2026-11-04"}]
    if second:
        rows.append({"route": "AR-R-PWD-NEW", "jurisdiction": "AR-D-NEW", "status": "inaccessible",
                     "checked_on": "2026-11-13"})
    return rows


# ---------------------------------------------------------------- exit
EXIT_ROUTES = [
    {"route": "AS-R-WRD", "state": "AS", "kind": "department", "department": "AS-WRD"},
    {"route": "AS-R-DB-HILL", "state": "AS", "kind": "district", "department": None},
    {"route": "AS-R-AC-HILLS", "state": "AS", "kind": "council", "department": None},
    {"route": "AR-R-PWD", "state": "AR", "kind": "department", "department": "AR-PWD"},
    {"route": "AR-R-DB-PARENT", "state": "AR", "kind": "district", "department": None},
    {"route": "AR-R-DB-NEW", "state": "AR", "kind": "district", "department": None},
    {"route": "ML-R-PHE", "state": "ML", "kind": "department", "department": "ML-PHE"},
    {"route": "ML-R-DB-EKH", "state": "ML", "kind": "district", "department": None},
    {"route": "SK-R-RMD", "state": "SK", "kind": "department", "department": "SK-RMD"},
    {"route": "SK-R-DB-GTK", "state": "SK", "kind": "district", "department": None},
    {"route": "SK-R-DB-EAST", "state": "SK", "kind": "district", "department": None}]


def exit_observations(sk_district=True):
    rows = [{"route": "AS-R-WRD", "checked_on": "2026-11-03", "found": "SYN/WRD/EE-DBR/2026-27/31"},
            {"route": "AS-R-DB-HILL", "checked_on": "2026-11-07", "found": "SYN/DC-HILL/DEV/2026-27/04"},
            {"route": "AS-R-AC-HILLS", "checked_on": "2026-11-06", "found": "SYN/HAC/PWD/2026-27/11"},
            {"route": "AR-R-PWD", "checked_on": "2026-11-05", "found": "SYN/AR-PWD/EE-ITN/2026-27/14"},
            {"route": "AR-R-DB-PARENT", "checked_on": "2026-11-06", "found": "SYN/AR-DC-PARENT/2026-27/02"},
            {"route": "AR-R-DB-NEW", "checked_on": "2026-11-03", "found": "SYN/AR-DC-NEW/2026-27/01"},
            {"route": "ML-R-PHE", "checked_on": "2026-11-04", "found": "SYN/ML-PHE/EE-TURA/2026-27/19"},
            {"route": "ML-R-DB-EKH", "checked_on": "2026-11-08", "found": "SYN/ML-DC-EKH/2026-27/05"},
            {"route": "SK-R-RMD", "checked_on": "2026-11-06", "found": "SYN/SK-RMD/EE-MGN/2026-27/05"},
            {"route": "SK-R-DB-EAST", "checked_on": "2026-11-09", "found": "SYN/HTNP/2026-27/03"}]
    if sk_district:
        rows.append({"route": "SK-R-DB-GTK", "checked_on": "2026-11-10", "found": "SYN/HTNP/2026-27/03"})
    return rows


EXIT_LABELS = {"Synthetic Hill District": "AS-DC-HILL", "Parent District": "AR-D-PARENT", "New District": "AR-D-NEW",
               "East Khasi Hills": "ML-D-EKH", "Gangtok": "SK-GTK", "East Sikkim": "SK-GTK",
               "Synthetic Split District": "AR-D-SPLIT"}
# Rollback variant: a verified district board whose district link is only uncertain (AR-D-SPLIT is otherwise unverified).
EXIT_SPLIT_ROUTE = {"route": "AR-R-DB-SPLIT", "state": "AR", "kind": "district", "department": None}
EXIT_SPLIT_OBSERVATION = {"route": "AR-R-DB-SPLIT", "checked_on": "2026-11-11", "found": "SYN/AR-DC-SPLIT/2026-27/01"}


def exit_links(undocumented=False, uncertain=False, doubled=False, division=False):
    rows = [{"route": "AS-R-DB-HILL", "label": "Synthetic Hill District", "certain": True},
            {"route": "AR-R-DB-PARENT", "label": "Parent District", "certain": True},
            {"route": "AR-R-DB-NEW", "label": "New District", "certain": True},
            {"route": "ML-R-DB-EKH", "label": "East Khasi Hills", "certain": True},
            {"route": "SK-R-DB-GTK", "label": "Gangtok", "certain": True},
            {"route": "SK-R-DB-EAST", "label": "East Sikkim" if not undocumented else "Old East Circle",
             "certain": True}]
    if uncertain:
        rows.append({"route": "AR-R-DB-SPLIT", "label": "Synthetic Split District", "certain": False})
    if doubled:  # one route carrying both a certain and an uncertain district link
        rows.append({"route": "AR-R-DB-NEW", "label": "Parent District", "certain": False})
    if division:  # a departmental division route wrongly carrying a certain district link
        rows.append({"route": "AR-R-PWD", "label": "Synthetic Split District", "certain": True})
    return rows


EXIT_COUNCILS = [{"council": "AS-AC-HILLS", "board": "https://council-hills.invalid/"}] + ADC_DIRECTORY
EXIT_COUNCIL_CHECKS = [{"council": "AS-AC-HILLS", "url": "https://council-hills.invalid/tenders",
                        "checked_on": "2026-11-06", "result": "notice-seen", "access": "ok"}] + adc_checks()
EXIT_NEW_BOARDS = {"AR-D-NEW": new_board_entries()}
