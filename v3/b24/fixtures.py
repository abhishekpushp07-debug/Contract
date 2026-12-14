"""B24 synthetic fixtures. Every value is invented; references only mimic the shape of real notices."""
from copy import deepcopy

SYNTHETIC = True
WINDOW = {"id": "AW-B24-2026-11", "start": "2026-11-01", "end": "2026-11-30"}
JH_PORTAL = "https://jh-tenders.invalid"
OD_PORTAL = "https://od-tenders.invalid"
WB_LEGACY = "https://wb-legacy.invalid"
WB_EPROC = "https://wb-eproc.invalid"
AN_LEGACY = "https://an-admin-old.invalid"
AN_PORTAL = "https://an-tenders.invalid"

# ================================================================ group 1: Jharkhand
RCD = "SYN-JH-RCD-RANCHI"
DWSD = "SYN-JH-DWSD-DHANBAD"
NIT12 = "SYN-RCD/RNC/NIT-12/2026-27"
NIT13 = "SYN-RCD/RNC/NIT-13/2026-27"
DW07 = "SYN-DWSD/DHN/07/2026-27"


def jh_queries():
    """B24.01 Two successful dated office queries and one failed query (synthetic)."""
    return deepcopy([
        {"office_id": RCD, "start": "2026-11-01", "end": "2026-11-30", "outcome": "rows",
         "matched": [NIT12, NIT13], "route": JH_PORTAL + "/office/rcd-ranchi", "window": WINDOW["id"],
         "observed_at": "2026-12-02T05:10:00Z"},
        {"office_id": DWSD, "start": "2026-11-01", "end": "2026-11-15", "outcome": "rows",
         "matched": [DW07], "route": JH_PORTAL + "/office/dwsd-dhanbad", "window": WINDOW["id"],
         "observed_at": "2026-12-02T05:20:00Z"},
        {"office_id": "SYN-JH-BCD-DUMKA", "start": "2026-11-01", "end": "2026-11-30", "outcome": "access-error",
         "matched": [], "route": JH_PORTAL + "/office/bcd-dumka", "window": WINDOW["id"],
         "observed_at": "2026-12-02T05:30:00Z"}])


def jh_claims(extend=False):
    """B24.01 Listing claims; `extend` stretches the RCD claim a month past its query end."""
    return [{"office_id": RCD, "ref": NIT12, "start": "2026-11-01", "end": "2026-12-31" if extend else "2026-11-30"},
            {"office_id": DWSD, "ref": DW07, "start": "2026-11-01", "end": "2026-11-15"}]


def jh_construction(postal_district="Ranchi", drop_row2_district=False):
    """B24.02 A construction invitation: works schedule by district and a signing division's postal block."""
    doc = {"ref": NIT12,
           "schedule": [{"item": "Strengthening of rural road km 0-6", "district": "Khunti", "block": "Murhu"},
                        {"item": "Culvert repair at chainage 3.2", "district": "Gumla", "block": "Basia"}],
           "signature": {"division": "SYN Road Division, Ranchi",
                         "postal_address": "SYN Works Bhawan, %s 834001" % postal_district,
                         "postal_district": postal_district}}
    if drop_row2_district:
        doc["schedule"][1]["district"] = ""
    return doc


JH_PARENTS = {
    "SYN-JH-MINES-DEPT": {"controller": "state:JH"},
    "SYN-JH-RDD": {"controller": "state:JH"},
    "SYN-JH-MINCORP-HQ": {"parent_id": "SYN-JH-MINES-DEPT"},
    "SYN-COAL-HOLDING": {"controller": "central:coal-ministry"},
    "SYN-COALSUB": {"parent_id": "SYN-COAL-HOLDING"},
}


def jh_candidates(coal_branch=False):
    """B24.03 Mineral and rural bodies seen in Jharkhand; `coal_branch` adds a central coal subsidiary's local area."""
    rows = [{"id": "SYN-JH-MINCORP", "sector": "mineral", "address_state": "JH", "parent_id": "SYN-JH-MINCORP-HQ"},
            {"id": "SYN-JH-DMF-RANCHI", "sector": "mineral", "address_state": "JH", "parent_id": "SYN-JH-MINES-DEPT"},
            {"id": "SYN-JH-RURAL-SOC", "sector": "rural", "address_state": "JH", "parent_id": "SYN-JH-RDD"},
            {"id": "SYN-JH-NEWBODY", "sector": "rural", "address_state": "JH", "parent_id": "SYN-JH-UNKNOWN"}]
    if coal_branch:
        rows.append({"id": "SYN-COALSUB-RANCHI-AREA", "sector": "mineral", "address_state": "JH",
                     "parent_id": "SYN-COALSUB"})
    return deepcopy(rows)


