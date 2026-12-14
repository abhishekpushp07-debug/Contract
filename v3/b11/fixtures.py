"""B11 synthetic fixtures modelled on the spec's Bihar examples; every value here is a synthetic replica, not an observation."""
from copy import deepcopy

SYNTHETIC = True
STATE = "Bihar"
AS_OF = "2026-12-14"
NOW = "2026-12-14T10:00"

# Public district-to-division geography (38 districts in 9 divisions); locators built from it are synthetic.
DIVISIONS = {
    "Patna": ["Patna", "Nalanda", "Bhojpur", "Rohtas", "Buxar", "Kaimur"],
    "Tirhut": ["Muzaffarpur", "East Champaran", "West Champaran", "Sitamarhi", "Sheohar", "Vaishali"],
    "Saran": ["Saran", "Siwan", "Gopalganj"],
    "Darbhanga": ["Darbhanga", "Madhubani", "Samastipur"],
    "Kosi": ["Saharsa", "Madhepura", "Supaul"],
    "Purnia": ["Purnia", "Araria", "Kishanganj", "Katihar"],
    "Bhagalpur": ["Bhagalpur", "Banka"],
    "Munger": ["Munger", "Jamui", "Khagaria", "Lakhisarai", "Begusarai", "Sheikhpura"],
    "Magadh": ["Gaya", "Nawada", "Aurangabad", "Jehanabad", "Arwal"],
}
DISTRICTS = sorted(d for names in DIVISIONS.values() for d in names)


def slug(name):
    return name.lower().replace(" ", "-")


# ---------------------------------------------------------------- group 1: buyer census
NAMED_DEPTS = [("ENERGY", "Energy"), ("RCD", "Road Construction"), ("RWD", "Rural Works"),
               ("BCD", "Building Construction"), ("HEALTH", "Health"), ("EDU", "Education"),
               ("UDHD", "Urban Development and Housing"), ("PRD", "Panchayati Raj"), ("WRD", "Water Resources"),
               ("PHED", "Public Health Engineering"), ("RDD", "Rural Development")]
GENERIC_DEPTS = NAMED_DEPTS + [("SYN-%02d" % n, "SYN Department %02d" % n) for n in range(12, 46)]
PER_LABELS = ["Excise", "Prohibition Excise", "Registration"]
URL = "https://state.bihar.invalid/dept/"


def menu(split_excise=False):
    """B11.01 A 48-item beta menu: 45 single-link departments plus two Excise labels and a Registration label."""
    items = [{"id": "M%02d" % (i + 1), "label": label, "url": URL + slug(label)}
             for i, (_, label) in enumerate(GENERIC_DEPTS)]
    items.append({"id": "M46", "label": "Excise", "url": URL + "excise"})
    items.append({"id": "M47", "label": "Prohibition Excise",
                  "url": "https://excise.bihar.invalid/" if split_excise else URL + "excise"})
    items.append({"id": "M48", "label": "Registration", "url": URL + "registration"})
    return items


def allocation():
    depts = [{"id": dept, "labels": [label]} for dept, label in GENERIC_DEPTS]
    depts.append({"id": "PER", "labels": list(PER_LABELS)})
    return {"order": "SYN-ALLOCATION-2026-01", "dated": "2026-01-15", "departments": depts}


def grants(drop=()):
    heads = [{"dept": dept, "head": "SYN-DEMAND-%02d" % (i + 1)} for i, (dept, _) in enumerate(GENERIC_DEPTS)]
    heads.append({"dept": "PER", "head": "SYN-DEMAND-46"})
    return [g for g in heads if g["dept"] not in drop]


NAMED_ORGS = [("ORG-01", "BSPHCL"), ("ORG-02", "BSPTCL"), ("ORG-03", "BSPGCL"), ("ORG-04", "NBPDCL"),
              ("ORG-05", "SBPDCL"), ("ORG-06", "BSBCCL"), ("ORG-07", "BRPNN"), ("ORG-08", "BRLPS"),
              ("ORG-09", "BMSICL"), ("ORG-10", "BEPC"), ("ORG-11", "BUIDCO"), ("ORG-12", "SYN Fisheries Board"),
              ("ORG-13", "SYN Dairy Board")]


