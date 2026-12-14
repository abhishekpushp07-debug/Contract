"""B21 synthetic fixtures modelled on the spec's examples; every host is .invalid and every ID is a replica."""
from copy import deepcopy
from hashlib import sha256

SYNTHETIC = True
IST = "+05:30"


def t(day, hm="10:00"):
    return "2026-%sT%s:00%s" % (day, hm, IST)


AUDIT_WINDOW = {"id": "SYN-AW-B21", "start": "2026-11-16", "end": "2026-11-29", "synthetic": True}

# ---------------------------------------------------------------- shared registry (synthetic legal names)
REGISTRY = {
    "PB-MANDI-BOARD": {"name": "Synthetic Punjab Mandi Board", "kind": "market-board"},
    "PB-AGRI-DEPT": {"name": "Synthetic Department of Agriculture and Farmers Welfare Punjab", "kind": "department"},
    "PB-WRD-DIV-SIRHIND": {"name": "Synthetic Sirhind Canal Division", "kind": "irrigation-division"},
    "PB-WRD-DIV-BIST": {"name": "Synthetic Bist Doab Canal Division", "kind": "irrigation-division"},
    "PB-MC-LDH": {"name": "Synthetic Municipal Corporation Ludhiana", "kind": "municipal"},
    "PB-NC-KHN": {"name": "Synthetic Municipal Council Khanna", "kind": "municipal"},
    "PB-DA-LDH": {"name": "Synthetic District Administration Ludhiana", "kind": "district"},
    "PB-DA-PTA": {"name": "Synthetic District Administration Patiala", "kind": "district"},
    "HR-HSVP": {"name": "Synthetic Haryana Shehri Vikas Pradhikaran", "kind": "development-authority"},
    "HR-GMDA": {"name": "Synthetic Gurugram Metropolitan Development Authority", "kind": "development-authority"},
    "HR-FMDA": {"name": "Synthetic Faridabad Metropolitan Development Authority", "kind": "development-authority"},
    "HR-MCG": {"name": "Synthetic Municipal Corporation Gurugram", "kind": "municipal"},
    "HR-MCF": {"name": "Synthetic Municipal Corporation Faridabad", "kind": "municipal"},
    "HR-FWB": {"name": "Synthetic Faridabad Water Board", "kind": "water-board"},
    "HP-HPPCL": {"name": "Synthetic Himachal Pradesh Power Corporation Limited", "kind": "hydropower"},
    "HP-JSV": {"name": "Synthetic Jal Shakti Vibhag Himachal Pradesh", "kind": "water"},
    "HP-RDB-KULLU": {"name": "Synthetic Rural Development Board Kullu Division", "kind": "rural-board"},
    "HP-DC-KULLU": {"name": "Synthetic Deputy Commissioner Kullu", "kind": "district"},
}
DIVISIONS = {k: v for k, v in REGISTRY.items() if v["kind"] == "irrigation-division"}
HOSTS = {
    "mandiboard.pb.invalid": "PB-MANDI-BOARD", "agri.pb.invalid": "PB-AGRI-DEPT",
    "mcludhiana.pb.invalid": "PB-MC-LDH", "khanna.pb.invalid": "PB-NC-KHN", "ludhiana.pb.invalid": "PB-DA-LDH",
    "patiala.pb.invalid": "PB-DA-PTA", "hpkullu.invalid": "HP-DC-KULLU",
}

# ---------------------------------------------------------------- group 1: Punjab
PB_REFS = [
    {"ref_id": "SYN-PB-IRR-R1", "office": "PB-WRD-DIV-SIRHIND", "nit": "14/SCD/2026-27", "frozen_at": t("11-17", "09:00"),
     "selected_by": "independent-sample"},
    {"ref_id": "SYN-PB-IRR-R2", "office": "PB-WRD-DIV-BIST", "nit": "6/BDC/2026-27", "frozen_at": t("11-17", "09:05"),
     "selected_by": "independent-sample"},
]
MANDI_REF = {"ref_id": "SYN-PB-MB-R3", "office": "PB-MANDI-BOARD", "nit": "31/PMB-ENGG/2026-27",
             "frozen_at": t("11-17", "09:10"), "selected_by": "independent-sample"}


def pb_results(outside=False):
    rows = [
        {"result_id": "SYN-PBEP-2026-118204", "office": "PB-WRD-DIV-SIRHIND", "nit": "14/SCD/2026-27",
         "published_on": "2026-11-18", "queried_at": t("11-19")},
        {"result_id": "SYN-PBEP-2026-118377", "office": "PB-WRD-DIV-BIST", "nit": "6 / BDC / 2026-27",
         "published_on": "2026-11-20", "queried_at": t("11-21")},
        {"result_id": "SYN-PBEP-2026-118390", "office": "PB-MANDI-BOARD", "nit": "31/PMB-ENGG/2026-27",
         "published_on": "2026-11-21", "queried_at": t("11-21", "10:30")},
    ]
    if outside:
        rows[0] = dict(rows[0], result_id="SYN-PBEP-2026-097512", published_on="2026-10-02")
    return rows