def jh_register(archive_find=False):
    """B24.04 District register sample; `archive_find` adds a prior-quarter notice found in this month's archive."""
    rows = [{"ref": "SYN-DC-RNC/45/2026", "district": "Ranchi", "published_on": "2026-10-14",
             "discovered_on": "2026-10-15", "source": "list"},
            {"ref": "SYN-DC-RNC/51/2026", "district": "Ranchi", "published_on": "2026-11-20",
             "discovered_on": "2026-11-21", "source": "list"},
            {"ref": "SYN-DC-DHN/19/2026", "district": "Dhanbad", "published_on": "2026-12-03",
             "discovered_on": "2026-12-04", "source": "list"},
            {"ref": "SYN-DC-DHN/19/2026", "district": "Dhanbad", "published_on": "2026-12-03",
             "discovered_on": "2026-12-09", "source": "archive"},
            {"ref": "SYN-DC-DHN/11/2026", "district": "Dhanbad", "published_on": "2026-07-09",
             "discovered_on": "2026-07-10", "source": "list"}]
    if archive_find:
        rows.append({"ref": "SYN-DC-PLM/08/2026", "district": "Palamu", "published_on": "2026-08-22",
                     "discovered_on": "2026-12-09", "source": "archive"})
    return deepcopy(rows)


JH_CHANGES = [
    {"id": "SYN-JH-CHG-RCD-1", "original": NIT12, "url": JH_PORTAL + "/changes/rcd-nit-12-c1"},
    {"id": "SYN-JH-CHG-DWSD-1", "original": DW07, "url": JH_PORTAL + "/changes/dwsd-07-c1"}]


def jh_listing():
    """B24.05 A listing page with working invitation links for both originals."""
    return {"route": JH_PORTAL + "/tenders/active", "observed_at": "2026-12-02T06:00:00Z",
            "rows": [{"ref": NIT12, "link_status": 200}, {"ref": DW07, "link_status": 200}]}


def jh_change_responses(returns_original=False):
    """B24.05 Saved responses for the two change links; `returns_original` serves the RCD invitation instead."""
    rcd = ({"kind": "invitation", "ref": NIT12} if returns_original else
           {"kind": "change", "ref": NIT12 + "-CORR-1", "cites": NIT12, "number": 1, "issued_on": "2026-11-18"})
    return {"SYN-JH-CHG-RCD-1": {"status": 200, "observed_at": "2026-12-02T06:10:00Z", "page": rcd},
            "SYN-JH-CHG-DWSD-1": {"status": 200, "observed_at": "2026-12-02T06:12:00Z",
                                  "page": {"kind": "change", "ref": DW07 + "-CORR-1", "cites": DW07, "number": 1,
                                           "issued_on": "2026-11-09"}}}


def jh_group_notices(coal_branch=True):
    """B24-1 Notices by a state mineral body and by a coal subsidiary's Ranchi area office (both signed in Ranchi)."""
    rows = [{"buyer_id": "SYN-JH-MINCORP",
             "document": {"ref": "SYN-JSMC/RNC/04/2026-27",
                          "schedule": [{"item": "Haul road repair", "district": "Ramgarh"}],
                          "signature": {"division": "SYN mineral corporation works cell",
                                        "postal_address": "SYN Mineral Bhawan, Ranchi", "postal_district": "Ranchi"}},
             "register_entry": {"ref": "SYN-JSMC/RNC/04/2026-27", "district": "Ramgarh",
                                "published_on": "2026-11-06", "discovered_on": "2026-11-07", "source": "list"}}]
    if coal_branch:
        rows.append({"buyer_id": "SYN-COALSUB-RANCHI-AREA",
                     "document": {"ref": "SYN-COALSUB/RNC-AREA/31/2026-27",
                                  "schedule": [{"item": "Conveyor belt overhaul", "district": "Ramgarh"}],
                                  "signature": {"division": "SYN coal subsidiary Ranchi area",
                                                "postal_address": "SYN Coal House, Ranchi",
                                                "postal_district": "Ranchi"}},
                     "register_entry": {"ref": "SYN-COALSUB/RNC-AREA/31/2026-27", "district": "Ramgarh",
                                        "published_on": "2026-11-12", "discovered_on": "2026-11-13",
                                        "source": "list"}})
    return deepcopy(rows)


# ================================================================ group 2: Odisha
WRD14 = "SYN-WRD-OD/14/2026-27"


def od_samples():
    """B24.06 Department reference sets frozen before any portal comparison."""
    return {"SYN-OD-WRD": [WRD14, "SYN-WRD-OD/15/2026-27"],
            "SYN-OD-HUDD": ["SYN-HUDD-OD/22/2026-27", "SYN-HUDD-OD/23/2026-27"]}


def od_portal(replace_sampled=False):
    """B24.06 Odisha portal records; `replace_sampled` swaps WRD/14 for a newer HUDD bid that nobody sampled."""
    rows = [{"ref": WRD14, "dept": "SYN-OD-WRD", "published_on": "2026-11-04"},
            {"ref": "SYN-WRD-OD/15/2026-27", "dept": "SYN-OD-WRD", "published_on": "2026-11-06"},
            {"ref": "SYN-HUDD-OD/22/2026-27", "dept": "SYN-OD-HUDD", "published_on": "2026-11-08"},
            {"ref": "SYN-HUDD-OD/23/2026-27", "dept": "SYN-OD-HUDD", "published_on": "2026-11-12"},
            {"ref": "SYN-WRD-OD/09/2026-27", "dept": "SYN-OD-WRD", "published_on": "2026-10-20"}]
    if replace_sampled:
        rows[0] = {"ref": "SYN-HUDD-OD/31/2026-27", "dept": "SYN-OD-HUDD", "published_on": "2026-11-28"}
    return deepcopy(rows)