def org_entries(rename_board=False):
    """B11.02 Fifty-nine organisation entries; ORG-13 shows a dated successor, ORG-59 lacks an assigning order."""
    entries = [{"id": oid, "name": name, "notices": ["N-%s-2025-01" % oid]} for oid, name in NAMED_ORGS]
    entries += [{"id": "ORG-%02d" % n, "name": "SYN Organisation %02d" % n, "notices": []} for n in range(14, 60)]
    entries[11]["notices"].append("N-ORG-12-2026-03")
    entries[12]["observed_name"] = "SYN Dairy Federation"
    if rename_board:
        entries[11]["observed_name"] = "SYN Matsya Vikas Nigam"
    return entries


def purchase_orders():
    return [{"entry": "ORG-%02d" % n, "id": "SYN-ORD-ORG-%02d" % n} for n in range(1, 59)]


SUCCESSIONS = [{"entry": "ORG-13", "to_name": "SYN Dairy Federation", "order": "SYN-SUCC-13", "effective": "2026-04-01"}]
SPENDING = [{"record": "SYN-SPEND-0413", "payee": "SYN Dairy Federation", "date": "2026-05-10"},
            {"record": "SYN-SPEND-0201", "payee": "SYN Fisheries Board", "date": "2026-06-02"}]
BOARDS = [{"record": "SYN-BOARD-13", "name": "SYN Dairy Federation", "date": "2026-04-20"}]

COMPANIES = [
    {"id": "BSPHCL", "name": "Bihar State Power (Holding) Company Limited", "segment": "holding",
     "parent": "ENERGY", "divisions": ["HQ-HOLD"]},
    {"id": "BSPTCL", "name": "Bihar State Power Transmission Company Limited", "segment": "transmission",
     "parent": "BSPHCL", "divisions": ["TX-PROC-PATNA"]},
    {"id": "BSPGCL", "name": "Bihar State Power Generation Company Limited", "segment": "generation",
     "parent": "BSPHCL", "divisions": ["GEN-PROC-PATNA"]},
    {"id": "NBPDCL", "name": "North Bihar Power Distribution Company Limited", "segment": "distribution",
     "parent": "BSPHCL", "divisions": ["DIST-N-PROC"]},
    {"id": "SBPDCL", "name": "South Bihar Power Distribution Company Limited", "segment": "distribution",
     "parent": "BSPHCL", "divisions": ["DIST-S-PROC"]},
]
NIT46 = "BSPTCL|TX-PROC-PATNA|NIT-46/2026-27"
NIT35 = "BSPTCL|TX-PROC-PATNA|NIT-35/2026-27"
GEN46 = "BSPGCL|GEN-PROC-PATNA|NIT-46/2026-27"


def invitations():
    return {
        NIT46: {"lots": {"01": {"close": "2026-12-04T15:00", "history": []},
                         "02": {"close": "2026-12-04T15:00", "history": []}}},
        NIT35: {"lots": {"01": {"close": "2026-12-08T15:00", "history": []}}},
        GEN46: {"lots": {"01": {"close": "2026-12-10T15:00", "history": []}}},
    }


UTILITY_ORDERS = {"SYN-BSPTCL-ORD-46-EXT": {"company": "BSPTCL", "division": "TX-PROC-PATNA", "nit": "NIT-46/2026-27"},
                  "SYN-BSPGCL-ORD-46-A": {"company": "BSPGCL", "division": "GEN-PROC-PATNA", "nit": "NIT-46/2026-27"}}