CANALS = {"Synthetic Abohar Branch": [
    {"from_rd": 0, "to_rd": 60000, "district": "PB-D-LDH"},
    {"from_rd": 60000, "to_rd": 115000, "district": "PB-D-MOG"},
    {"from_rd": 115000, "to_rd": 190000, "district": "PB-D-FDK"},
]}
PB_PLACES = {"Faridkot": "PB-D-FDK", "Moga": "PB-D-MOG", "Ludhiana": "PB-D-LDH", "Patiala": "PB-D-PTA"}


def irrigation_invitation(office_town="Faridkot"):
    return {"id": "SYN-PB-IRR-NIT-14", "division": "Synthetic Sirhind Canal Division", "nit": "14/SCD/2026-27",
            "schedule": ["Item 1: Concrete lining of Synthetic Abohar Branch from RD 98000 to RD 131500 (left bank).",
                         "Item 2: Repair of outlets within the same reach."],
            "signature": "Executive Engineer\nSynthetic Sirhind Canal Division\nCanal Colony, %s" % office_town}


MANDI_NOTICE = {"id": "SYN-PB-MB-0031", "ref": "31/PMB-ENGG/2026-27",
                "title": "Covered platform at a grain market (synthetic)",
                "contract_clause": "This agreement is made between the Synthetic Punjab Mandi Board, acting through "
                                   "its Chief Engineer, and the contractor."}
AGRI_NOTICE = {"id": "SYN-PB-AGRI-0009", "ref": "9/AGRI/2026-27", "title": "Seed store repairs (synthetic)",
               "contract_clause": "This agreement is made between the Synthetic Department of Agriculture and Farmers "
                                  "Welfare Punjab and the contractor."}
AGRI_POSTINGS = [{"url": "https://agri.pb.invalid/tenders/9-agri.pdf",
                  "banner": "Synthetic Department of Agriculture and Farmers Welfare Punjab"}]


def mandi_postings(agri_banner=False):
    return [{"url": "https://mandiboard.pb.invalid/tenders/31-pmb-engg.pdf", "banner": "Synthetic Punjab Mandi Board"},
            {"url": "https://agri.pb.invalid/republished/31-pmb-engg.pdf",
             "banner": "Synthetic Department of Agriculture and Farmers Welfare Punjab" if agri_banner else None}]


def civic_postings(repost=False):
    rows = [
        {"id": "SYN-LDH-P1", "district": "PB-D-LDH", "ref": "MCL/BR/2026/112", "posted_on": "2026-11-17",
         "signed_by": "Commissioner, Synthetic Municipal Corporation Ludhiana",
         "url": "https://mcludhiana.pb.invalid/tenders/112.pdf"},
        {"id": "SYN-LDH-P2", "district": "PB-D-LDH", "ref": "MCL/BR/2026/115", "posted_on": "2026-11-18",
         "signed_by": "Commissioner, Synthetic Municipal Corporation Ludhiana",
         "url": "https://mcludhiana.pb.invalid/tenders/115.pdf"},
        {"id": "SYN-LDH-P3", "district": "PB-D-LDH", "ref": "NCK/2026/07", "posted_on": "2026-11-18",
         "signed_by": "Executive Officer, Synthetic Municipal Council Khanna",
         "url": "https://ludhiana.pb.invalid/notices/nck-07.pdf"},
        {"id": "SYN-LDH-P4", "district": "PB-D-LDH", "ref": "DA-LDH/GEN/2026/41", "posted_on": "2026-11-19",
         "signed_by": "Deputy Commissioner, Synthetic District Administration Ludhiana",
         "url": "https://ludhiana.pb.invalid/notices/da-41.pdf"},
        {"id": "SYN-PTA-P1", "district": "PB-D-PTA", "ref": "DA-PTA/GEN/2026/09", "posted_on": "2026-11-18",
         "signed_by": "Deputy Commissioner, Synthetic District Administration Patiala",
         "url": "https://patiala.pb.invalid/notices/da-09.pdf"},
    ]
    if repost:
        rows.append({"id": "SYN-LDH-P5", "district": "PB-D-LDH", "ref": "MCL/BR/2026/112", "posted_on": "2026-11-18",
                     "signed_by": "Commissioner, Synthetic Municipal Corporation Ludhiana",
                     "url": "https://ludhiana.pb.invalid/notices/mcl-112.pdf"})
    return rows