def od_water(town="Cuttack", drop_locality=False):
    """B24.07 A rural water supply invitation with locality, quantity and unit per row and an engineer contact."""
    doc = {"ref": "SYN-RWSS-CTC/09/2026-27", "scheme": "SYN piped water supply scheme",
           "schedule": [{"item": "HDPE pipe 110 mm supply and laying", "locality": "Banki (Cuttack)",
                         "qty": "4,850", "unit": "Rmt"},
                        {"item": "Elevated service reservoir 150 KL", "locality": "Baramba (Cuttack)",
                         "qty": "୧", "unit": "No"}],
           "contact": {"office": "SYN Executive Engineer, RWSS Division", "town": town}}
    if drop_locality:
        doc["schedule"][1]["locality"] = ""
    return doc


OD_REGISTRY = {
    "SYN-OD-MINCORP": {"kind": "state-mining-corporation", "supervising": "SYN-OD-STEEL-MINES-DEPT"},
    "SYN-OD-INDCORP": {"kind": "state-industrial-corporation", "supervising": "SYN-OD-INDUSTRIES-DEPT"},
    "SYN-OD-STEEL-MINES-DEPT": {"kind": "state-department"},
    "SYN-OD-INDUSTRIES-DEPT": {"kind": "state-department"},
}


def od_equipment(countersigned=False):
    """B24.08 Two equipment invitations; `countersigned` adds a supervising department countersignature to the first."""
    mining = {"ref": "SYN-OMC/PUR/EQ/22/2026-27", "category": "industrial equipment: two hydraulic excavators",
              "signatures": [{"org_id": "SYN-OD-MINCORP", "role": "issuer", "title": "General Manager (Procurement)"}]}
    if countersigned:
        mining["signatures"].append({"org_id": "SYN-OD-STEEL-MINES-DEPT", "role": "countersign",
                                     "title": "Joint Secretary"})
    industrial = {"ref": "SYN-IDCO/EQ/05/2026-27", "category": "industrial equipment: weighbridge",
                  "signatures": [{"org_id": "SYN-OD-INDCORP", "role": "issuer", "title": "Chief General Manager"}]}
    return deepcopy([mining, industrial])


OD_SIGNATORIES = {"SYN-OD-CMC-ENGG": "SYN-OD-CUTTACK-MC", "SYN-OD-DC-CUTTACK": "SYN-OD-CUTTACK-DISTRICT"}


def od_board_posts(short_title=False):
    """B24.09 A municipal notice, its district-board copy, an older same-number notice and a district notice."""
    return deepcopy([
        {"board": "municipal", "url": "https://cmc-od.invalid/notices/2026/112", "ref": "SYN-CMC/ENGG/112",
         "issue_year": 2026, "signatory_office": "SYN-OD-CMC-ENGG", "title": "SYN Cuttack Municipal Corporation"},
        {"board": "district", "url": "https://cuttack-od.invalid/tenders/8812", "ref": "SYN-CMC/ENGG/112",
         "issue_year": 2026, "signatory_office": "SYN-OD-CMC-ENGG",
         "title": "SYN CMC" if short_title else "SYN Cuttack Municipal Corporation"},
        {"board": "district", "url": "https://cuttack-od.invalid/tenders/7311", "ref": "SYN-CMC/ENGG/112",
         "issue_year": 2025, "signatory_office": "SYN-OD-CMC-ENGG", "title": "SYN Cuttack Municipal Corporation"},
        {"board": "district", "url": "https://cuttack-od.invalid/tenders/8820", "ref": "SYN-DC-CTC/GEN/41",
         "issue_year": 2026, "signatory_office": "SYN-OD-DC-CUTTACK", "title": "SYN Collectorate Cuttack"}])


OD_LISTING_1 = {"id": "OD-L1", "ref": "SYN-RWSS-CTC/09/2026-27", "observed_on": "2026-11-10",
                "fields": {"effective_date": "2026-12-01", "closing_date": "2026-12-20"}}
OD_LISTING_2 = {"id": "OD-L2", "ref": "SYN-RWSS-CTC/09/2026-27", "observed_on": "2026-11-25",
                "fields": {"effective_date": "2026-12-01", "closing_date": "2026-12-20"}}


def od_annexure(page=2):
    """B24.10 An Odia annexure whose dated clause moves the effective date (digits in Odia script)."""
    return {"id": "SYN-OD-ANNEX-A1", "language": "or", "field": "effective_date", "clause_date": "୧୫.୧୨.୨୦୨୬",
            "issued_on": "୨୦.୧୧.୨୦୨୬", "page": page}