def correction(company="BSPTCL", lots=("01", "02")):
    """B11.03 The BSPTCL NIT 46 extension from 4 to 21 December, published 75 minutes before the old close."""
    division = {"BSPTCL": "TX-PROC-PATNA", "BSPGCL": "GEN-PROC-PATNA"}[company]
    return {"id": "SYN-CORR-46-1", "company": company, "division": division, "nit": "NIT-46/2026-27",
            "order": "SYN-BSPTCL-ORD-46-EXT", "lots": list(lots), "close": "2026-12-21T15:00",
            "published": "2026-12-04T13:45"}


UTILITY_NOTICES = [
    {"id": "UN-1", "header": "BSPTCL", "division": "TX-PROC-PATNA", "nit": "NIT-46/2026-27"},
    {"id": "UN-2", "header": "BSPGCL", "division": "GEN-PROC-PATNA", "nit": "NIT-46/2026-27"},
    {"id": "UN-3", "header": "NBPDCL", "division": "DIST-N-PROC", "nit": "NIT-12/2026-27"},
    {"id": "UN-4", "header": "SBPDCL", "division": "DIST-S-PROC", "nit": "NIT-12/2026-27"},
    {"id": "UN-5", "header": "BSPTCL", "division": "TX-PROC-PATNA", "nit": "NIT-35/2026-27"},
]

ROSTER = [
    {"agency": "RCD", "kind": "road", "district": "Nalanda", "division": "Road Division Bihar Sharif"},
    {"agency": "RWD", "kind": "rural-road", "district": "Nalanda", "division": "Works Division Bihar Sharif"},
    {"agency": "BRPNN", "kind": "bridge", "district": "Nalanda", "division": "Bridge Works Division Bihar Sharif"},
    {"agency": "BCD", "kind": "building", "district": "Nalanda", "division": "Building Division Bihar Sharif"},
    {"agency": "RWD", "kind": "rural-road", "district": "Gaya", "division": "Works Division Gaya"},
    {"agency": "BRPNN", "kind": "bridge", "district": "Gaya", "division": "Bridge Works Division Gaya"},
    {"agency": "RCD", "kind": "road", "district": "Patna", "division": "Road Division Patna East"},
]


def works_notices(same_district=False):
    """B11.04 Four agencies reuse NIT 07/2026-27; the change moves the bridge and rural-road works into Nalanda."""
    bridge = ("Nalanda", "Bridge Works Division Bihar Sharif") if same_district else ("Gaya", "Bridge Works Division Gaya")
    rural = ("Nalanda", "Works Division Bihar Sharif") if same_district else ("Gaya", "Works Division Gaya")
    return [
        {"id": "W1", "agency": "RCD", "district": "Nalanda", "division": "Road Division Bihar Sharif",
         "nit": "07/2026-27", "scheme": "State Plan"},
        {"id": "W2", "agency": "BCD", "district": "Nalanda", "division": "Building Division Bihar Sharif",
         "nit": "07/2026-27", "scheme": "SYN Building Scheme"},
        {"id": "W3", "agency": "BRPNN", "district": bridge[0], "division": bridge[1], "nit": "07/2026-27",
         "scheme": "SYN Bridge Scheme"},
        {"id": "W4", "agency": "RWD", "district": rural[0], "division": rural[1], "nit": "07/2026-27",
         "scheme": "MMGSY"},
        {"id": "W5", "agency": "RCD", "district": "Patna", "division": "Road Division Patna East",
         "nit": "11/2026-27", "scheme": "State Plan"},
    ]


DELEGATIONS = [
    {"id": "SYN-DEL-HEALTH-01", "body": "Health", "office": "BMSICL", "from": "2025-04-01", "to": None},
    {"id": "SYN-DEL-EDU-01", "body": "Education", "office": "BEPC Patna", "from": "2025-04-01", "to": None},
    {"id": "SYN-DEL-MUN-01", "body": "Urban Development and Housing", "office": "Gaya Municipal Corporation",
     "from": "2024-07-01", "to": None},
    {"id": "SYN-DEL-PRD-01", "body": "Panchayati Raj", "office": "SYN Gram Panchayat Bodh Gaya",
     "from": "2025-10-01", "to": None},
]