PB_ORIGINALS = [
    {"id": "SYN-PB-COMP-0141", "office": "PB-WRD-DIV-SIRHIND", "nit": "14/SCD", "issued_on": "2026-11-12",
     "file": "nit-14-scd.pdf"},
    {"id": "SYN-PB-COMP-0098", "office": "PB-WRD-DIV-SIRHIND", "nit": "14/SCD", "issued_on": "2025-11-10",
     "file": "nit-14-scd.pdf"},
    {"id": "SYN-PB-COMP-0145", "office": "PB-WRD-DIV-BIST", "nit": "6/BDC", "issued_on": "2026-11-13",
     "file": "nit-6-bdc.pdf"},
    {"id": "SYN-PB-MB-0031", "office": "PB-MANDI-BOARD", "nit": "31/PMB-ENGG", "issued_on": "2026-11-14",
     "file": "31-pmb-engg.pdf"},
]


def corrigenda(renamed=False):
    return [
        {"id": "SYN-PB-CORR-01", "file": "scan_000731.pdf" if renamed else "corrigendum-nit-14-scd.pdf",
         "issued_on": "2026-11-24",
         "body": "Corrigendum: in NIT No. 14/SCD dated 12.11.2026 issued by the Executive Engineer, Synthetic Sirhind "
                 "Canal Division, the last date for bids is extended to 02.12.2026."},
        {"id": "SYN-PB-CORR-02", "file": "corrigendum-nit-6-bdc.pdf", "issued_on": "2026-11-25",
         "body": "Corrigendum: in NIT No. 6/BDC dated 13.11.2026 issued by the Executive Engineer, Synthetic Bist Doab "
                 "Canal Division, the bid security is revised."},
    ]


MANDI_CORRIGENDUM = {"id": "SYN-PB-CORR-03", "file": "img_20261126_0042.pdf", "issued_on": "2026-11-26",
                     "body": "Corrigendum: in NIT No. 31/PMB-ENGG dated 14.11.2026 issued by the Chief Engineer, "
                             "Synthetic Punjab Mandi Board, the site visit date is revised."}
MANDI_DISTRICT_COPY = {"id": "SYN-LDH-P6", "district": "PB-D-LDH", "ref": "31/PMB-ENGG/2026-27",
                       "posted_on": "2026-11-20", "signed_by": "Chief Engineer, Synthetic Punjab Mandi Board",
                       "url": "https://ludhiana.pb.invalid/notices/pmb-31.pdf"}
MANDI_ORIGINAL_POSTING = {"id": "SYN-MB-P1", "district": "PB-D-LDH", "ref": "31/PMB-ENGG/2026-27",
                          "posted_on": "2026-11-14", "signed_by": "Chief Engineer, Synthetic Punjab Mandi Board",
                          "url": "https://mandiboard.pb.invalid/tenders/31-pmb-engg.pdf"}

# ---------------------------------------------------------------- group 2: Haryana


def hr_search(interrupt=False):
    pages = [{"page": 1, "rows": 10}, {"page": 2, "rows": 10}, {"page": 3, "rows": 5}]
    return {"search_id": "SYN-HR-Q-0116", "query": {"from": "2026-11-16", "to": "2026-11-22", "org": "HR-PWD-BR"},
            "total": 25, "page_size": 10, "pages": pages[:1] if interrupt else pages, "empty_indicator": None}


HR_EMPTY_SEARCH = {"search_id": "SYN-HR-Q-0123", "query": {"from": "2026-11-23", "to": "2026-11-24", "org": "HR-PWD-BR"},
                   "total": 0, "page_size": 10, "pages": [], "empty_indicator": "No records found (synthetic)"}
HR_CITIES = {"Gurugram": "HR-C-GGN", "Gurgaon": "HR-C-GGN", "Faridabad": "HR-C-FBD", "Panchkula": "HR-C-PKL"}


def ud_notice(city="Gurugram"):
    return {"id": "SYN-HR-UD-0412", "ref": "HSVP/EE7/2026/41",
            "title": "Development of internal roads in Sector 82, %s" % city,
            "inviting_officer": "Executive Engineer, Division No. 7, Synthetic Haryana Shehri Vikas Pradhikaran, "
                                "Gurugram"}


MCG_NOTICE = {"id": "SYN-HR-MCG-0207", "ref": "MCG/EE-1/2026/45", "title": "Repair of roads in Sector 45, Gurugram",
              "inviting_officer": "Executive Engineer, Synthetic Municipal Corporation Gurugram"}
GMDA_NOTICE = {"id": "SYN-HR-GMDA-0133", "ref": "GMDA/EE-1/2026/45",
               "title": "Strengthening of roads in Sector 45, Gurgaon",
               "inviting_officer": "Executive Engineer, Infrastructure-I, Synthetic Gurugram Metropolitan Development "
                                   "Authority"}