# ================================================================ group 3: West Bengal
WB_ORDER = {"id": "SYN-WB-MIGRATION-ORDER-17", "dated": "2026-10-15", "from": WB_LEGACY, "to": WB_EPROC,
            "authorities": {"SYN-WB-DEVAUTH": "2026-11-01", "SYN-WB-PWD": "2026-11-15"}}


def wb_current_hosts(extra_agency=False):
    """B24.11 Hosts each authority used before the order; `extra_agency` adds an agency the order does not name."""
    rows = {"SYN-WB-DEVAUTH": WB_LEGACY, "SYN-WB-PWD": WB_LEGACY, "SYN-WB-CITYCORP": WB_EPROC}
    if extra_agency:
        rows["SYN-WB-FISHERIES"] = WB_LEGACY
    return rows


def wb_host_notices(extra_agency=False):
    """B24.11 Dated notices on the two systems; `extra_agency` adds the unnamed agency's post-cutover notices."""
    rows = [{"id": "WB-N1", "authority": "SYN-WB-DEVAUTH", "dated": "2026-10-20", "url": WB_LEGACY + "/n/101"},
            {"id": "WB-N2", "authority": "SYN-WB-DEVAUTH", "dated": "2026-11-05", "url": WB_EPROC + "/n/201"},
            {"id": "WB-N3", "authority": "SYN-WB-PWD", "dated": "2026-11-10", "url": WB_LEGACY + "/n/102"},
            {"id": "WB-N4", "authority": "SYN-WB-PWD", "dated": "2026-11-20", "url": WB_EPROC + "/n/202"},
            {"id": "WB-N5", "authority": "SYN-WB-PWD", "dated": "2026-11-22", "url": WB_LEGACY + "/n/103"},
            {"id": "WB-N6", "authority": "SYN-WB-CITYCORP", "dated": "2026-11-03", "url": WB_EPROC + "/n/203"}]
    if extra_agency:
        rows += [{"id": "WB-N7", "authority": "SYN-WB-FISHERIES", "dated": "2026-11-25", "url": WB_LEGACY + "/n/104"},
                 {"id": "WB-N8", "authority": "SYN-WB-FISHERIES", "dated": "2026-11-26", "url": WB_EPROC + "/n/204"}]
    return deepcopy(rows)


PWD14 = "SYN-PWD/WB/NIT-14/2026-27"


def wb_captures(renumber=False):
    """B24.12 One signed PWD invitation captured on both systems; `renumber` gives it another number on the second."""
    return deepcopy([
        {"dept": "SYN-WB-PWD", "printed_ref": PWD14, "signed_digest": "sha256:syn-signed-pwd-14",
         "url": WB_LEGACY + "/n/102", "host_record_id": "WBL-2026-004410"},
        {"dept": "SYN-WB-PWD", "printed_ref": "SYN-PWD/WB/NIT-14 / 2026-27", "signed_digest": "sha256:syn-signed-pwd-14",
         "url": WB_EPROC + "/n/202", "host_record_id": "2026_WBPWD_884977_1" if renumber else "2026_WBPWD_884410_1"}])


def wb_captures_other():
    """B24.12 A sibling PWD invitation with its own printed reference."""
    return [{"dept": "SYN-WB-PWD", "printed_ref": "SYN-PWD/WB/NIT-15/2026-27", "signed_digest": "sha256:syn-signed-pwd-15",
             "url": WB_EPROC + "/n/205", "host_record_id": "2026_WBPWD_884411_1"}]


WB_OFFICES = {"SYN-WB-GP-KHARIBARI": "gram-panchayat", "SYN-WB-IWD-DIV-MALDA": "irrigation-division"}


def wb_irrigation(prefixed=False, unsigned=False):
    """B24.13 A local-body irrigation invitation and an irrigation division's own invitation."""
    title = "Re-excavation of village tank at Kharibari"
    local = {"ref": "SYN-GP-KHB/NIT-03/2026-27",
             "title": ("SYN Minor Irrigation Programme: " + title) if prefixed else title,
             "scheme": {"name": "SYN Minor Irrigation Programme", "sponsor": "SYN-WB-IWD"},
             "signatory": None if unsigned else {"office_id": "SYN-WB-GP-KHARIBARI", "title": "Pradhan"}}
    division = {"ref": "SYN-IWD/MLD/NIT-08/2026-27", "title": "Desilting of canal reach 4",
                "scheme": {"name": "SYN Minor Irrigation Programme", "sponsor": "SYN-WB-IWD"},
                "signatory": {"office_id": "SYN-WB-IWD-DIV-MALDA", "title": "Executive Engineer"}}
    return deepcopy([local, division])


def wb_signed(same_title=False):
    """B24.14 Signed notices of a development authority and a city corporation with the same full ID."""
    return [{"id": "WB-S-DA", "org_id": "SYN-WB-DEVAUTH", "ref": "NIT/ENG/21/2026-27",
             "title": "Construction of market complex" if same_title else "Construction of community market, sector 3"},
            {"id": "WB-S-CC", "org_id": "SYN-WB-CITYCORP", "ref": "NIT/ENG/21/2026-27",
             "title": "Construction of market complex" if same_title else "Construction of municipal market, ward 7"}]


