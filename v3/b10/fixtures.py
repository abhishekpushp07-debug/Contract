"""B10 synthetic fixtures: every name, host, reference, date and count is a synthetic replica, never an observation."""
from copy import deepcopy

SYNTHETIC = True
AT = "2026-12-01T10:00:00Z"
START, END = "2026-11-01T09:00:00Z", "2027-11-01T00:00:00Z"


def _rule(rid, path, owner, effect="allow", action="extract"):
    return {"id": rid, "action": action, "path": path, "owner": owner, "class": "notice", "effect": effect,
            "start": START, "end": END}


# ---------------------------------------------------------------- group 1: defence public procurement
MES = "https://mes.invalid"
CB_ALPHA = "https://cantonment-alpha.invalid"


def defence_terms(drop=None):
    """B10.01 Synthetic permission records for the MES and cantonment routes; the change drops one rule."""
    mes = [_rule("r-mes-works", "/civil/works/", "MES-SYN"), _rule("r-mes-services", "/civil/services/", "MES-SYN"),
           _rule("r-mes-restricted", "/restricted/", "MES-SYN", effect="deny")]
    cb = [_rule("r-cb-tenders", "/tenders/", "CB-ALPHA")]
    snaps = [{"id": "mes-terms-2026-11", "origin": MES, "url": MES + "/terms", "observed_at": START,
              "evidence": "synthetic MES public terms page, para 3", "rules": [r for r in mes if r["id"] != drop]},
             {"id": "cb-alpha-terms-2026-11", "origin": CB_ALPHA, "url": CB_ALPHA + "/terms", "observed_at": START,
              "evidence": "synthetic cantonment board website policy, para 2",
              "rules": [r for r in cb if r["id"] != drop]}]
    return {"snapshots": snaps}


DEFENCE_PAGES = [
    {"id": "P-MES-01", "url": MES + "/civil/works/ge-alpha-2026-14", "owner": "MES-SYN", "public": True},
    {"id": "P-MES-02", "url": MES + "/civil/services/ge-alpha-2026-15", "owner": "MES-SYN", "public": True},
    {"id": "P-MES-03", "url": MES + "/stores/2026-77", "owner": "MES-SYN", "public": True},
    {"id": "P-MES-04", "url": MES + "/restricted/2026-90", "owner": "MES-SYN", "public": False},
    {"id": "P-CB-01", "url": CB_ALPHA + "/tenders/cb-alpha-san-2026-03", "owner": "CB-ALPHA", "public": True},
]

MES_OFFICES = {"Garrison Engineer (Synthetic) Alpha": {"id": "MES-GE-ALPHA", "parent": "MES-CWE-NORTH"},
               "Garrison Engineer (Synthetic) Beta": {"id": "MES-GE-BETA", "parent": "MES-CWE-SOUTH"}}


def mes_invitations(office="Garrison Engineer (Synthetic) Alpha"):
    """B10.02 A building repair invitation and a sibling cleaning invitation; the change renames the first's office."""
    repair = ("Synthetic replica - public invitation\n"
              "Issuing office: %s\n"
              "Tender No: GE-ALPHA/2026-27/14\n"
              "Clause 2 Scope of work: Repair and maintenance of service buildings, roofing and internal plumbing\n"
              "Clause 5 Submission: online through the synthetic portal\n" % office)
    cleaning = ("Synthetic replica - public invitation\n"
                "Issuing office: Garrison Engineer (Synthetic) Alpha\n"
                "Tender No: GE-ALPHA/2026-27/15\n"
                "Clause 2 Scope of work: Repair and maintenance of approach roads and surface drains\n")
    return [{"id": "INV-14", "page": "P-MES-01", "text": repair}, {"id": "INV-15", "page": "P-MES-02", "text": cleaning}]


CB_BOARDS = {"Cantonment Board (Synthetic) Alpha": {"id": "CB-ALPHA", "local_area": "Alpha Cantonment (synthetic)",
                                                    "wards": ["Ward 1", "Ward 2", "Ward 3"]},
             "Cantonment Board (Synthetic) Beta": {"id": "CB-BETA", "local_area": "Beta Cantonment (synthetic)",
                                                   "wards": ["Ward 1", "Ward 2"]}}