def delegated_notices(extra_hospital=False):
    hospitals = ["SYN District Hospital Darbhanga", "SYN District Hospital Gaya", "SYN Medical College Hospital Patna"]
    if extra_hospital:
        hospitals.append("SYN Sub-divisional Hospital Benipur")
    return [
        {"id": "DN-1", "body": "Health", "office": "BMSICL", "reference": "BMSICL/SYN/2026-27/014",
         "date": "2026-11-20", "deliveries": hospitals},
        {"id": "DN-2", "body": "Education", "office": "BEPC Patna", "reference": "BEPC/SYN/2026-27/031",
         "date": "2026-11-22", "deliveries": ["SYN Govt School Rajgir", "SYN Govt School Hilsa"]},
        {"id": "DN-3", "body": "Urban Development and Housing", "office": "Gaya Municipal Corporation",
         "reference": "GMC/SYN/2026-27/007", "date": "2026-11-25", "deliveries": ["SYN Ward 12 Office Gaya"]},
        {"id": "DN-4", "body": "Panchayati Raj", "office": "SYN Gram Panchayat Bodh Gaya",
         "reference": "GP-BG/SYN/2026-27/002", "date": "2026-11-28", "deliveries": ["SYN Panchayat Bhawan Bodh Gaya"]},
    ]


# ---------------------------------------------------------------- group 2: direct eProc2
EPROC2 = "https://eproc2.bihar.invalid/EPSV2Web/"
INSTRUCTIONS = {"source": "E24 page 2 (synthetic replica)", "route": EPROC2}
CONTROLS = ["date-range", "department", "tender-id", "tender-stage"]
LIST_IDS = ["2026_BSPTCL_30%02d" % n for n in range(1, 25)]


def entry_history():
    return {"checks": [{"at": "2026-12-01T10:00", "status": 200, "route": EPROC2, "controls": list(CONTROLS)}],
            "records": LIST_IDS[:20], "gaps": [], "controls": list(CONTROLS), "state": "reachable"}


def entry_check(status=200, when="2026-12-14T10:00"):
    check = {"at": when, "status": status, "route": EPROC2}
    if status == 200:
        check["controls"] = list(CONTROLS)
    else:
        check["retest"] = "2026-12-15T10:00"
    return check


WINDOW = {"department": "Energy", "stage": "published", "from": "2026-12-01", "to": "2026-12-07", "page_size": 10}


def list_pages(truncate_last=False):
    pages = [{"page": 1, "ids": LIST_IDS[0:10]}, {"page": 2, "ids": LIST_IDS[10:20]},
             {"page": 3, "ids": LIST_IDS[20:24]}]
    if truncate_last:
        pages[2]["ids"] = pages[2]["ids"][:1]
    return pages


def export():
    return {"window": dict(WINDOW), "ids": list(LIST_IDS), "source": "permitted same-window export (synthetic)"}


def list_rows(reuse=False):
    rows = [{"notice_id": "EP2-2026-0451", "authority": "BCD"}, {"notice_id": "EP2-2026-0452", "authority": "RCD"}]
    if reuse:
        rows.append({"notice_id": "EP2-2026-0460", "authority": "RWD"})
    return rows


def details(reuse=False):
    rows = [{"notice_id": "EP2-2026-0451", "authority": "BCD", "pr": "PR No. 004512", "fy": "2026-27",
             "package": "PKG-01", "round": "1"},
            {"notice_id": "EP2-2026-0452", "authority": "RCD", "pr": "PR No. 004513", "fy": "2026-27",
             "package": "PKG-01", "round": "1"}]
    if reuse:
        rows.append({"notice_id": "EP2-2026-0460", "authority": "RWD", "pr": "PR No.  004512", "fy": "2026-27",
                     "package": "PKG-01", "round": "1"})
    return rows


