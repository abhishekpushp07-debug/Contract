"""B26 synthetic fixtures. Every value is invented; references only mimic the shape of real notices."""
from copy import deepcopy

SYNTHETIC = True
WINDOW = {"id": "AW-B26-2026-11", "start": "2026-11-01", "end": "2026-11-30"}
TN_PORTAL = "https://tn-tenders.invalid"
TN_HIGHWAYS = "https://tn-highways.invalid"
KL_PORTAL = "https://kl-etenders.invalid"
KL_LSG = "https://kl-lsg-board.invalid"
PY_PORTAL = "https://py-tenders.invalid"
LD_ADMIN = "https://ld-admin.invalid"

# ================================================================ group 1: Tamil Nadu
TN_DEPT = "SYN-TN-WATER-DEPT"
TN_WATER = "SYN-TN-WATER-BOARD"
TN_SEWER = "SYN-TN-SEWERAGE-BOARD"
TN_ROSTER = {
    TN_DEPT: {"kind": "department", "legal_name": "SYN Municipal Administration and Water Supply Department",
              "parent": None},
    TN_WATER: {"kind": "enterprise", "legal_name": "SYN Tamil Nadu Water Supply Board", "parent": TN_DEPT},
    "SYN-TN-POWER-CORP": {"kind": "enterprise", "legal_name": "SYN Tamil Nadu Power Generation Corporation",
                          "parent": "SYN-TN-ENERGY-DEPT"},
    "SYN-TN-ENERGY-DEPT": {"kind": "department", "legal_name": "SYN Energy Department", "parent": None},
}


def tn_roster(second_enterprise=False):
    """B26.01 Enterprises and departments under audit; `second_enterprise` adds a sibling board under the same department."""
    roster = deepcopy(TN_ROSTER)
    if second_enterprise:
        roster[TN_SEWER] = {"kind": "enterprise", "legal_name": "SYN Tamil Nadu Sewerage Board", "parent": TN_DEPT}
    return roster


def tn_observations():
    """B26.01 Portal observations in the audit window; each names the entity printed on the bid."""
    return deepcopy([
        {"id": "OBS-TN-1", "route": TN_PORTAL + "/org/water-board", "named_on_bid": "SYN Tamil Nadu Water Supply Board",
         "ref": "SYN-TWB/CHN/WS/41/2026-27", "published_on": "2026-11-06", "window": WINDOW["id"]},
        {"id": "OBS-TN-2", "route": TN_PORTAL + "/org/water-dept", "ref": "SYN-MAWS/G2/77/2026",
         "named_on_bid": "SYN Municipal Administration and Water Supply Department", "published_on": "2026-11-12",
         "window": WINDOW["id"]},
        {"id": "OBS-TN-3", "route": TN_PORTAL + "/org/power-corp", "ref": "SYN-TNPG/MTR/PUR/118/2026-27",
         "named_on_bid": "SYN Tamil Nadu Power Generation Corporation", "published_on": "2026-11-19",
         "window": WINDOW["id"]}])


def tn_highway(final_marker="Km 18/200", second_row_end="Km 6/800"):
    """B26.02 A highways invitation: one issuing division and a chainage schedule."""
    return {"ref": "SYN-HW/CDB/CHN/NIT-07/2026-27", "division": "SYN Highways Construction and Maintenance Division, Chengalpattu",
            "route_id": "SYN-SH-49X",
            "schedule": [{"item": "Widening to four lanes", "from": "Km 12/400", "to": final_marker},
                         {"item": "Culvert reconstruction", "from": "Km 4/050", "to": second_row_end}]}


# district limits along the synthetic route, in metres from the zero marker
TN_ROUTE_DISTRICTS = [{"district": "Chengalpattu", "from_m": 0, "to_m": 19_500},
                      {"district": "Kancheepuram", "from_m": 19_500, "to_m": 40_000}]


def tn_sector_notices(one_board=False):
    """B26.03 Water, housing and power invitations; `one_board` republishes all three on the department board."""
    boards = {"water": TN_PORTAL + "/org/water-board", "housing": TN_PORTAL + "/org/housing-board",
              "power": TN_PORTAL + "/org/power-corp"}
    rows = [{"id": "N-W", "sector": "water", "legal_name": "SYN Tamil Nadu Water Supply Board",
             "ref": "SYN-TWB/CHN/WS/41/2026-27"},
            {"id": "N-H", "sector": "housing", "legal_name": "SYN Tamil Nadu Housing Board",
             "ref": "SYN-TNHB/EE/CHN/09/2026-27"},
            {"id": "N-P", "sector": "power", "legal_name": "SYN Tamil Nadu Power Generation Corporation",
             "ref": "SYN-TNPG/MTR/PUR/118/2026-27"}]
    for row in rows:
        row["publisher"] = TN_PORTAL + "/org/housing-urban-dept" if one_board else boards[row["sector"]]
    return deepcopy(rows)