def cantonment_tenders(extra_ward=None):
    """B10.03 Alpha and Beta sanitation tenders; the change adds one more ward to Alpha's schedule."""
    wards = "Ward 1: Sadar Bazaar area (synthetic)\n" + ("%s: added area (synthetic)\n" % extra_ward if extra_ward else "")
    alpha = ("Inviting authority: Cantonment Board (Synthetic) Alpha\nTender No: CB-ALPHA/SAN/2026/03\n"
             "Work: door-to-door sanitation and solid waste collection\n"
             "Schedule A - Sanitation service boundary\n" + wards)
    beta = ("Inviting authority: Cantonment Board (Synthetic) Beta\nTender No: CB-BETA/SAN/2026/11\n"
            "Work: drain cleaning\nSchedule B - Sanitation service boundary\nWard 2: Mall Road area (synthetic)\n")
    return [{"id": "CB-T-03", "page": "P-CB-01", "text": alpha}, {"id": "CB-T-11", "page": "P-CB-01", "text": beta}]


def defence_register(mixed=False):
    """B10.04 A permitted register of cleaning and works entries; the change mixes in an uncategorised entry."""
    rows = [{"id": "R-01", "page": "P-MES-02", "category": "cleaning", "title": "Cleaning of office blocks"},
            {"id": "R-02", "page": "P-CB-01", "category": "sanitation", "title": "Sanitation, Ward 1"},
            {"id": "R-03", "page": "P-MES-01", "category": "building-maintenance", "title": "Repair of buildings"},
            {"id": "R-04", "page": "P-MES-03", "category": "stores", "title": "Supply of stores"},
            {"id": "R-06", "page": "P-MES-02", "category": "cleaning", "title": "Cleaning of hostel blocks"}]
    if mixed:
        rows.insert(2, {"id": "R-05", "page": "P-MES-02", "category": None, "title": "Miscellaneous requirement"})
    return rows


DOCS = {("RT-MES-WORKS", "boq.pdf"): b"synthetic BOQ: repair of buildings, 14 items",
        ("RT-MES-WORKS", "nit.pdf"): b"synthetic NIT text for GE-ALPHA/2026-27/14",
        ("RT-CB-SAN", "schedule.pdf"): b"synthetic sanitation schedule, ward 1",
        ("RT-MES-STORES", "spec.pdf"): b"synthetic restricted specification body",
        ("RT-MES-RESTR", "drawing.pdf"): b"synthetic denied-route drawing body"}

DEFENCE_ROUTES = [{"route": "RT-MES-WORKS", "page": "P-MES-01", "documents": ["boq.pdf", "nit.pdf"]},
                  {"route": "RT-CB-SAN", "page": "P-CB-01", "documents": ["schedule.pdf"]},
                  {"route": "RT-MES-STORES", "page": "P-MES-02", "documents": ["spec.pdf"]}]
GROUP1_ROUTES = DEFENCE_ROUTES + [{"route": "RT-MES-RESTR", "page": "P-MES-04", "documents": ["drawing.pdf"]}]


def access_log(also=None):
    """B10.05 The access log already withholds the stores route; the change restricts one more document route."""
    rows = [{"route": "RT-MES-STORES", "restriction": "withheld: access notice restricts specification files",
             "review_date": "2027-03-01", "notice": "synthetic access notice AN-2026-09"}]
    if also:
        rows.append({"route": also, "restriction": "restricted: documents marked for authorised bidders only",
                     "review_date": "2027-02-15", "notice": "synthetic access notice AN-2026-12"})
    return rows


class FakeFetch:
    """Offline stand-in for a document fetcher that records every call it receives."""

    def __init__(self):
        self.calls = []

    def __call__(self, route, doc):
        self.calls.append((route, doc))
        return DOCS[(route, doc)]


class FakeExtract:
    """Offline stand-in for text extraction that records every body it reads."""

    def __init__(self):
        self.calls = 0

    def __call__(self, body):
        self.calls += 1
        return body.decode("utf-8")


def copy(obj):
    return deepcopy(obj)