def wb_copies(same_title=False):
    """B24.14 District-board copies of both signed notices plus an unrelated copy."""
    return [{"id": "WB-C1", "board": "district", "org_id": "SYN-WB-DEVAUTH", "ref": "NIT/ENG/21/2026-27",
             "title": "Construction of market complex" if same_title else "Construction of community market, sector 3"},
            {"id": "WB-C2", "board": "district", "org_id": "SYN-WB-CITYCORP", "ref": "NIT/ENG/21/2026-27",
             "title": "Construction of market complex" if same_title else "Construction of municipal market, ward 7"},
            {"id": "WB-C3", "board": "district", "org_id": "SYN-WB-ZP", "ref": "NIT/ENG/21/2026-27",
             "title": "Construction of market complex"}]


def wb_language_files(late_upload=False):
    """B24.15 Bengali and English copies of amendment 1 and a Bengali-only amendment 2."""
    return [{"lang": "bn", "file": "pwd14-corr1-bn.pdf", "original": PWD14, "amendment_no": "১",
             "issued_on": "১৮/১১/২০২৬", "uploaded_at": "2026-11-18T10:30:00Z"},
            {"lang": "en", "file": "pwd14-corr1-en.pdf", "original": PWD14, "amendment_no": "1",
             "issued_on": "18/11/2026", "uploaded_at": "2026-11-19T09:00:00Z" if late_upload else "2026-11-18T11:00:00Z"},
            {"lang": "bn", "file": "pwd14-corr2-bn.pdf", "original": PWD14, "amendment_no": "২",
             "issued_on": "২৬/১১/২০২৬", "uploaded_at": "2026-11-26T08:00:00Z"}]


# ================================================================ group 4: Andaman and Nicobar Islands
APWD33 = "SYN-APWD/SVP/NIT-33/2026-27"


def an_admin_trace(login=False):
    """B24.16 A legacy UT tender link redirected to the new host; `login` ends the redirect on a login screen."""
    final = ({"url": AN_PORTAL + "/login", "status": 200, "content_type": "text/html",
              "body": "Please log in to continue"} if login else
             {"url": AN_PORTAL + "/tenders/active", "status": 200, "content_type": "text/html",
              "body": "Active tenders", "rows": [{"ref": APWD33, "published_on": "2026-11-12", "area": "AN"},
                                                 {"ref": "SYN-APWD/SVP/NIT-34/2026-27", "published_on": "2026-11-14",
                                                  "area": "AN"}]})
    return {"route": "an-admin-tenders", "hops": [{"url": AN_LEGACY + "/tenders.html", "status": 301},
                                                  {"url": AN_PORTAL + "/tenders", "status": 302}, final]}


def an_district_trace():
    """B24.16 The South Andaman district board, reached directly with a dated UT result."""
    return {"route": "an-district-board", "hops": [
        {"url": "https://southandaman-an.invalid/notices", "status": 200, "content_type": "text/html",
         "body": "District notices", "rows": [{"ref": "SYN-DC-SA/GEN/05/2026-27", "published_on": "2026-11-09",
                                               "area": "AN"}]}]}


def an_supply_table(depot_first=False):
    """B24.17 An island supply schedule; `depot_first` moves the mainland dispatch column to the front."""
    header = ["Consignment No", "Deliver to", "Island", "Ship from"]
    rows = [["CN-1", "SYN Medical Store, Sri Vijaya Puram", "South Andaman", "SYN Depot, Chennai"],
            ["CN-2", "SYN Sub-divisional Store, Car Nicobar", "Car Nicobar", "SYN Depot, Kolkata"]]
    if depot_first:
        header = header[3:] + header[:3]
        rows = [r[3:] + r[:3] for r in rows]
    return {"id": "SYN-AN-SUPPLY-07-SCHEDULE", "ref": "SYN-AN-HS/SUP/07/2026-27", "header": header, "rows": rows}


AN_DIVISIONS = {"SYN-APWD-HARBOUR-DIV": "works-division"}


def an_port_captures(shipping_copy=False):
    """B24.18 A signed port repair bid on the works route; `shipping_copy` adds the shipping department's republication."""
    rows = [{"route": "apwd-works", "url": AN_PORTAL + "/works/harbour-12", "ref": "SYN-APWD/HD/NIT-12/2026-27",
             "masthead": "SYN Andaman Public Works Department",
             "signature": {"division_id": "SYN-APWD-HARBOUR-DIV", "title": "Executive Engineer"}}]
    if shipping_copy:
        rows.append({"route": "shipping-dept", "url": "https://shipping-an.invalid/notices/harbour-12",
                     "ref": "SYN-APWD/HD/NIT-12/2026-27", "masthead": "SYN Directorate of Shipping Services",
                     "signature": {"division_id": "SYN-APWD-HARBOUR-DIV", "title": "Executive Engineer"}})
    return deepcopy(rows)