NIT_FILES = {"id": "NIT-46/2026-27", "files": [
    {"name": "NIT-46.pdf", "kind": "instruction", "revision": "R0"},
    {"name": "Schedule-A.pdf", "kind": "schedule", "revision": "R0"},
    {"name": "BOQ-01.xls", "kind": "boq", "revision": "R0"},
    {"name": "BOQ-02.xls", "kind": "boq", "revision": "R0"},
    {"name": "Corrigendum-1.pdf", "kind": "amendment", "revision": "R1"}]}


def file_observations(restrict_boq=False):
    seen = {f["name"]: {"permission": "public", "retrieval": "retrieved"} for f in NIT_FILES["files"]}
    if restrict_boq:
        seen["BOQ-02.xls"] = {"permission": "restricted", "retrieval": "not-permitted"}
    return seen


CHANGE_NIT = {"id": "NIT-46/2026-27", "clause": "E21 clause 4 (synthetic replica)", "change_route": "eproc2"}


def route_checks(board_at="2026-12-04T09:00", eproc2_at="2026-12-04T09:00"):
    return [{"channel": "eproc2", "at": eproc2_at}, {"channel": "bsptcl-board", "at": board_at}]


# ---------------------------------------------------------------- group 3: district and agency boards
CATEGORIES = ("active", "archive", "public-notice")
NO_ARCHIVE = ("Arwal", "Sheohar")


def district_paths(redirect=False):
    """B11.11 Seed paths per district and category (E28 shape); two archives were never recorded."""
    paths = []
    for district in DISTRICTS:
        for category in CATEGORIES:
            if category == "archive" and district in NO_ARCHIVE:
                continue
            paths.append({"district": district, "category": category, "checked_on": "2026-12-01",
                          "locator": "https://%s.bihar.invalid/%s/" % (slug(district), category), "successor": None})
    if redirect:
        row = next(p for p in paths if p["district"] == "Madhubani" and p["category"] == "archive")
        row["successor"] = "https://madhubani-new.bihar.invalid/archive/"
    return paths


BSBCCL_REF = "SYN-BSBCCL-NIT-09/2026-27"


def bsbccl_notices():
    return [{"ref": BSBCCL_REF, "issuer": "BSBCCL", "works": [
        {"work": "W-01", "district": "Darbhanga", "close": "2026-12-18T15:00"},
        {"work": "W-02", "district": "Saharsa", "close": "2026-12-18T15:00"},
        {"work": "W-03", "district": "Saharsa", "close": "2026-12-18T15:00"}]}]


def bsbccl_orders(saharsa_only=False):
    return [{"id": "SYN-BSBCCL-ORD-77", "ref": BSBCCL_REF, "issued": "2026-12-12", "works": ["W-01", "W-02"],
             "districts": ["Saharsa"] if saharsa_only else ["Darbhanga", "Saharsa"], "close": "2026-12-26T15:00"}]


def proposals(sealed_download=False):
    return [
        {"id": "BRLPS-SYN-EOI-07", "issuer": "BRLPS",
         "receipt_clause": "Sealed proposals shall be received by hand or by speed post at the state office, "
                           "Patna, up to 22.12.2026, 17:00 hrs.",
         "download_url": "https://brlps.bihar.invalid/eoi-07.pdf" if sealed_download else None},
        {"id": "EP2-2026-0451", "issuer": "BCD",
         "receipt_clause": "Bids shall be submitted online through the eProc2 portal only.",
         "download_url": "https://eproc2.bihar.invalid/doc/0451"},
    ]


LOCAL_CODES = {
    "LB-SYN-0101": {"kind": "municipal", "authority": "Patna Municipal Corporation", "from": "2020-01-01", "to": None},
    "CO-SYN-U75100BR": {"kind": "company", "authority": "Patna Smart City Limited", "from": "2017-01-01", "to": None},
    "CO-SYN-U41000BR": {"kind": "company", "authority": "Bihar Urban Infrastructure Development Corporation Limited",
                        "from": "2009-01-01", "to": None},
}
PMC_ADDRESS = "SYN Maurya Lok Complex, Patna"