# ---------------------------------------------------------------- group 2: health and education
HOSP_EDITION = {"legal_buyers": [
    {"id": "LEGAL-AIIMS-A", "name": "All India Institute of Medical Sciences (Synthetic) Alpha",
     "evidence": "synthetic institute act schedule row 1"},
    {"id": "LEGAL-AIIMS-B", "name": "All India Institute of Medical Sciences (Synthetic) Beta",
     "evidence": "synthetic institute act schedule row 2"},
    {"id": "LEGAL-CH-G", "name": "Central Hospital (Synthetic) Gamma", "evidence": "synthetic ministry hospital list"}],
    "offices": [
        {"id": "AIIMS-A-STORES", "name": "Stores Section, AIIMS (Synthetic) Alpha", "buyer_id": "LEGAL-AIIMS-A",
         "evidence": "synthetic Alpha contact page"},
        {"id": "AIIMS-B-STORES", "name": "Stores Section, AIIMS (Synthetic) Beta", "buyer_id": "LEGAL-AIIMS-B",
         "evidence": "synthetic Beta contact page"},
        {"id": "CH-G-PURCHASE", "name": "Purchase Cell, Central Hospital (Synthetic) Gamma", "buyer_id": "LEGAL-CH-G",
         "evidence": "synthetic hospital contact page"}]}
CAMPUS_OF = {"AIIMS-A-STORES": "Alpha main campus", "AIIMS-B-STORES": "Beta main campus",
             "CH-G-PURCHASE": "Gamma city campus"}
HOSP_UNITS = {"Stores Section, AIIMS (Synthetic) Alpha": "AIIMS-A-STORES",
              "Stores Section, AIIMS (Synthetic) Beta": "AIIMS-B-STORES",
              "Purchase Cell, Central Hospital (Synthetic) Gamma": "CH-G-PURCHASE"}


def hospital_notices(shared=False):
    """B10.06 Two AIIMS campus notices and a central hospital notice; the change puts both AIIMS on one host."""
    a = "https://aiims-notices.invalid/alpha" if shared else "https://aiims-alpha.invalid"
    b = "https://aiims-notices.invalid/beta" if shared else "https://aiims-beta.invalid"
    return [{"id": "H-A-1", "url": a + "/tenders/2026-311", "issuing_unit": "Stores Section, AIIMS (Synthetic) Alpha"},
            {"id": "H-B-1", "url": b + "/tenders/2026-311", "issuing_unit": "Stores Section, AIIMS (Synthetic) Beta"},
            {"id": "H-G-1", "url": "https://ch-gamma.invalid/tenders/2026-07",
             "issuing_unit": "Purchase Cell, Central Hospital (Synthetic) Gamma"}]


SUPPLY_AGENCIES = {"Medical Supplies Organisation (Synthetic) Central Depot": "MSO-CENTRAL",
                   "Medical Services Corporation (Synthetic) State A": "MSC-STATE-A"}
HOSPITALS = {"Hospital (Synthetic) Alpha": "HOSP-ALPHA", "Hospital (Synthetic) Beta": "HOSP-BETA",
             "Hospital (Synthetic) Gamma": "HOSP-GAMMA"}


def supply_orders(second=False):
    """B10.07 Two supply orders; the change adds a second receiving hospital to the first schedule."""
    first = ("Purchase order placed by: Medical Supplies Organisation (Synthetic) Central Depot\n"
             "Order No: MSO/PO/2026/311\nItem: sterile surgical gloves, size 7\n"
             "Consignee: Hospital (Synthetic) Alpha, Ward Block 2, Alpha City - 4000 pairs\n")
    if second:
        first += "Consignee: Hospital (Synthetic) Beta, Central Store, Beta Town - 2500 pairs\n"
    other = ("Purchase order placed by: Medical Services Corporation (Synthetic) State A\n"
             "Order No: MSC/PO/2026/88\nItem: infusion sets\n"
             "Consignee: Hospital (Synthetic) Gamma, Pharmacy Store, Gamma City - 900 units\n")
    return [{"id": "ORD-311", "text": first}, {"id": "ORD-88", "text": other}]


EDU_OFFICES = {"CU-ALPHA": "CU-ALPHA-PURCHASE", "INST-BETA": "INST-BETA-STORES"}