AN_CIVIC = [{"ref": "SYN-SVPMC/ENGG/17/2026-27", "issuer": "SYN-AN-SVP-MC",
             "url": "https://svpmc-an.invalid/tenders/17"}]


def an_district_board(generic_heading=False):
    """B24.19 District board posts: a repeat of the civic bid and the district's own bid."""
    return deepcopy([
        {"url": "https://southandaman-an.invalid/notices/9001", "ref": "SYN-SVPMC/ENGG/17/2026-27",
         "issuer": "SYN-AN-DC-SOUTH", "heading": "District Tenders" if generic_heading else "Municipal Council notices"},
        {"url": "https://southandaman-an.invalid/notices/9002", "ref": "SYN-DC-SA/GEN/05/2026-27",
         "issuer": "SYN-AN-DC-SOUTH", "heading": "District Tenders"}])


AN_SCHEDULE = {"id": "SYN-AN-SUPPLY-07", "ref": "SYN-AN-HS/SUP/07/2026-27", "deadline": "2026-12-22T15:00+05:30",
               "rows": [{"consignment": "CN-1", "island": "South Andaman", "from": "2027-01-05", "to": "2027-01-20"},
                        {"consignment": "CN-2", "island": "Car Nicobar", "from": "2027-01-10", "to": "2027-01-31"}]}


def an_revision(extend_second=False):
    """B24.20 A revised delivery schedule; `extend_second` moves only CN-2's window end by fifteen days."""
    return {"id": "SYN-AN-SUPPLY-07-REV1", "deadline": AN_SCHEDULE["deadline"],
            "rows": [{"consignment": "CN-1", "island": "South Andaman", "from": "2027-01-05", "to": "2027-01-20"},
                     {"consignment": "CN-2", "island": "Car Nicobar", "from": "2027-01-10",
                      "to": "2027-02-15" if extend_second else "2027-01-31"}]}


AN_MAINLAND_OFFICE = {"name": "SYN Andaman health services liaison office", "city": "Kolkata", "mainland": True}


# ================================================================ group 5: regional checks
def rg_local_refs(odia_last_digit="୭"):
    """B24.21 Local register references in Odia and Bengali digits; the Odia one ends in `odia_last_digit`."""
    return [{"id": "L-OD-1", "channel": "od-portal", "ref": "SYN-OD-WRD/2026-27/୧୪" + odia_last_digit,
             "page": "od-register-p3-line4"},
            {"id": "L-OD-2", "channel": "od-portal", "ref": "SYN-OD-WRD/2026-27/୨୦୩", "page": "od-register-p3-line9"},
            {"id": "L-BN-1", "channel": "wb-eproc", "ref": "SYN-WB-PWD/2026-27/১৪", "page": "wb-register-p1-line2"}]


RG_FEED = [{"ref": "SYN-OD-WRD/2026-27/147"}, {"ref": "SYN-WB-PWD/2026-27/14"}, {"ref": "SYN-JH-RCD/2026-27/12"}]

RG_ENTITIES = {"SYN-OD-INDCORP": {"kind": "state-enterprise", "address": "SYN Industry Bhawan, Bhubaneswar"},
               "SYN-OD-INDUSTRIES-DEPT": {"kind": "department", "address": "SYN Secretariat, Bhubaneswar"},
               "SYN-OD-MINCORP": {"kind": "state-enterprise", "address": "SYN Mining House, Bhubaneswar"}}
RG_OWNERSHIP = {"SYN-OD-INDCORP": "SYN-OD-INDUSTRIES-DEPT"}


def rg_entities(same_address=False):
    """B24.22 Signing entities; `same_address` gives the enterprise its parent department's office address."""
    rows = deepcopy(RG_ENTITIES)
    if same_address:
        rows["SYN-OD-INDCORP"]["address"] = rows["SYN-OD-INDUSTRIES-DEPT"]["address"]
    return rows


RG_CONTRACTS = [{"contract_id": "C-101", "signer_id": "SYN-OD-INDCORP"},
                {"contract_id": "C-102", "signer_id": "SYN-OD-INDCORP"},
                {"contract_id": "C-102", "signer_id": "SYN-OD-INDCORP"},
                {"contract_id": "C-103", "signer_id": "SYN-OD-INDCORP"},
                {"contract_id": "C-201", "signer_id": "SYN-OD-INDUSTRIES-DEPT"},
                {"contract_id": "C-202", "signer_id": "SYN-OD-INDUSTRIES-DEPT"},
                {"contract_id": "C-301", "signer_id": "SYN-OD-MINCORP"},
                {"contract_id": "C-999", "signer_id": None}]

AN_ISLANDS = {"South Andaman", "Little Andaman", "Car Nicobar", "Great Nicobar"}