HR_MANDATES = [
    {"mandate_id": "SYN-HR-MND-01", "body": "HR-MCF", "office": "City Engineer, Synthetic Municipal Corporation Faridabad",
     "mandate": "roads-and-drains"},
    {"mandate_id": "SYN-HR-MND-02", "body": "HR-FWB", "office": "Executive Engineer, Synthetic Faridabad Water Board",
     "mandate": "water-supply-and-sewerage"},
]


def ward_links(shared=False):
    return [{"mandate_id": "SYN-HR-MND-01", "ward": "FBD-W12"},
            {"mandate_id": "SYN-HR-MND-02", "ward": "FBD-W12" if shared else "FBD-W13"},
            {"mandate_id": "SYN-HR-MND-01", "ward": "FBD-W14"}]


def hr_state_rows(shift=False):
    return [
        {"source": "HR-ETENDERS", "buyer": "HR-MCF", "invitation": "MCF/EE-II/2026/88", "year": 2026,
         "url": "https://etenders.hr.invalid/view/2026_HRY_412078_1", "posted_on": "2026-11-19" if shift else "2026-11-18"},
        {"source": "HR-ETENDERS", "buyer": "HR-HSVP", "invitation": "HSVP/EE7/2026/41", "year": 2026,
         "url": "https://etenders.hr.invalid/view/2026_HRY_412090_1", "posted_on": "2026-11-19"},
    ]


HR_MUNICIPAL_ROWS = [
    {"source": "HR-MCF-SITE", "buyer": "HR-MCF", "invitation": "MCF / EE-II / 2026 / 88", "year": 2026,
     "url": "https://mcf.hr.invalid/tenders/88.pdf", "posted_on": "2026-11-17"},
    {"source": "HR-MCF-SITE", "buyer": "HR-MCF", "invitation": "MCF/EE-II/2026/91", "year": 2026,
     "url": "https://mcf.hr.invalid/tenders/91.pdf", "posted_on": "2026-11-20"},
]
HR_INVITATION = {"tender": "2026_HRY_412078_1",
                 "lots": {n: {"closing": t("11-28", "15:00")} for n in ("1", "2", "3")}}


def hr_corrections(extend=False):
    rows = [{"id": "SYN-HR-CORR-07", "tender": "2026_HRY_412090_1", "lots": "All lots", "new_closing": t("12-03", "15:00")}]
    if extend:
        rows.append({"id": "SYN-HR-CORR-08", "tender": "2026_HRY_412078_1", "lots": "Lot 2",
                     "new_closing": t("12-05", "15:00")})
    return rows


# ---------------------------------------------------------------- group 3: Himachal Pradesh
HP_DATES = ["2026-11-16", "2026-11-22"]
HP_PWD_EXTRACT = {"source": "HP-PWD", "dates": HP_DATES, "frozen_at": t("11-23", "09:00"), "rows": [
    {"ref": "EE/Mandi-I/2026-27/23", "office": "Mandi Division No. I"},
    {"ref": "EE/Kullu-II/2026-27/11", "office": "Kullu Division No. II"},
    {"ref": "EE/Rampur/2026-27/05", "office": "Rampur Division"},
]}
HP_OFFICE_MAP = {"Mandi Division No. I": "HP-PWD-MANDI-1", "Kullu Division No. II": "HP-PWD-KULLU-2",
                 "Rampur Division": "HP-PWD-RAMPUR"}
HILL_REF = "EE/Kullu-II/2026-27/11"


def hp_portal_extract(drop=()):
    rows = [
        {"ref": "EE/Mandi-I/2026-27/23", "office_id": "HP-PWD-MANDI-1", "portal_id": "2026_HPPWD_77012_1"},
        {"ref": "EE/Kullu-II/2026-27/11", "office_id": "HP-PWD-KULLU-2", "portal_id": "2026_HPPWD_77019_1"},
        {"ref": "EE/Rampur/2026-27/05", "office_id": "HP-PWD-RAMPUR", "portal_id": "2026_HPPWD_77031_1"},
        {"ref": "JSV/SML/2026-27/14", "office_id": "HP-JSV-SHIMLA", "portal_id": "2026_HPJSV_55102_1"},
    ]
    return {"source": "HP-STATE", "dates": list(HP_DATES), "frozen_at": t("11-23", "09:05"),
            "rows": [r for r in rows if r["ref"] not in drop]}


ROAD_DISTRICTS = {"SYN-HP-MDR-37": [{"from_km": "0.000", "to_km": "18.000", "district": "HP-D-MANDI"},
                                    {"from_km": "18.000", "to_km": "41.500", "district": "HP-D-KULLU"}]}