def edu_notices(admission=False):
    """B10.08 Two equipment and service invitations; the change inserts an admissions deadline between them."""
    rows = [{"id": "E-1", "institute": "CU-ALPHA",
             "text": "Central University (Synthetic) Alpha invites sealed bids for supply of a gas chromatography "
                     "system. Ref: CUA/PUR/2026/41. Last date 28 Dec 2026."},
            {"id": "E-3", "institute": "INST-BETA",
             "text": "Institute (Synthetic) Beta invites e-tenders for providing annual maintenance of lifts. "
                     "Ref: IB/SP/2026/09. Last date 05 Jan 2027."}]
    if admission:
        rows.insert(1, {"id": "E-2", "institute": "CU-ALPHA",
                        "text": "Central University (Synthetic) Alpha invites online applications for PhD admissions "
                                "2027. Application forms may be purchased from the admission section. "
                                "Ref: CUA/ADM/2026/7. Last date 31 Dec 2026."})
    return rows


INST = "https://inst-alpha.invalid"
INST_TERMS = {"snapshots": [{"id": "inst-alpha-terms-2026-11", "origin": INST, "url": INST + "/terms",
                             "observed_at": START, "evidence": "synthetic institute website policy, para 4",
                             "rules": [_rule("r-inst-tenders", "/tenders/", "INST-ALPHA")]}]}
PURCHASE_UNITS = {
    ("Institute (Synthetic) Alpha", "Main Campus", "Central Purchase Section"):
        {"id": "INST-A-CPS", "institution": "INST-ALPHA"},
    ("Institute (Synthetic) Alpha", "Main Campus", "Departmental Stores Section"):
        {"id": "INST-A-DSS", "institution": "INST-ALPHA"},
    ("Institute (Synthetic) Alpha", "North Campus", "Central Purchase Section"):
        {"id": "INST-A-N-CPS", "institution": "INST-ALPHA"}}


def equipment_notices(section="Central Purchase Section", signed=True):
    """B10.09 An equipment notice and a sibling; the change swaps the signing section on the same campus."""
    sign = "Signed: Assistant Registrar, %s, Institute (Synthetic) Alpha, Main Campus\n" % section if signed else ""
    first = ("Institute (Synthetic) Alpha invites bids for supply of a scanning electron microscope.\n"
             "Ref: IA/CPS/2026/52\n" + sign)
    second = ("Institute (Synthetic) Alpha invites bids for supply of laboratory fume hoods.\n"
              "Ref: IA/NC/2026/19\nSigned: Assistant Registrar, Central Purchase Section, Institute (Synthetic) Alpha, "
              "North Campus\n")
    return [{"id": "EQ-52", "url": INST + "/tenders/ia-cps-2026-52", "owner": "INST-ALPHA", "text": first},
            {"id": "EQ-19", "url": INST + "/tenders/ia-nc-2026-19", "owner": "INST-ALPHA", "text": second}]


def edu_tenders():
    """B10.10 Two neighbouring Alpha tenders and a Beta tender that reuses Alpha's printed number."""
    def t(key, inst, campus, ref):
        return {"key": key, "institution": inst, "campus": campus, "reference": ref,
                "clauses": {"4.2": [{"version": 1, "text": "three similar works in the last five years"}]}}
    return [t("T-A-117", "INST-ALPHA", "Main Campus", "PUR/2026/117"),
            t("T-A-118", "INST-ALPHA", "Main Campus", "PUR/2026/118"),
            t("T-B-117", "INST-BETA", "Beta Campus", "PUR/2026/117")]


def corrigendum(cites="PUR/2026/117"):
    """B10.10 Alpha campus corrigendum revising eligibility; the change points it at the neighbouring number."""
    return {"id": "CORR-1", "institution": "INST-ALPHA", "campus": "Main Campus", "cites": cites, "clause": "4.2",
            "text": "two similar works in the last seven years", "date": "2026-12-05"}


# ---------------------------------------------------------------- group 3: other public services
def bank_entries(sale=False):
    """B10.11 A bank branch cleaning contract and an insurer security contract; the change makes the first a sale."""
    first = ("Bank (Synthetic) Alpha, Branch 12 invites bids for providing housekeeping and cleaning services at "
             "the branch premises" if not sale else
             "Bank (Synthetic) Alpha, Branch 12 invites bids for sale of branch property (residential flat) through "
             "e-auction")
    return [{"id": "BK-01", "institution": "BANK-ALPHA", "page_section": "Tenders", "text": first},
            {"id": "IN-01", "institution": "INSURER-GAMMA", "page_section": "Tenders",
             "text": "Insurer (Synthetic) Gamma invites tenders for hiring of security services at its regional office"}]