def rg_island_notices(drop_destination=False):
    """B24.23 Two island supply notices billed on the mainland; `drop_destination` deletes the first one's delivery clause."""
    first = {"ref": "SYN-AN-HS/SUP/09/2026-27",
             "clauses": {"delivery": {"place": "SYN PHC, Hut Bay", "island": "Little Andaman"}},
             "invoice": {"bill_to": "SYN accounts office", "city": "Kolkata", "state": "WB"}}
    if drop_destination:
        first["clauses"] = {}
    second = {"ref": "SYN-AN-HS/SUP/10/2026-27",
              "clauses": {"consignee": {"place": "SYN store, Car Nicobar", "island": "Car Nicobar"}},
              "invoice": {"bill_to": "SYN accounts office", "city": "Chennai", "state": "TN"}}
    return deepcopy([first, second])


RG_SCOPE = {"jurisdictions": {"JH", "OD", "WB", "AN"}, "kinds": {"tender", "invitation"},
            "competitive_terms": {"open-competitive"}}


def rg_announcements(ineligible_swap=False):
    """B24.24 Local announcements; `ineligible_swap` replaces the withheld invitation by an ineligible auction notice."""
    rows = [{"id": "LA-1", "channel": "od-municipal-board", "jurisdiction": "OD", "kind": "tender",
             "issued_on": "2026-11-10", "terms": "open-competitive", "ref": "SYN-CMC/ENGG/112", "page": "od-mb-p1"},
            {"id": "LA-2", "channel": "wb-district-board", "jurisdiction": "WB", "kind": "invitation",
             "issued_on": "2026-11-16", "terms": "open-competitive", "ref": "SYN-WB-ZP/NIT-09/2026-27",
             "page": "wb-db-p2"},
            {"id": "LA-3", "channel": "jh-district-board", "jurisdiction": "JH", "kind": "invitation",
             "issued_on": "2026-11-18", "terms": "empanelment-renewal", "ref": "SYN-DC-RNC/EMP/02/2026",
             "page": "jh-db-p1"}]
    if ineligible_swap:
        rows[1] = {"id": "LA-4", "channel": "wb-district-board", "jurisdiction": "WB", "kind": "auction",
                   "issued_on": "2026-11-16", "terms": "auction", "ref": "SYN-WB-ZP/AUC-03/2026-27", "page": "wb-db-p2"}
    return deepcopy(rows)


RG_LOCAL_FEED = [{"ref": "SYN-CMC/ENGG/112"}, {"ref": "SYN-WB-ZP/NIT-10/2026-27"}]


def rg_items(unflag=False):
    """B24.25 Sampled items by channel; `unflag` removes the script-review flag from the unresolved Bengali match."""
    rows = [{"id": "I1", "channel": "wb-eproc", "status": "present", "eligibility": "confirmed"},
            {"id": "I2", "channel": "wb-eproc", "status": "missing", "eligibility": "confirmed"},
            {"id": "I3", "channel": "wb-district-board", "status": "missing" if unflag else "script-review",
             "eligibility": "confirmed",
             "script_pair": {"local": "SYN-WB-ZP/NIT/১৯/2026-27", "feed": "SYN-WB-ZP/NIT/18/2026-27"}},
            {"id": "I4", "channel": "od-portal", "status": "present", "eligibility": "confirmed"},
            {"id": "I5", "channel": "od-portal", "status": "missing", "eligibility": "confirmed"}]
    return deepcopy(rows)


RG_INACCESSIBLE = [{"id": "REG-JH-DUMKA", "channel": "jh-district-board", "reason": "access-error"}]
RG_FRAME = {"wb-eproc": 2, "wb-district-board": 1, "od-portal": 2, "jh-district-board": 1}


def rg_group_announcements(odia_last_digit="୭"):
    """B24-5 Eligible local announcements in Odia and Bengali digits plus one ineligible notice."""
    return deepcopy([
        {"id": "GA-OD-1", "channel": "od-portal", "jurisdiction": "OD", "kind": "tender", "issued_on": "2026-11-04",
         "terms": "open-competitive", "ref": "SYN-OD-WRD/2026-27/୧୪" + odia_last_digit, "page": "od-register-p3-line4"},
        {"id": "GA-OD-2", "channel": "od-portal", "jurisdiction": "OD", "kind": "tender", "issued_on": "2026-11-09",
         "terms": "open-competitive", "ref": "SYN-OD-WRD/2026-27/୨୦୩", "page": "od-register-p3-line9"},
        {"id": "GA-BN-1", "channel": "wb-district-board", "jurisdiction": "WB", "kind": "invitation",
         "issued_on": "2026-11-16", "terms": "open-competitive", "ref": "SYN-WB-ZP/NIT/১৯/2026-27",
         "page": "wb-db-p4"},
        {"id": "GA-JH-1", "channel": "jh-district-board", "jurisdiction": "JH", "kind": "invitation",
         "issued_on": "2026-11-18", "terms": "empanelment-renewal", "ref": "SYN-DC-RNC/EMP/02/2026", "page": "jh-db-p1"}])


RG_GROUP_FEED = [{"ref": "SYN-OD-WRD/2026-27/147"}, {"ref": "SYN-WB-ZP/NIT/18/2026-27"}]
RG_GROUP_FRAME = {"od-portal": 2, "wb-district-board": 1, "jh-district-board": 1}