def local_notices(shared_address=False):
    return [
        {"id": "PMC-SYN-N1", "code": "LB-SYN-0101", "signed_by": "Patna Municipal Corporation", "date": "2026-11-02",
         "address": PMC_ADDRESS, "worksite": "SYN Ward 4, Patna"},
        {"id": "PSCL-SYN-N1", "code": "CO-SYN-U75100BR", "signed_by": "Patna Smart City Limited", "date": "2026-11-05",
         "address": PMC_ADDRESS if shared_address else "SYN Smart City Office, Patna", "worksite": "SYN Ward 4, Patna"},
        {"id": "BUIDCO-SYN-N1", "code": "CO-SYN-U41000BR",
         "signed_by": "Bihar Urban Infrastructure Development Corporation Limited", "date": "2026-11-07",
         "address": "SYN BUIDCO Office, Patna", "worksite": "SYN Water Works, Gaya"},
    ]


HINDI_ORDERS = [{"id": "IPRD-SYN-HI-1", "issuer": "BCD", "pr": "पी०आर० सं० ०१२३४५ (भवन) २०२६-२७",
                 "lots": [{"lot": "01", "amount": 12500000}, {"lot": "02", "amount": 8000000}]}]


def english_ads(translated_lot=None):
    ads = [{"id": "IPRD-SYN-EN-1", "issuer": "BCD", "pr": "PR No. 012345 (Building) 2026-27", "lot": "01",
            "edition": "SYN English Daily, Patna, 2026-11-28", "amount": 12500000}]
    if translated_lot:
        ads.append({"id": "IPRD-SYN-EN-2", "issuer": "BCD", "pr": "PR No. 012345 (Building) 2026-27",
                    "lot": translated_lot, "edition": "SYN English Daily, Gaya, 2026-11-29", "amount": 8000000})
    return ads


NEUTRAL_NOTICES = [
    {"id": "NT-1", "title": "Construction of boundary wall", "url": "https://patna.bihar.invalid/notice/nt-1",
     "cites": {"signing": "PSCL-SYN-N1"}},
    {"id": "NT-2", "title": "Repair of building", "url": "https://saharsa.bihar.invalid/notice/nt-2",
     "cites": {"order_ref": BSBCCL_REF}},
    {"id": "NT-3", "title": "Supply of furniture", "url": "https://gaya.bihar.invalid/notice/nt-3",
     "cites": {"pr": "PR No. 012345 (Building) 2026-27"}},
    {"id": "NT-4", "title": "Construction of drain", "url": "https://madhubani.bihar.invalid/notice/nt-4",
     "cites": {}},
]

# ---------------------------------------------------------------- group 4: conflicting records
TIMELINE = [{"kind": "alert", "at": "2026-12-04T14:12", "source": "SYN alert log"},
            {"kind": "publication", "at": "2026-12-04T13:45", "source": "E20 (synthetic replica)"},
            {"kind": "discovery", "at": "2026-12-04T14:05", "source": "SYN collector log"}]
ORIGINAL_CLOSE = "2026-12-04T15:00"
EXTENSION_CLOSE = "2026-12-21T15:00"


def timeline(alert_at=None):
    rows = deepcopy(TIMELINE)
    if alert_at:
        rows[0]["at"] = alert_at
    return rows


GEM_ID = "GEM/2026/B/7987573"


def gem_bids():
    return {GEM_ID: {"buyer": "BSPTCL", "status": "active"},
            "GEM/2026/B/798757": {"buyer": "SYN Other Buyer", "status": "active"},
            "GEM/2026/B/7987574": {"buyer": "SYN Other Buyer", "status": "active"}}


CANCELLATION = {"id": "BSPTCL-SYN-CANC-1", "source": "E22 (synthetic replica)",
                "text": "Cancellation notice: the bid GEM/2026/B/7987573 floated on GeM stands cancelled."}


def marketplace(confirmed=True):
    return {GEM_ID: "cancelled"} if confirmed else {}