NETWORKS = {"AL-01": {"network": "POSTAL-NATIONAL-SYN", "parent": "POST-HQ-SYN"},
            "BE-02": {"network": "POSTAL-NATIONAL-SYN", "parent": "POST-HQ-SYN"},
            "TS-07": {"network": "TELECOM-NATIONAL-SYN", "parent": "TELECOM-HQ-SYN"}}


def postal_notices(reuse=False):
    """B10.12 Two postal divisions and a telecom SSA; the change reuses Alpha's local reference in Beta."""
    beta_ref = "AL/CLN/2026/5" if reuse else "BE/STAT/2026/2"
    return [{"id": "PO-1", "text": "Office of the Senior Superintendent of Post Offices (Division code AL-01)\n"
                                   "Ref: AL/CLN/2026/5\nWork: cleaning of head post office\n"},
            {"id": "PO-2", "text": "Office of the Superintendent of Post Offices (Division code BE-02)\n"
                                   "Ref: %s\nWork: supply of stationery\n" % beta_ref},
            {"id": "TL-1", "text": "Office of the General Manager Telecom District (SSA code TS-07)\n"
                                   "Ref: TS/MNT/2026/14\nWork: maintenance of exchange buildings\n"}]


STORAGE_AGENCIES = {"Storage Agency (Synthetic) Central": "SA-CENTRAL",
                    "Food Agency (Synthetic) National": "FA-NATIONAL"}


def storage_entries(grain_lot=False):
    """B10.13 Two warehouse handling bids; the change inserts a grain sale lot beside the first."""
    rows = [{"id": "ST-1", "text": "Procuring entity: Storage Agency (Synthetic) Central\n"
                                   "Service: handling and transport at Depot Alpha (synthetic)\n"},
            {"id": "ST-3", "text": "Procuring entity: Food Agency (Synthetic) National\n"
                                   "Service: handling at Depot Beta (synthetic)\n"}]
    if grain_lot:
        rows.insert(1, {"id": "ST-2", "text": "Seller: Food Agency (Synthetic) National\n"
                                              "Open market sale of wheat, Lot 7, 500 MT\n"})
    return rows


RESEARCH_DIRECTORY = {
    "INST-WATER-A": {"department": "DEPT-WATER-SYN", "host": "water-research-alpha.invalid",
                     "citation": "synthetic official department directory p3 row 2"},
    "INST-ENV-B": {"department": "DEPT-ENV-SYN", "host": "env-research-beta.invalid",
                   "citation": "synthetic official department directory p5 row 1"}}
PARENT_LINKS = {"https://water-research-alpha.invalid/tenders"}


def research_links(own_link=False):
    """B10.14 Alpha's board is listed on its parent; the change gives Beta a board absent from its parent site."""
    return {"INST-WATER-A": "https://water-research-alpha.invalid/tenders",
            "INST-ENV-B": "https://env-research-beta.invalid/procurement" if own_link else None}


def cleaning_notice(sealed=False):
    """B10.15 A signed cleaning notice; the change switches the bid delivery instruction to sealed envelopes."""
    sub = ("Bids shall be submitted in sealed envelopes at the Office of the Executive Engineer, Public Health "
           "Division (synthetic), by 2026-12-30 15:00 IST." if sealed else
           "Bids shall be submitted online through the synthetic e-procurement portal by 2026-12-30 15:00 IST.")
    return {"id": "CL-88", "text": "Issuing authority: Municipal Services Office (Synthetic) Delta, Public Health "
                                   "Division\nRef: MSD/PH/2026/88\nWork: comprehensive cleaning of public buildings\n"
                                   "Submission: %s\nSigned: Executive Engineer, Public Health Division\n" % sub}


CLEANING_ANNEX = {"id": "CL-88-ANNEX-I", "text": "Annexure I - Service locations\n1. Civic Centre (synthetic)\n"
                                                "2. Ward Office 4 (synthetic)\n3. Dispensary block (synthetic)\n"}