TOWNS = {"Kotlu": {"road": "SYN-HP-MDR-37", "km": "8.200", "district": "HP-D-MANDI"},
         "Bhadrol": {"road": "SYN-HP-MDR-37", "km": "31.000", "district": "HP-D-KULLU"},
         "Seri": {"road": "SYN-HP-MDR-37", "km": "22.400", "district": "HP-D-KULLU"}}


def hill_package(town="Kotlu"):
    return {"id": "SYN-HP-PKG-07", "road_id": "SYN-HP-MDR-37", "ref": HILL_REF,
            "title": "Widening and metalling of road near %s (synthetic)" % town,
            "schedule": {"from_km": "19.500", "to_km": "27.250", "start_landmark": "Ghati nala culvert",
                         "end_landmark": "Dhar chowk"}, "nearby_town": town}


def river_notices(same_river=False):
    return [
        {"id": "SYN-HP-HPPCL-0019", "contracting_entity": "Synthetic Himachal Pradesh Power Corporation Limited",
         "river": "Parbati", "title": "Desilting of a hydropower intake (synthetic)"},
        {"id": "SYN-HP-JSV-0044", "contracting_entity": "Synthetic Jal Shakti Vibhag Himachal Pradesh",
         "river": "Parbati" if same_river else "Beas", "title": "Lift water supply scheme augmentation (synthetic)"},
        {"id": "SYN-HP-HPPCL-0021", "contracting_entity": "Synthetic Himachal Pradesh Power Corporation Limited",
         "river": "Sutlej", "title": "Penstock painting (synthetic)"},
    ]


def rural_notice(heading="District Kullu"):
    return {"id": "SYN-HP-RDB-0071", "url": "https://hpkullu.invalid/notices/rdb-71.pdf", "page_heading": heading,
            "attachment": {"signed": True,
                           "signature": "Executive Engineer, Synthetic Rural Development Board Kullu Division"}}


DC_NOTICE = {"id": "SYN-HP-DC-0012", "url": "https://hpkullu.invalid/notices/dc-12.pdf", "page_heading": "District Kullu",
             "attachment": {"signed": True, "signature": "Synthetic Deputy Commissioner Kullu"}}
DC_HEADING = "Office of the Synthetic Deputy Commissioner Kullu"
HP_BASE = {"id": "SYN-HP-NIT-0055", "terms": {"clause-4": "Bid security Rs 50,000",
                                              "clause-7": "Bids close 2026-11-27 15:00 IST"}}


def _file(label):
    return sha256(("synthetic revision file " + label).encode("utf-8")).hexdigest()


HP_REVISIONS = [
    {"id": "SYN-HP-REV-01", "predecessor": "SYN-HP-NIT-0055", "clause": "clause-7",
     "text": "Bids close 2026-12-04 15:00 IST", "file_digest": _file("1")},
    {"id": "SYN-HP-REV-02", "predecessor": "SYN-HP-REV-01", "clause": "clause-7",
     "text": "Bids close 2026-12-11 15:00 IST", "file_digest": _file("2")},
]


def hp_deliveries(redeliver=False):
    rows = deepcopy(HP_REVISIONS)
    return rows + [deepcopy(HP_REVISIONS[0])] if redeliver else rows


# ---------------------------------------------------------------- group 4: Uttarakhand
UK_ROSTER = [{"dept": "UK-PWD", "offices": ["UK-PWD-EE-DDN", "UK-PWD-EE-PTH"]},
             {"dept": "UK-IRR", "offices": ["UK-IRR-EE-HDW"]},
             {"dept": "UK-JS", "offices": ["UK-JS-EE-NTL"]}]


def uk_portal(remove=()):
    rows = [{"office_id": "UK-PWD-EE-DDN", "dept": "UK-PWD", "verified": True},
            {"office_id": "UK-PWD-EE-PTH", "dept": "UK-PWD", "verified": True},
            {"office_id": "UK-IRR-EE-HDW", "dept": "UK-IRR", "verified": True},
            {"office_id": "UK-JS-EE-NTL", "dept": "UK-JS", "verified": False}]
    return [r for r in rows if r["office_id"] not in remove]


UK_DISTRICTS = {"Bageshwar": "UK-D-BGS", "Almora": "UK-D-ALM", "Pithoragarh": "UK-D-PTH", "Tehri": "UK-D-THR",
                "Dehradun": "UK-D-DDN", "Nainital": "UK-D-NTL"}
NAMED_BRIDGES = {"Ramganga Motor Bridge": ["UK-D-ALM", "UK-D-BGS", "UK-D-PTH"]}


def bridge_project(site=True):
    lines = [{"page": 2, "text": "Item 1: 60 m single-span steel truss motor bridge with approaches."}]
    if site:
        lines.append({"page": 3, "text": "Site: km 14.200 of SYN-UK-ODR-112, District Bageshwar."})
    return {"id": "SYN-UK-BRG-014", "bridge_name": "Ramganga Motor Bridge",
            "name": "Construction of Ramganga Motor Bridge (synthetic)", "schedule": lines}