def tn_chennai_board():
    """B26.04 Two Chennai board notices already held as opportunities."""
    return deepcopy([
        {"board_ref": "SYN-GCC/ZONE9/RD/112/2026-27", "issued_on": "2026-11-04", "lot": "Lot 1",
         "title": "Relaying of bus route roads, Zone 9", "source": TN_PORTAL + "/chennai/notice/112"},
        {"board_ref": "SYN-GCC/ZONE9/RD/113/2026-27", "issued_on": "2026-11-04", "lot": "Lot 1",
         "title": "Storm water drain desilting, Zone 9", "source": TN_PORTAL + "/chennai/notice/113"}])


def tn_district_copy(district_file=False, issued_on="2026-11-04"):
    """B26.04 A district board copy of notice 112; `district_file` reposts it under the district's own file number."""
    return {"file_no": "SYN-CPT/DRDA/F-2231/2026" if district_file else "SYN-GCC/ZONE9/RD/112/2026-27",
            "cites": "SYN-GCC/ZONE9/RD/112/2026-27", "issued_on": issued_on, "lot": "Lot 1",
            "source": TN_PORTAL + "/district/chengalpattu/copy/2231"}


def tn_clauses():
    """B26.05 Tamil and English eligibility clauses keyed by section ID."""
    return deepcopy([
        {"section": "4.1", "lang": "en", "version": "EN-4.1-v1",
         "text": "Registered contractor of Class I or above."},
        {"section": "4.1", "lang": "ta", "version": "TA-4.1-v1",
         "text": "முதல் வகுப்பு அல்லது அதற்கு மேல் பதிவு பெற்ற ஒப்பந்ததாரர்."},
        {"section": "4.2", "lang": "en", "version": "EN-4.2-v1",
         "text": "Minimum average annual turnover Rs. 2.00 crore in the last three years."},
        {"section": "4.2", "lang": "ta", "version": "TA-4.2-v1",
         "text": "கடந்த மூன்று ஆண்டுகளில் குறைந்தபட்ச சராசரி ஆண்டு விற்றுமுதல் ரூ. 2.00 கோடி."}])


def tn_corrigendum(threshold="1.50"):
    """B26.05 A Tamil corrigendum to section 4.2; only the turnover figure varies."""
    return {"id": "SYN-TWB/CORR-1/2026-27", "lang": "ta", "section": "4.2", "issued_on": "2026-11-20",
            "text": "கடந்த மூன்று ஆண்டுகளில் குறைந்தபட்ச சராசரி ஆண்டு விற்றுமுதல் ரூ. %s கோடி." % threshold}


def tn_group_observations(drop_board_posting=False):
    """B26-1 The audit observations; `drop_board_posting` removes the water board's own posting."""
    rows = tn_observations()
    return [r for r in rows if not (drop_board_posting and r["id"] == "OBS-TN-1")]


# ================================================================ group 2: Kerala
KL_PERIOD = {"start": "2026-11-01", "end": "2026-11-30"}


def kl_local_sample():
    """B26.06 Local self-government invitations sampled from local boards, independently of the department board."""
    return deepcopy([
        {"issuer_ref": "SYN-GP-0712/WORKS/31/2026-27", "issuer": "SYN Grama Panchayat 0712", "kind": "panchayat",
         "published_on": "2026-11-03", "source": KL_LSG + "/gp-0712/31"},
        {"issuer_ref": "SYN-GP-0745/WORKS/08/2026-27", "issuer": "SYN Grama Panchayat 0745", "kind": "panchayat",
         "published_on": "2026-11-17", "source": KL_LSG + "/gp-0745/08"},
        {"issuer_ref": "SYN-MUN-KL09/ENG/22/2026-27", "issuer": "SYN Municipality KL09", "kind": "municipality",
         "published_on": "2026-11-21", "source": KL_LSG + "/mun-kl09/22"},
        {"issuer_ref": "SYN-GP-0712/WORKS/19/2026-27", "issuer": "SYN Grama Panchayat 0712", "kind": "panchayat",
         "published_on": "2026-10-12", "source": KL_LSG + "/gp-0712/19"}])