SCAN = {"doc": "E19 (synthetic replica)", "page": 1,
        "clause": "Last date and time of submission of bid: 22.12.2026 up to 15:00 hrs"}


def listing(later=False):
    return {"url": "https://muzaffarpur.bihar.invalid/tender/2026-118",
            "display_end": "2026-12-27T15:00" if later else "2026-12-22T15:00"}


BODIES = [{"id": "RWD-MDB", "aliases": ["Executive Engineer, Rural Works Division, Madhubani",
                                        "Rural Works Division, Madhubani"]},
          {"id": "DM-MDB", "aliases": ["District Magistrate-cum-Collector, Madhubani", "Collectorate, Madhubani"]}]


def madhubani(strip_issuer=False):
    first = {"letterhead": "Rural Works Division, Madhubani",
             "signature": "Executive Engineer, Rural Works Division, Madhubani"}
    if strip_issuer:
        first = {"letterhead": None, "signature": None}
    return [{"id": "MDB-SYN-01", "url": "https://madhubani.bihar.invalid/notice/01", "attachment": first},
            {"id": "MDB-SYN-02", "url": "https://madhubani.bihar.invalid/notice/02",
             "attachment": {"letterhead": "Collectorate, Madhubani",
                            "signature": "District Magistrate-cum-Collector, Madhubani"}}]


SAM_ISSUER = "SYN Samastipur District Health Society"
SAM_NIT12 = ("Samastipur District Health Society invites sealed bids for supply of hospital linen. "
             "NIT No. 12/2026-27. Last date 20.12.2026.")


def samastipur(rename_letter=False):
    letter = {"name": "rates_letter.pdf", "caption": "Rates letter"}
    if rename_letter:
        letter = {"name": "NIT_12_2026_tender_notice.pdf", "caption": "Tender Notice NIT 12"}
    letter.update(issuer=SAM_ISSUER, text="To the Member Secretary. In response to NIT No. 12/2026-27 we submit "
                                          "our rates for hospital linen.")
    return [{"name": "NIT_12_2026.pdf", "caption": "Tender Notice", "issuer": SAM_ISSUER, "text": SAM_NIT12},
            {"name": "Tender_notice_copy.pdf", "caption": "Tender notice (copy)", "issuer": SAM_ISSUER,
             "text": SAM_NIT12.replace(". ", ".  ")},
            letter,
            {"name": "NIT_13_2026.pdf", "caption": "Tender Notice", "issuer": SAM_ISSUER,
             "text": "Samastipur District Health Society invites quotations for ambulance hiring. NIT No. 13/2026-27."}]


# ---------------------------------------------------------------- group 5: holdout
HOLDOUT_SEED = 1111
HOLDOUT_START = "2026-12-15"


def holdout_candidates(drop_rural_division=None):
    rows = []
    for division, districts in DIVISIONS.items():
        for district in districts:
            rows.append({"division": division, "district": district, "kind": "urban", "office": "ULB " + district})
            if division != drop_rural_division:
                rows.append({"division": division, "district": district, "kind": "rural",
                             "office": "Block HQ " + district})
    return rows


PRESS = [{"pr": "012345", "package": "PKG-01"}, {"pr": "012346", "package": "PKG-01"},
         {"pr": "012347", "package": "PKG-02"}, {"pr": "012348", "package": "PKG-01"},
         {"pr": "012349", "package": "PKG-01"}, {"pr": "012350", "package": "PKG-01"}]
COMPARED_AT = "2026-12-11T10:00"


def frozen():
    def rows(*pairs):
        return [{"pr": pr, "package": pkg} for pr, pkg in pairs]
    return {"eproc2": {"frozen_at": "2026-12-10T18:00",
                       "rows": rows(("012345", "PKG-01"), ("012346", "PKG-01"), ("012347", "PKG-02"))},
            "utility": {"frozen_at": "2026-12-10T18:00", "rows": rows(("012345", "PKG-01"))},
            "district": {"frozen_at": "2026-12-10T18:05", "rows": rows(("012346", "PKG-01"), ("012348", "PKG-01"))},
            "offline": {"frozen_at": "2026-12-10T18:10", "rows": rows(("012349", "PKG-01"))}}