WATER_PROJECT = {"id": "SYN-UK-WTR-022", "bridge_name": "",
                 "name": "Augmentation of drinking water scheme for Almora (synthetic)",
                 "schedule": [{"page": 4, "text": "Site: intake at km 3.100 of SYN-UK-ODR-07, District Nainital."}]}


def reservoir_notices(reuse=False):
    return [
        {"id": "SYN-UK-JS-0031", "board": "UK-JS", "number": "JS/TEH/2026/07", "reservoir": "Tehri",
         "service": "drinking-water"},
        {"id": "SYN-UK-UJVN-0019", "board": "UK-UJVNL", "number": "JS/TEH/2026/07" if reuse else "UJVN/TEH/2026/19",
         "reservoir": "Tehri", "service": "energy"},
        {"id": "SYN-UK-JS-0035", "board": "UK-JS", "number": "JS/NTL/2026/02", "reservoir": "Naini",
         "service": "drinking-water"},
    ]


def uk_uploads(late=False):
    return [
        {"id": "SYN-UK-UPL-01", "host_owner": "UK-DA-DDN", "url": "https://dehradun.uk.invalid/notices/nnd-58.pdf",
         "uploaded_on": "2027-02-10" if late else "2026-11-19",
         "enclosure": {"issuer": "UK-NN-DDN", "ref": "NND/CE/2026-27/58", "issued_on": "2026-11-17"}},
        {"id": "SYN-UK-UPL-02", "host_owner": "UK-DA-DDN", "url": "https://dehradun.uk.invalid/notices/nppm-12.pdf",
         "uploaded_on": "2026-11-20",
         "enclosure": {"issuer": "UK-NPP-MSR", "ref": "NPPM/2026/12", "issued_on": "2026-11-18"}},
    ]


UK_CANDIDATES = [
    {"tender_id": "2026_PWDUK_118540_1", "title": "Construction of motor road from Kanda to Bhanoli (synthetic)"},
    {"tender_id": "2026_PWDUK_118544_1", "title": "Construction of RCC culvert at km 4 (synthetic)"},
]


def uk_amendment(final_digit="1"):
    return {"id": "SYN-UK-AMD-09", "title": "Construction of motor road from Kanda to Bhanoli (synthetic)",
            "body": "Amendment No. 1 to Tender ID 2026_PWDUK_118540_%s: completion period revised to nine months."
                    % final_digit}


UK_SIBLING_AMENDMENT = {"id": "SYN-UK-AMD-10", "title": "Construction of RCC culvert at km 4 (synthetic)",
                        "body": "Corrigendum to Tender ID 2026_PWDUK_118544_1: drawings revised."}

# ---------------------------------------------------------------- group 5: regional
NAME_ORDERS = {"SYN-ORD-PB-17": "PB-MKC-KHN"}


def name_records(collide=False):
    same = "Khanna Committee"
    return [
        {"rec": "SYN-NM-01", "name": "ਪੰਜਾਬ ਮੰਡੀ ਬੋਰਡ", "office_code": "PB-MB-HQ", "transliteration": "Punjab Mandi Board"},
        {"rec": "SYN-NM-02", "name": "पंजाब मंडी बोर्ड", "office_code": "PB-MB-HQ"},
        {"rec": "SYN-NM-03", "name": "Punjab Mandi Board", "office_code": "PB-MB-HQ"},
        {"rec": "SYN-NM-04", "name": "ਨਗਰ ਕੌਂਸਲ ਖੰਨਾ", "office_code": "PB-NC-KHN",
         "transliteration": same if collide else "Nagar Council Khanna"},
        {"rec": "SYN-NM-05", "name": "ਮਾਰਕੀਟ ਕਮੇਟੀ ਖੰਨਾ", "office_code": "PB-MKC-KHN",
         "transliteration": same if collide else "Market Committee Khanna"},
        {"rec": "SYN-NM-06", "name": "Market Committee Khanna", "order": "SYN-ORD-PB-17"},
        {"rec": "SYN-NM-07", "name": "Khanna Committee"},
    ]


def road_segments(second=False):
    rows = [
        {"package": "SYN-HP-PMGSY-PKG-11", "road": "SYN-HP-ODR-204", "segment": "S1", "district": "HP-D-MANDI",
         "from_km": "0.000", "to_km": "9.400", "citation": "package schedule p.4 line 2 (synthetic)"},
        {"package": "SYN-HP-PMGSY-PKG-12", "road": "SYN-HP-ODR-219", "segment": "S1", "district": "HP-D-MANDI",
         "from_km": "0.000", "to_km": "6.100", "citation": "package schedule p.2 line 1 (synthetic)"},
    ]
    if second:
        rows.append({"package": "SYN-HP-PMGSY-PKG-11", "road": "SYN-HP-ODR-204", "segment": "S2",
                     "district": "HP-D-KULLU", "from_km": "9.400", "to_km": "15.750",
                     "citation": "package schedule p.4 line 3 (synthetic)"})
    return rows