def kl_department_extract(omit_panchayat=False):
    """B26.06 Department board extract for the same period; `omit_panchayat` drops panchayat 0745's tender."""
    rows = [{"tender_id": "SYN-2026_LSGD_701233_1", "issuer_ref": "SYN-GP-0712 / WORKS / 31 / 2026-27",
             "published_on": "2026-11-03"},
            {"tender_id": "SYN-2026_LSGD_701987_1", "issuer_ref": "SYN-GP-0745/WORKS/08/2026-27",
             "published_on": "2026-11-17"},
            {"tender_id": "SYN-2026_LSGD_702410_1", "issuer_ref": "SYN-MUN-KL09/ENG/22/2026-27",
             "published_on": "2026-11-22"}]
    return deepcopy([r for r in rows if not (omit_panchayat and "0745" in r["issuer_ref"])])


KL_PANCHAYATS = {"G-0712": {"id": "SYN-KL-GP-0712", "name": "SYN Grama Panchayat 0712", "district": "Kozhikode"},
                 "G-0745": {"id": "SYN-KL-GP-0745", "name": "SYN Grama Panchayat 0745", "district": "Kannur"}}


def kl_local_works(supervisor="SYN Assistant Engineer, LSGD Sub Division, Perambra"):
    """B26.07 A signed local works notice: signatory block with panchayat code, approval block with supervising office."""
    return {"ref": "SYN-GP-0712/WORKS/31/2026-27",
            "signatory": {"designation": "Secretary", "panchayat_code": "G-0712"},
            "approval": {"technical_sanction_by": supervisor, "sanction_no": "SYN-TS/PBR/118/2026"}}


def kl_orders(electricity_supplier=False):
    """B26.08 A water board order and the electricity board's own order (headings and counterparty lines)."""
    water_supplier = "SYN Kerala State Electricity Board" if electricity_supplier else "SYN Pumpsets Private Limited"
    return deepcopy([
        {"id": "ORD-KWA-1", "heading": "SYN Kerala Water Authority - Purchase Order No. SYN-KWA/PH/221/2026",
         "counterparty": "Supplier: " + water_supplier, "item": "HT power supply for pumping station"
         if electricity_supplier else "Submersible pumpsets"},
        {"id": "ORD-KSEB-1", "heading": "SYN Kerala State Electricity Board - Purchase Order No. SYN-KSEB/TR/77/2026",
         "counterparty": "Supplier: SYN Transformers and Switchgear Limited", "item": "Distribution transformers"}])


KL_BOARDS = ["SYN Kerala Water Authority", "SYN Kerala State Electricity Board"]


def kl_panchayat_bids():
    """B26.09 Panchayat bids held with their own source list."""
    return deepcopy([
        {"bid_id": "SYN-GP-0712/WORKS/31/2026-27", "scope": "Retaining wall at ward 4 anganwadi",
         "sources": [KL_LSG + "/gp-0712/31"]},
        {"bid_id": "SYN-GP-0745/WORKS/08/2026-27", "scope": "Footpath paving, ward 11",
         "sources": [KL_LSG + "/gp-0745/08"]}])


def kl_district_sightings(later_copy=False):
    """B26.09 District register sightings; `later_copy` inserts a later copy of bid 31 on a different page."""
    rows = [{"local_ref": "SYN-GP-0712/WORKS/31/2026-27", "scope": "Retaining wall at ward 4 anganwadi",
             "url": "https://kl-district-kkd.invalid/register/2026/11/p3", "seen_on": "2026-11-05"}]
    if later_copy:
        rows.append({"local_ref": "SYN-GP-0712/WORKS/31/2026-27", "scope": "Retaining wall at ward 4 anganwadi",
                     "url": "https://kl-district-kkd.invalid/register/2026/11/p9", "seen_on": "2026-11-12"})
    return deepcopy(rows)


KL_ML_ORIGINAL = {"id": "ML-31-ORIG", "issued_on": "2026-11-03",
                  "clause": "ടെണ്ടർ സമർപ്പിക്കേണ്ട അവസാന തീയതി: 12.12.2026 വൈകുന്നേരം 3 മണി"}