def repairs(late_portal=False):
    return [{"channel": "eproc2", "pr": "012348", "package": "PKG-01", "at": "2026-12-11T12:00"}] if late_portal else []


def corrections(strip_time=False):
    return [{"id": "C-EP2-46-1", "channel": "eproc2", "published": "2026-12-04T13:45", "detected": "2026-12-04T14:05"},
            {"id": "C-EP2-35-1", "channel": "eproc2", "published": "2026-12-06" if strip_time else "2026-12-06T11:00",
             "detected": "2026-12-06T12:30"},
            {"id": "C-BRD-46-1", "channel": "bsptcl-board", "published": "2026-12-04T14:00",
             "detected": "2026-12-04T14:20"}]


SCAN_PAGES = {1: ["A01", "A02", "A03", "A04", "A05"], 2: ["A06", "A07", "A08", "A09", "A10"],
              3: ["A11", "A12", "A13", "A14", "A15"], 4: ["A16", "A17", "A18"]}
KNOWN_BEFORE = sorted(set(i for ids in SCAN_PAGES.values() for i in ids) - {"A05", "A12", "A17", "A18"})


def scan_state():
    return {"known": list(KNOWN_BEFORE), "alerts": [], "cancelled": [],
            "windows": {"W1": {"state": "complete", "edges": {"1": ["A01", "A16"]}, "resume_from": None,
                               "absent": []}}}


def pages(numbers):
    return [{"page": n, "ids": list(SCAN_PAGES[n])} for n in numbers]


CALLS = [{"id": "CALL-46", "dept": "ENERGY", "channel": "eproc2", "ref": "NIT-46/2026-27"},
         {"id": "CALL-0451", "dept": "BCD", "channel": "eproc2", "ref": "EP2-2026-0451"}]


def revisions(drop_direct=False):
    rows = [{"id": "REV-46-1", "dept": "ENERGY", "channel": "eproc2", "call": "CALL-46"},
            {"id": "REV-46-1-D", "dept": "ENERGY", "channel": "district", "call": "CALL-46"}]
    return rows[1:] if drop_direct else rows


LOCAL_CHECKS = [{"id": "LC-MUZ-1", "dept": "ENERGY"}, {"id": "LC-PAT-2", "dept": "BCD"},
                {"id": "LC-MDB-1", "dept": "RWD"}]
MISSED = [{"dept": "RCD", "file": "BOQ-02.xls"}]
FIRST_SAMPLE = ["ULB Patna", "Block HQ Patna", "ULB Muzaffarpur", "Block HQ Madhubani"]


def holdout_frozen():
    """B11-5 Frozen channel results that also hold the Bhagalpur city and Banka rural records (synthetic)."""
    rows = frozen()
    rows["district"]["rows"].append({"pr": "013005", "package": "PKG-01"})
    rows["offline"]["rows"].append({"pr": "013103", "package": "PKG-01"})
    return rows


def holdout_press():
    return PRESS + [{"pr": "013005", "package": "PKG-01"}, {"pr": "013103", "package": "PKG-01"},
                    {"pr": "013106", "package": "PKG-01"}]


def holdout_records():
    """B11-5 One synthetic record per candidate office, each with a PR number and package."""
    rows = []
    for n, district in enumerate(DISTRICTS):
        rows.append({"id": "HR-U-%02d" % n, "office": "ULB " + district, "kind": "urban",
                     "pr": "0130%02d" % n, "package": "PKG-01"})
        rows.append({"id": "HR-R-%02d" % n, "office": "Block HQ " + district, "kind": "rural",
                     "pr": "0131%02d" % n, "package": "PKG-01"})
    return rows


def copy(value):
    return deepcopy(value)