EXPECTED_OFFICES = {
    "PB": [{"office_id": "PB-WRD-DIV-SIRHIND", "parent": "PB-WRD", "name": "Sirhind Canal Division"},
           {"office_id": "PB-WRD-DIV-BIST", "parent": "PB-WRD", "name": "Bist Doab Canal Division"}],
    "HR": [{"office_id": "HR-IRR-DIV-77", "parent": "HR-IRR", "name": "Canal Division 77"}],
    "HP": [{"office_id": "HP-PWD-KULLU-2", "parent": "HP-PWD", "name": "Kullu Division No. II"},
           {"office_id": "HP-JSV-SHIMLA", "parent": "HP-JSV", "name": "Shimla Water Division"}],
    "UK": [{"office_id": "UK-PWD-EE-DDN", "parent": "UK-PWD", "name": "Provincial Division Dehradun",
            "aliases": ["PD Dehradun"]}],
}


def observed_offices(namesake=False, drop=()):
    rows = {
        "PB": [{"office_id": "PB-WRD-DIV-SIRHIND", "parent": "PB-WRD", "name": "Sirhind Canal Division"}],
        "HR": [{"office_id": "HR-IRR-DIV-77", "parent": "HR-IRR", "name": "Canal Division 77"}],
        "HP": [{"office_id": "HP-PWD-KULLU-2", "parent": "HP-PWD", "name": "Kullu Division No. II"},
               {"office_id": "HP-JSV-SHIMLA", "parent": "HP-JSV", "name": "Shimla Water Division"}],
        "UK": [{"office_id": None, "parent": "UK-PWD", "name": "PD Dehradun"}],
    }
    if namesake:
        rows["HR"].append({"office_id": None, "parent": "HR-IRR", "name": "Bist Doab Canal Division"})
    return {s: [r for r in v if r["office_id"] not in drop] for s, v in rows.items()}


STATES_AVAILABLE = ["PB", "HR", "HP", "UK"]


def nonworks_invitations(cement_only=False):
    rows = [
        {"id": "SYN-PB-SUP-0004", "state": "PB", "scope": "Supply of 2,000 tarpaulin covers for grain markets"},
        {"id": "SYN-HR-SVC-0011", "state": "HR", "scope": "Providing security services at district offices"},
        {"id": "SYN-HR-WRK-0002", "state": "HR", "scope": "Construction of link road from km 0 to km 6",
         "items": ["Cement OPC 43 grade", "Bitumen VG-30"]},
        {"id": "SYN-HR-WRK-0002/BOQ-4", "state": "HR", "scope": "Supply of cement OPC 43 grade, 1,200 bags",
         "part_of": "SYN-HR-WRK-0002"},
        {"id": "SYN-HP-SUP-0007", "state": "HP", "scope": "Supply of snow clearing attachments"},
        {"id": "SYN-UK-SVC-0003", "state": "UK", "scope": "Hiring of vehicles for district disaster cells"},
    ]
    return [r for r in rows if not (cement_only and r["id"] == "SYN-HR-SVC-0011")]


UTIL_ROUTES = {"SYN-HP-JSV-SML": {"utility": "HP-JSV", "district": "HP-D-SHIMLA", "url": "https://jsv.hp.invalid/tenders/"},
               "SYN-UK-JS-NTL": {"utility": "UK-JS", "district": "UK-D-NTL", "url": "https://js.uk.invalid/tenders/"}}


def util_attempts(timeout=False, paused=False):
    rows = [
        {"route": "SYN-HP-JSV-SML", "at": t("11-18"), "outcome": "ok", "rows": 4},
        {"route": "SYN-HP-JSV-SML", "at": t("11-25"), "outcome": "ok", "rows": 0,
         "empty_indicator": "No active tenders (synthetic)"},
        {"route": "SYN-UK-JS-NTL", "at": t("11-24", "11:00"), "outcome": "ok", "rows": 2},
    ]
    if timeout:
        rows.append({"route": "SYN-HP-JSV-SML", "at": t("12-02"), "outcome": "timeout"})
    if paused:
        rows.append({"route": "SYN-HP-JSV-SML", "at": t("12-03"), "outcome": "paused-notice", "rows": 0})
    return rows