def kl_ml_revisions(moved=True):
    """B26.10 A Malayalam correction; `moved` moves closing by two days, otherwise it restates the same deadline."""
    when = "14.12.2026" if moved else "12.12.2026"
    return [{"id": "ML-31-CORR-1", "issued_on": "2026-11-25",
             "clause": "തിരുത്ത്: ടെണ്ടർ സമർപ്പിക്കേണ്ട അവസാന തീയതി: %s വൈകുന്നേരം 3 മണി" % when}]


# ================================================================ group 3: Puducherry
PY_DIRECTORY = {
    "PY-PWD-PDY-01": {"office": "SYN PWD Buildings Division, Puducherry", "ut": "PY", "district": "Puducherry",
                      "department": "SYN Public Works Department"},
    "PY-HLT-PDY-02": {"office": "SYN Directorate of Health Stores, Puducherry", "ut": "PY", "district": "Puducherry",
                      "department": "SYN Health and Family Welfare Department"},
    "PY-PWD-KKL-01": {"office": "SYN PWD Division, Karaikal", "ut": "PY", "district": "Karaikal",
                      "department": "SYN Public Works Department"},
    "PY-PWD-MAH-01": {"office": "SYN PWD Sub Division, Mahe", "ut": "PY", "district": "Mahe",
                      "department": "SYN Public Works Department"},
    "PY-PWD-YNM-01": {"office": "SYN PWD Sub Division, Yanam", "ut": "PY", "district": "Yanam",
                      "department": "SYN Public Works Department"},
    "PY-EDU-PDY-03": {"office": "SYN Directorate of School Education, Puducherry", "ut": "PY",
                      "district": "Puducherry", "department": "SYN School Education Department"},
}
PY_DISTRICTS = {"Puducherry": "PY", "Karaikal": "PY", "Mahe": "PY", "Yanam": "PY"}
PY_DEPOT = "SYN Central Stores Depot, Lawspet, Puducherry 605008"


def py_sample(tn_buyer=False):
    """B26.11 Sampled purchases with office codes and delivery sites; `tn_buyer` adds a Tamil Nadu office using the same depot."""
    rows = [{"id": "S-1", "office_code": "PY-HLT-PDY-02", "delivered_to": PY_DEPOT, "ref": "SYN-DHS/PUR/44/2026-27"},
            {"id": "S-2", "office_code": "PY-EDU-PDY-03", "delivered_to": PY_DEPOT, "ref": "SYN-DSE/ST/12/2026-27"},
            {"id": "S-3", "office_code": "PY-PWD-KKL-01", "delivered_to": "SYN PWD Store, Karaikal 609602",
             "ref": "SYN-PWD/KKL/EE/31/2026-27"}]
    if tn_buyer:
        rows.append({"id": "S-4", "office_code": "TN-HLT-VPM-07", "delivered_to": PY_DEPOT,
                     "ref": "SYN-TNMSC/VPM/88/2026-27"})
    return deepcopy(rows)


TN_DIRECTORY = {"TN-HLT-VPM-07": {"office": "SYN District Health Stores, Viluppuram", "state": "TN"}}


def py_invitation(filing_city="Puducherry"):
    """B26.12 A UT invitation: header naming the department, bid instructions naming the filing office."""
    offices = {"Puducherry": ("SYN Office of the Executive Engineer, Puducherry 605001", "PY"),
               "Chennai": ("SYN Liaison Office, Egmore, Chennai 600008", "TN")}
    address, region = offices[filing_city]
    return {"ref": "SYN-PWD/BD/EE/27/2026-27",
            "header": "Government of Puducherry | SYN Public Works Department | SYN PWD Buildings Division, Puducherry",
            "header_code": "PY-PWD-PDY-01",
            "instructions": {"physical_submission_at": address, "filing_region": region,
                             "clause": "Hard copies of EMD and affidavits to be filed at the address below."},
            "worksite": "SYN Government Higher Secondary School, Puducherry"}


def py_offices(yanam_state_name=False):
    """B26.13 Karaikal, Mahe and Yanam office rows: directory code plus the full printed postal address."""
    yanam = "SYN PWD Sub Division, Yanam 533464"
    if yanam_state_name:
        yanam += ", near Kakinada, Andhra Pradesh"
    return deepcopy([
        {"code": "PY-PWD-KKL-01", "postal": "SYN PWD Division, Karaikal 609602 (Tamil Nadu border)"},
        {"code": "PY-PWD-MAH-01", "postal": "SYN PWD Sub Division, Mahe 673310, via Thalassery, Kerala"},
        {"code": "PY-PWD-YNM-01", "postal": yanam}])