# ================================================================ exit
EXIT_AT = "2026-12-02T08:00:00Z"
_EXIT_ORIGINS = {
    "JH-gov": ("JH", "government", JH_PORTAL, "/tenders/active", "/tenders/", "SYN-JH-GOV"),
    "JH-local": ("JH", "local", "https://ranchi-jh.invalid", "/notices", "/notices", "SYN-JH-DC-RANCHI"),
    "OD-gov": ("OD", "government", OD_PORTAL, "/tenders/active", "/tenders/", "SYN-OD-GOV"),
    "OD-local": ("OD", "local", "https://cmc-od.invalid", "/notices/", "/notices/", "SYN-OD-CUTTACK-MC"),
    "WB-gov": ("WB", "government", WB_EPROC, "/tenders/active", "/tenders/", "SYN-WB-GOV"),
    "WB-local": ("WB", "local", "https://district-wb.invalid", "/notices", "/notices", "SYN-WB-DISTRICT"),
    "AN-gov": ("AN", "government", AN_PORTAL, "/tenders/active", "/tenders/", "SYN-AN-ADMIN"),
    "AN-local": ("AN", "local", "https://southandaman-an.invalid", "/notices", "/notices", "SYN-AN-DC-SOUTH"),
}
_EXIT_ROWS = {"JH-gov": (NIT12, "2026-11-06"), "JH-local": ("SYN-DC-RNC/51/2026", "2026-11-20"),
              "OD-gov": ("SYN-RWSS-CTC/09/2026-27", "2026-11-10"), "OD-local": ("SYN-CMC/ENGG/112", "2026-11-10"),
              "WB-gov": (PWD14, "2026-11-20"), "WB-local": ("SYN-WB-ZP/NIT-09/2026-27", "2026-11-16"),
              "AN-local": ("SYN-SVPMC/ENGG/17/2026-27", "2026-11-09")}


def exit_terms(withdraw=()):
    """B24-exit Synthetic dated terms per origin allowing link and metadata on the listing path."""
    snaps = []
    for rid, (_, _, origin, _, rule_path, owner) in sorted(_EXIT_ORIGINS.items()):
        if rid in withdraw:
            continue
        rules = [{"id": "%s-%s" % (rid.lower(), action), "action": action, "path": rule_path, "owner": owner,
                  "class": "listing", "effect": "allow", "start": "2026-10-01T00:00:00Z", "end": "2027-04-01T00:00:00Z"}
                 for action in ("link", "metadata")]
        snaps.append({"id": "terms-" + rid.lower(), "origin": origin, "url": origin + "/terms",
                      "observed_at": "2026-10-01T00:00:00Z", "evidence": "synthetic terms page", "rules": rules})
    return snaps


def exit_routes(an_login=False):
    """B24-exit A government and a local route per jurisdiction; `an_login` ends the UT admin route on a login screen."""
    out = []
    for rid, (area, kind, origin, path, _, owner) in sorted(_EXIT_ORIGINS.items()):
        url = origin + path
        if rid == "AN-gov":
            trace = an_admin_trace(login=an_login)
            url = AN_PORTAL + "/tenders/active"
        else:
            ref, published = _EXIT_ROWS[rid]
            trace = {"route": rid, "hops": [{"url": url, "status": 200, "content_type": "text/html",
                                             "body": "Notices", "rows": [{"ref": ref, "published_on": published,
                                                                          "area": area}]}]}
        out.append({"jurisdiction": area, "kind": kind, "trace": trace,
                    "resource": {"id": rid, "url": url, "owner": owner, "class": "listing", "public": True}})
    return out


def exit_fixture(an_login=False, withdraw=(), drop_destination=False):
    """B24-exit Everything the offline exit needs, built from the group fixtures."""
    return {"routes": exit_routes(an_login), "terms": exit_terms(withdraw), "at": EXIT_AT,
            "supply_table": an_supply_table(), "islands": AN_ISLANDS,
            "island_notices": rg_island_notices(drop_destination),
            "jh_candidates": jh_candidates(coal_branch=True), "jh_parents": JH_PARENTS,
            "wb_signed": wb_signed(same_title=True), "wb_copies": wb_copies(same_title=True),
            "wb_language": wb_language_files(), "od_annexure": od_annexure()}


def wb_group_captures():
    """B24-3 Captures of the development authority and city corporation notices that share a full ID."""
    return {"WB-S-DA": [{"dept": "SYN-WB-DEVAUTH", "printed_ref": "NIT/ENG/21/2026-27", "signed_digest": "sha256:syn-da-21",
                         "url": WB_EPROC + "/n/301", "host_record_id": "2026_WBDA_700021_1"}],
            "WB-S-CC": [{"dept": "SYN-WB-CITYCORP", "printed_ref": "NIT/ENG/21/2026-27", "signed_digest": "sha256:syn-cc-21",
                         "url": WB_EPROC + "/n/302", "host_record_id": "2026_WBCC_700021_1"}]}