# ---------------------------------------------------------------- exit: routes, rights and official evidence
RIGHTS_AT = "2026-11-20T00:00:00Z"
ROUTES = [
    {"id": "rt-pb-proc", "state": "PB", "kind": "procurement", "url": "https://eproc.pb.invalid/nitview/list",
     "owner": "PB-EPROC"},
    {"id": "rt-pb-local", "state": "PB", "kind": "local", "url": "https://ludhiana.pb.invalid/notices/list",
     "owner": "PB-DA-LDH"},
    {"id": "rt-hr-proc", "state": "HR", "kind": "procurement", "url": "https://etenders.hr.invalid/view/list",
     "owner": "HR-ETENDERS"},
    {"id": "rt-hr-local", "state": "HR", "kind": "local", "url": "https://mcf.hr.invalid/tenders/list",
     "owner": "HR-MCF"},
    {"id": "rt-hp-proc", "state": "HP", "kind": "procurement", "url": "https://hptenders.invalid/list/",
     "owner": "HP-STATE"},
    {"id": "rt-hp-local", "state": "HP", "kind": "local", "url": "https://hpkullu.invalid/notices/list",
     "owner": "HP-DC-KULLU"},
    {"id": "rt-uk-proc", "state": "UK", "kind": "procurement", "url": "https://uktenders.invalid/list/",
     "owner": "UK-STATE"},
    {"id": "rt-uk-local", "state": "UK", "kind": "local", "url": "https://dehradun.uk.invalid/notices/list",
     "owner": "UK-DA-DDN"},
]


def route_observations(outcomes=None):
    outcomes = outcomes or {}
    return {r["id"]: {"observed_at": t("11-20", "11:00"), "outcome": outcomes.get(r["id"], "listing")} for r in ROUTES}


def route_terms(withhold=()):
    """Synthetic dated terms: one metadata grant per route origin unless withheld."""
    snaps = []
    for r in ROUTES:
        if r["id"] in withhold:
            continue
        origin = "https://" + r["url"].split("/")[2]
        path = "/" + "/".join(r["url"].split("/")[3:-1]) + "/"
        snaps.append({"id": "terms-" + r["id"], "origin": origin, "url": origin + "/terms",
                      "observed_at": "2026-11-01T00:00:00Z", "evidence": "synthetic terms page",
                      "rules": [{"id": "meta-" + r["id"], "action": "metadata", "path": path, "owner": r["owner"],
                                 "class": "notice", "effect": "allow", "start": "2026-11-01T00:00:00Z",
                                 "end": "2027-06-01T00:00:00Z"}]})
    return snaps


HILL_EVIDENCE = {"road": "SYN-HP-MDR-37", "from_km": "19.500", "to_km": "27.250", "districts": ["HP-D-KULLU"],
                 "evidence": "engineering schedule p.3 (synthetic)"}
URBAN_EVIDENCE = {"authority": "HR-HSVP", "city": "HR-C-GGN", "evidence": "signed notice p.1 (synthetic)"}
SUPPLY_EVIDENCE = {"id": "SYN-PB-SUP-0004", "state": "PB", "type": "supply", "evidence": "scope clause p.1 (synthetic)"}


def site_assignments(town_based=False):
    rows = [
        {"record": "SYN-HP-PKG-07", "district": "HP-D-KULLU", "basis": "chainage", "source": "HP-PWD"},
        {"record": "SYN-UK-BRG-014", "district": "UK-D-BGS", "basis": "site-clause", "source": "UK-PWD"},
        {"record": "SYN-PB-IRR-NIT-14", "district": "PB-D-MOG", "basis": "canal-reach", "source": "PB-WRD"},
    ]
    if town_based:
        rows.append({"record": "SYN-HP-PKG-07", "district": "HP-D-MANDI", "basis": "nearby-town", "source": "HP-PWD"})
        rows.append({"record": "SYN-UK-WTR-022", "district": "UK-D-ALM", "basis": "project-name", "source": "UK-JS"})
    return rows


def exit_bundle(withhold=(), outcomes=None, town_based=False, supply=None):
    """Synthetic exit inputs: eight state routes, dated terms, three official comparisons and site assignments."""
    pick = supply or next(r for r in nonworks_invitations() if r["id"] == "SYN-PB-SUP-0004")
    return {"routes": deepcopy(ROUTES), "observations": route_observations(outcomes), "terms": route_terms(withhold),
            "at": RIGHTS_AT, "states": list(STATES_AVAILABLE), "hill_package": hill_package(),
            "road_districts": ROAD_DISTRICTS, "towns": TOWNS, "urban_notice": ud_notice(), "registry": REGISTRY,
            "cities": HR_CITIES, "supply": pick, "hill_evidence": HILL_EVIDENCE, "urban_evidence": URBAN_EVIDENCE,
            "supply_evidence": SUPPLY_EVIDENCE, "assignments": site_assignments(town_based)}