def py_publications(district_delay_days=0):
    """B26.14 Publication events for one municipal bid on the municipal board and its district copy."""
    from datetime import datetime, timedelta
    shift = timedelta(days=district_delay_days)

    def at(text, delayed=False):
        moment = datetime.fromisoformat(text) + (shift if delayed else timedelta())
        return moment.isoformat(timespec="minutes")
    return [{"board": "municipal", "ref": "SYN-OMC/ENG/T-14/2026-27", "kind": "issue", "at": at("2026-11-02T10:00")},
            {"board": "municipal", "ref": "SYN-OMC/ENG/T-14/2026-27", "kind": "repost", "at": at("2026-11-09T10:00")},
            {"board": "district", "ref": "SYN-OMC / ENG / T-14 / 2026-27", "kind": "issue",
             "at": at("2026-11-03T16:30", True)},
            {"board": "district", "ref": "SYN-OMC/ENG/T-14/2026-27", "kind": "withdrawal",
             "at": at("2026-11-20T11:00", True)}]


def py_procurements(duplicate_division=None):
    """B26.15 Division-scoped procurements; `duplicate_division` repeats the tender number under another division."""
    rows = [{"division": "PWD-B1", "number": "12/2026-27/EE", "terms": {"closing": "2026-12-05", "emd": "50000"}},
            {"division": "PWD-B2", "number": "07/2026-27/EE", "terms": {"closing": "2026-12-08", "emd": "75000"}}]
    if duplicate_division:
        rows.append({"division": duplicate_division, "number": "12/2026-27/EE",
                     "terms": {"closing": "2026-12-10", "emd": "40000"}})
    return deepcopy(rows)


PY_AMENDMENT = {"id": "SYN-AMD-B1-12-1", "division": "PWD-B1", "number": "12/2026-27/EE",
                "changes": {"closing": "2026-12-12"}}


def py_group_inputs(mahe_postal_extra="", mahe_code="PY-PWD-MAH-01"):
    """B26-3 Mahe office, a Mahe purchase delivered via a Kerala town, and a Mahe invitation filed in Kerala."""
    offices = py_offices()
    offices[1]["postal"] += mahe_postal_extra
    offices[1]["code"] = mahe_code
    purchases = py_sample() + [{"id": "S-5", "office_code": mahe_code, "ref": "SYN-PWD/MAH/AE/06/2026-27",
                                "delivered_to": "SYN Transit Godown, Thalassery, Kerala 670101"}]
    invitation = {"ref": "SYN-PWD/MAH/AE/06/2026-27",
                  "header": "Government of Puducherry | SYN Public Works Department | SYN PWD Sub Division, Mahe",
                  "header_code": mahe_code,
                  "instructions": {"physical_submission_at": "SYN Camp Office, Thalassery, Kerala 670101",
                                   "filing_region": "KL", "clause": "Hard copies to be filed at the camp office."},
                  "worksite": "SYN Government Hospital, Mahe" + mahe_postal_extra}
    return {"offices": offices, "purchases": purchases, "invitation": invitation}


# ================================================================ group 4: Lakshadweep
LD_ISLANDS = ["Agatti", "Amini", "Andrott", "Bitra", "Chetlat", "Kadmat", "Kalpeni", "Kavaratti", "Kiltan", "Minicoy"]
LD_OFFICES = {
    "SYN Directorate of Port, Shipping and Aviation, Kavaratti": {"id": "SYN-LD-DPSA", "island": "Kavaratti"},
    "SYN Electricity Department, Kavaratti": {"id": "SYN-LD-ELEC", "island": "Kavaratti"},
    "SYN Directorate of Health Services, Kavaratti": {"id": "SYN-LD-DHS", "island": "Kavaratti"},
}
LD_MANDATES = [
    {"id": "MAND-01", "office": "SYN-LD-DPSA", "agent": "SYN Kochi Procurement Cell", "from": "2026-04-01",
     "to": "2027-03-31"},
    {"id": "MAND-02", "office": "SYN-LD-DPSA", "agent": "SYN Mangaluru Purchase Unit", "from": "2026-07-01",
     "to": "2027-06-30"}]


def ld_posting(agent="SYN Kochi Procurement Cell"):
    """B26.16 An island administration posting: dated imprint plus the mainland agent handling the purchase."""
    return {"ref": "SYN-DPSA/STR/19/2026-27", "route": LD_ADMIN + "/notices/dpsa-19",
            "imprint": "Published by SYN Directorate of Port, Shipping and Aviation, Kavaratti on 05.11.2026",
            "procurement_agent": agent}


def ld_delivery(depot_first=False):
    """B26.17 A delivery schedule as ordered legs plus the named final consignee."""
    legs = [{"from": "SYN Wharf, Kochi", "to": "SYN Jetty, Kavaratti", "mode": "vessel"}]
    if depot_first:
        legs.insert(0, {"from": "SYN Mainland Transit Depot, Kozhikode", "to": "SYN Wharf, Kochi", "mode": "road"})
    return {"ref": "SYN-DHS/MED/23/2026-27", "legs": legs,
            "consignee": {"name": "SYN Medical Officer, District Hospital, Kavaratti", "island": "Kavaratti",
                          "port": "SYN Jetty, Kavaratti"}}


def ld_power_order(carrier="MV SYN Coral, SYN Shipping Service"):
    """B26.18 A power-equipment requisition and its shipping schedule; only the carrier varies."""
    return {"requisition": {"ref": "SYN-ED/LKD/GEN/08/2026-27",
                            "indenting_department": "SYN Electricity Department, Kavaratti",
                            "item": "500 kVA diesel generating set", "destination": "Minicoy"},
            "shipping": {"ref": "SYN-SAIL/NOV/2026", "carrier": carrier, "port_of_loading": "SYN Wharf, Kochi",
                         "port_of_discharge": "SYN Jetty, Minicoy"}}


LD_COUNCILS = {"SYN Village Dweep Panchayat, Agatti": {"id": "SYN-LD-VDP-AGATTI", "islands": ["Agatti"]},
               "SYN Village Dweep Panchayat, Minicoy": {"id": "SYN-LD-VDP-MINICOY", "islands": ["Minicoy"]},
               "SYN District Panchayat, Lakshadweep": {"id": "SYN-LD-DP", "islands": LD_ISLANDS}}


def ld_district_page(second_council=False):
    """B26.19 A district board page hosting council notices; `second_council` adds Minicoy's notice."""
    notices = [{"id": "DN-1", "ref": "SYN-VDP-AGT/WK/03/2026-27", "signed_by": "SYN Village Dweep Panchayat, Agatti",
                "islands": ["Agatti"], "title": "Repair of community hall roof"}]
    if second_council:
        notices.append({"id": "DN-2", "ref": "SYN-VDP-MCY/WK/05/2026-27",
                        "signed_by": "SYN Village Dweep Panchayat, Minicoy", "islands": ["Minicoy"],
                        "title": "Desalination plant shed painting"})
    return {"page": LD_ADMIN + "/district/notices", "host": "SYN District Collectorate, Lakshadweep",
            "notices": notices}


def ld_timetable():
    """B26.20 Bid timetable and sailing schedule for one island supply."""
    return {"ref": "SYN-DPSA/STR/19/2026-27",
            "bid": {"submission_deadline": "2026-12-09T15:00", "opening": "2026-12-10T11:00"},
            "sailing": {"vessel": "MV SYN Coral", "departs": "2026-12-15T18:00", "port": "SYN Wharf, Kochi"}}


def ld_changes(sailing_days=3, extension=False):
    """B26.20 Corrigendum date changes, each tagged with the clause it occurs in."""
    from datetime import datetime, timedelta
    rows = [{"clause": "sailing-schedule", "field": "departs",
             "value": (datetime(2026, 12, 15, 18) + timedelta(days=sailing_days)).isoformat(timespec="minutes")}]
    if extension:
        rows += [{"clause": "bid-timetable", "field": "opening", "value": "2026-12-13T11:00",
                  "extension_notice": "SYN-DPSA/CORR-2/2026-27"},
                 {"clause": "bid-timetable", "field": "submission_deadline", "value": "2026-12-12T15:00",
                  "extension_notice": "SYN-DPSA/CORR-2/2026-27"}]
    return rows


# ================================================================ group 5: regional checks
RG_ALIASES = [
    {"id": "AL-TA-1", "source_text": "கன்னியாகுமரி மாவட்ட ஆட்சியர் அலுவலகம்", "candidate": "SYN-TN-KK-COLLECTORATE",
     "seen_on": TN_PORTAL + "/district/kanniyakumari/n-17"},
    {"id": "AL-ML-1", "source_text": "കന്യാകുമാരി ജില്ലാ കളക്ടറേറ്റ്", "candidate": "SYN-TN-KK-COLLECTORATE",
     "seen_on": KL_PORTAL + "/border-notices/n-17"},
    {"id": "AL-ML-2", "source_text": "തിരുവനന്തപുരം നഗരസഭ", "candidate": "SYN-KL-TVM-CORP",
     "seen_on": KL_PORTAL + "/corp/tvm/n-4"}]


def rg_confirmations(drop_cross_script=False):
    """B26.21 Issuing-office confirmations of alias identity; `drop_cross_script` removes the Malayalam-to-Tamil-office one."""
    rows = [{"alias": "AL-TA-1", "office": "SYN-TN-KK-COLLECTORATE", "evidence": "SYN office letter KK/ADM/2026/41"},
            {"alias": "AL-ML-1", "office": "SYN-TN-KK-COLLECTORATE", "evidence": "SYN office letter KK/ADM/2026/42"},
            {"alias": "AL-ML-2", "office": "SYN-KL-TVM-CORP", "evidence": "SYN office letter TVM/GEN/2026/9"}]
    return deepcopy([r for r in rows if not (drop_cross_script and r["alias"] == "AL-ML-1")])


RG_OFFICE_SCRIPT = {"SYN-TN-KK-COLLECTORATE": "TAMIL", "SYN-KL-TVM-CORP": "MALAYALAM"}


def rg_consignment(buyer_at_depot=False):
    """B26.22 One consignment with dispatch, consignee and buyer addresses; `buyer_at_depot` reuses the depot as buyer mail."""
    depot = "SYN Mainland Transit Depot, Beypore, Kozhikode 673015"
    return {"consignment": "CN-LD-0091", "ref": "SYN-DHS/MED/23/2026-27",
            "addresses": [{"role": "dispatch", "text": depot, "region": "KL"},
                          {"role": "consignee", "text": "SYN Medical Officer, District Hospital, Kavaratti 682555",
                           "region": "LD", "island": "Kavaratti"},
                          {"role": "buyer", "text": depot if buyer_at_depot else
                           "SYN Directorate of Health Services, Kavaratti 682555",
                           "region": "KL" if buyer_at_depot else "LD"}]}


def rg_mahe_site(kerala_waypoint=False):
    """B26.23 A Mahe worksite with access directions as ordered transit stops."""
    stops = ["SYN Bus Stand, Kozhikode", "SYN Junction, Mahe bridge"]
    if kerala_waypoint:
        stops.insert(1, "SYN Railway Station, Thalassery, Kerala")
    return {"ref": "SYN-PWD/MAH/AE/06/2026-27", "site": "SYN Government Hospital, Mahe", "district": "Mahe",
            "directions": stops}


def rg_financial_rows(deposit_blank=False):
    """B26.24 Two local notices' estimate and deposit cells as printed."""
    return deepcopy([
        {"ref": "SYN-GP-0745/WORKS/08/2026-27", "estimate": "", "deposit": "" if deposit_blank else "EMD waived"},
        {"ref": "SYN-MUN-KL09/ENG/22/2026-27", "estimate": "₹ 18,40,000", "deposit": "₹ 18,400"}])


RG_AT = "2026-12-01T00:00:00Z"
RG_ROUTES = {"TN-board": ("https://tn-tenders.invalid", "/list/", "/docs/", "SYN TN board owner"),
             "KL-lsg": ("https://kl-lsg-board.invalid", "/list/", "/docs/", "SYN KL local board owner")}


def rg_terms(withdraw_reuse=None):
    """B26.25 Dated synthetic terms per origin: listing metadata/link and attachment retrieve/derivative grants."""
    snaps = []
    for rid, (origin, listing, docs, owner) in sorted(RG_ROUTES.items()):
        rules = []
        for cls, path, actions in (("listing", listing, ("metadata", "link")),
                                   ("attachment", docs, ("retrieve", "derivative"))):
            for action in actions:
                rule = {"id": "%s-%s-%s" % (rid.lower(), cls, action), "action": action, "path": path, "owner": owner,
                        "class": cls, "effect": "allow", "start": "2026-10-01T00:00:00Z", "end": "2027-04-01T00:00:00Z"}
                if rid == withdraw_reuse and cls == "attachment" and action == "derivative":
                    rule["withdrawn_at"] = "2026-11-20T00:00:00Z"
                rules.append(rule)
        snaps.append({"id": "terms-" + rid.lower(), "origin": origin, "url": origin + "/terms",
                      "observed_at": "2026-10-01T00:00:00Z", "evidence": "synthetic terms page", "rules": rules,
                      "robots": {"url": origin + "/robots.txt", "disallow": ["/admin/"]}})
    return snaps


def rg_resources():
    """B26.25 One public listing and one attachment per route."""
    out = []
    for rid, (origin, listing, docs, owner) in sorted(RG_ROUTES.items()):
        out.append({"route": rid, "type": "listing", "resource": {"id": rid + "-listing", "url": origin + listing + "active",
                                                                    "owner": owner, "class": "listing", "public": True}})
        out.append({"route": rid, "type": "attachment", "resource": {"id": rid + "-doc", "url": origin + docs + "nit-17.pdf",
                                                                       "owner": owner, "class": "attachment",
                                                                       "public": True}})
    return deepcopy(out)


# ================================================================ exit
EXIT_AT = "2026-12-01T00:00:00Z"
_EXIT_ROUTES = {"TN": ("state", TN_PORTAL, "/org/", "water-board", "SYN TN portal owner"),
                "KL": ("state", KL_LSG, "/gp/", "gp-0712", "SYN KL local board owner"),
                "PY": ("ut", PY_PORTAL, "/pwd/", "buildings", "SYN PY portal owner"),
                "LD": ("ut", LD_ADMIN, "/notices/", "dpsa-19", "SYN LD administration owner")}


def exit_terms(withdraw=()):
    """B26-exit Dated synthetic terms per origin allowing link and metadata on the listing path."""
    snaps = []
    for area, (_, origin, path, _, owner) in sorted(_EXIT_ROUTES.items()):
        rules = [{"id": "%s-%s" % (area.lower(), action), "action": action, "path": path, "owner": owner,
                  "class": "listing", "effect": "allow", "start": "2026-10-01T00:00:00Z", "end": "2027-04-01T00:00:00Z"}
                 for action in ("link", "metadata")]
        for rule in rules:
            if (area, rule["action"]) in withdraw:
                rule["withdrawn_at"] = "2026-11-25T00:00:00Z"
        snaps.append({"id": "terms-" + area.lower(), "origin": origin, "url": origin + "/terms",
                      "observed_at": "2026-10-01T00:00:00Z", "evidence": "synthetic terms page", "rules": rules})
    return snaps


def exit_routes():
    """B26-exit One public issuer route per jurisdiction."""
    return [{"jurisdiction": area, "kind": kind,
             "resource": {"id": "route-" + area.lower(), "url": origin + path + leaf, "owner": owner,
                          "class": "listing", "public": True}}
            for area, (kind, origin, path, leaf, owner) in sorted(_EXIT_ROUTES.items())]


EXIT_EN_POSTING = {"ref": "SYN-GP-0712/WORKS/31/2026-27", "closing": "14/12/2026 15:00"}


def exit_fixture(withdraw=(), en_closing="14/12/2026 15:00", drop_mahe_district=False):
    """B26-exit Everything the offline exit needs, built from the group fixtures."""
    site = rg_mahe_site(kerala_waypoint=True)
    if drop_mahe_district:
        site["district"] = ""
    return {"routes": exit_routes(), "terms": exit_terms(withdraw), "at": EXIT_AT,
            "tn": {"observations": tn_observations(), "roster": tn_roster(second_enterprise=True)},
            "kl": {"notice": kl_local_works(), "register": KL_PANCHAYATS},
            "py": {"invitation": py_invitation("Chennai"), "offices": py_offices(yanam_state_name=True),
                   "directory": PY_DIRECTORY, "districts": PY_DISTRICTS, "mahe_site": site},
            "ld": {"posting": ld_posting(), "offices": LD_OFFICES, "mandates": LD_MANDATES,
                   "delivery": ld_delivery(depot_first=True), "islands": LD_ISLANDS,
                   "consignment": rg_consignment(buyer_at_depot=True)},
            "language": {"ml_original": KL_ML_ORIGINAL, "ml_revisions": kl_ml_revisions(),
                         "en_posting": dict(EXIT_EN_POSTING, closing=en_closing)}}


def rg_closing_rows(blank_closing=False, sailing="15/12/2026 18:00"):
    """B26-5 Island supply notices' closing and sailing cells; `blank_closing` empties the first closing cell."""
    return deepcopy([
        {"ref": "SYN-DPSA/STR/19/2026-27", "closing": "" if blank_closing else "09/12/2026 15:00", "sailing": sailing},
        {"ref": "SYN-DHS/MED/23/2026-27", "closing": "11/12/2026 3:00 PM", "sailing": "20/12/2026 18:00"}])
