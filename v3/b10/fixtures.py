"""B10 synthetic fixtures: every name, host, reference, date and count is a synthetic replica, never an observation."""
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


# ---------------------------------------------------------------- group 4: independent authorities
CPPP = "https://cppp.invalid"
CG = "https://commission-gamma.invalid"
CHANNELS = {"cppp.invalid": "CPPP"}
AUTHORITY_REGISTRY = {"Registrar General, High Court (Synthetic) of Alpha": "COURT-HC-ALPHA",
                      "Registrar, District Court (Synthetic) Beta": "COURT-DC-BETA",
                      "Secretary, Constitutional Commission (Synthetic) Gamma": "CONST-GAMMA"}


def court_invitations(both_on_portal=False, constitutional=None):
    """B10.16 A High Court registry on CPPP and a district registry on its own site; the change moves both to CPPP."""
    beta = CPPP + "/tenders/dc-beta-2026-4" if both_on_portal else "https://dc-beta.invalid/tenders/2026-4"
    rows = [{"id": "CI-1", "url": CPPP + "/tenders/hc-alpha-2026-21",
             "text": "Invitation issued by: Registrar General, High Court (Synthetic) of Alpha\n"
                     "Work: annual maintenance of court complex lifts\n"},
            {"id": "CI-2", "url": beta, "text": "Invitation issued by: Registrar, District Court (Synthetic) Beta\n"
                                                "Work: hiring of housekeeping services\n"}]
    if constitutional:
        where = CPPP + "/tenders/cg-2026-7" if constitutional == "cppp" else CG + "/tenders/cg-2026-7"
        rows.append({"id": "CI-3", "url": where,
                     "text": "Invitation issued by: Secretary, Constitutional Commission (Synthetic) Gamma\n"
                             "Work: supply of record storage compactors\n"})
    return rows


def regulator_docs(closing=False):
    """B10.17 A consultation paper and a supplier invitation; the change adds a fixed closing date to the paper."""
    paper = "The Regulatory Commission (Synthetic) Delta invites comments from stakeholders on the draft tariff regulations."
    if closing:
        paper += " Comments must reach the Commission by 2027-01-15 17:00."
    return [{"id": "REG-01", "issuer": "REG-DELTA", "text": paper},
            {"id": "REG-02", "issuer": "REG-DELTA",
             "text": "The Regulatory Commission (Synthetic) Delta invites bids for providing data-centre maintenance "
                     "services; the contract will be awarded to the lowest evaluated bidder; last date 2026-12-29 15:00."}]


SOCIETY_NAME = "Society (Synthetic) for Rural Health Alpha"
SOCIETIES = {SOCIETY_NAME: {"id": "SOC-RHA", "sponsor": "DEPT-HEALTH-SYN", "sponsor_host": "health-dept.invalid"}}
SOCIETY_TEXT = ("Tender ID: SRHA/2026/12\nWork: hiring of mobile health unit vehicles\n"
                "For and on behalf of " + SOCIETY_NAME + "\n")
SOCIETY_TENDER = {"id": "SOC-T-12", "legal_name": SOCIETY_NAME, "text": SOCIETY_TEXT}


def society_reposts(sponsor_logo=False):
    """B10.18 A sponsor repost and an unrelated sponsor notice; the change swaps the repost logo to the sponsor's."""
    return [{"id": "RP-1", "url": "https://health-dept.invalid/notices/srha-2026-12",
             "logo": "DEPT-HEALTH-SYN" if sponsor_logo else "SOC-RHA", "text": SOCIETY_TEXT},
            {"id": "RP-2", "url": "https://health-dept.invalid/notices/dh-2026-40", "logo": "DEPT-HEALTH-SYN",
             "text": "Tender ID: DH/2026/40\nWork: supply of cold chain boxes\n"
                     "For and on behalf of Department of Health (Synthetic)\n"}]


GRANT_INSTITUTIONS = {"Institute (Synthetic) Epsilon": "INST-EPS"}
FUNDERS = {"Funding Agency (Synthetic) Zeta": "FA-ZETA", "Funding Agency (Synthetic) Eta": "FA-ETA"}


def grant_invitations(funder="Funding Agency (Synthetic) Zeta"):
    """B10.19 A grant-funded purchase and an unfunded sibling; the change swaps the funder, not the signer."""
    return [{"id": "GR-1", "text": "Institute (Synthetic) Epsilon invites bids for supply of a cryogenic storage system.\n"
                                   "Clause 1.3 Funding: This purchase is funded under a research grant from %s "
                                   "(sanction no. GRANT/2026/55)\nSigned: Registrar, Institute (Synthetic) Epsilon\n"
                                   % funder},
            {"id": "GR-2", "text": "Institute (Synthetic) Epsilon invites bids for supply of office furniture.\n"
                                   "Signed: Registrar, Institute (Synthetic) Epsilon\n"}]


CG_TERMS = {"snapshots": [{"id": "cg-terms-2026-11", "origin": CG, "url": CG + "/terms", "observed_at": START,
                           "evidence": "synthetic commission website policy, para 1",
                           "rules": [_rule("r-cg-tenders", "/tenders/", "CONST-GAMMA")]}]}
CG_NOTICES = [{"id": "CG-N-7", "url": CG + "/tenders/cg-2026-7", "owner": "CONST-GAMMA", "reference": "CG/ADM/2026/7",
               "date": "2026-11-25", "unit": "Administration Wing"},
              {"id": "CG-N-3", "url": CG + "/tenders/cg-2026-3", "owner": "CONST-GAMMA", "reference": "CG/IT/2026/3",
               "date": "2026-11-20", "unit": "IT Wing"}]


def cg_board(unit="Administration Wing"):
    """B10.20 The authority's own board; the change keeps the reference but gives the entry another unit."""
    return [{"id": "BRD-1", "reference": "CG/ADM/2026/7", "date": "2026-11-25", "unit": unit},
            {"id": "BRD-2", "reference": "CG/IT/2026/3", "date": "2026-11-20", "unit": "IT Wing"}]


# ---------------------------------------------------------------- group 5: national gap review
MINISTRY_LIST = {"edition": "2026-11-30", "source": "synthetic ministry roster of attached and autonomous bodies",
                 "rows": [{"id": "MIN-ATT-1", "name": "Attached Office (Synthetic) One", "kind": "attached-office"},
                          {"id": "SOC-SMALL-1", "name": "Small Research Society (Synthetic)", "kind": "society"},
                          {"id": "AB-2", "name": "Autonomous Board (Synthetic) Two", "kind": "autonomous-board"}]}
AUTONOMOUS_LIST = {"edition": "2026-11-28", "source": "synthetic autonomous body list",
                   "rows": [{"id": "SOC-SMALL-1", "name": "Small Research Society (Synthetic)", "kind": "society"},
                            {"id": "AB-2", "name": "Autonomous Board (Synthetic) Two", "kind": "autonomous-board"},
                            {"id": "AB-3", "name": "Autonomous Trust (Synthetic) Three", "kind": "trust"}]}


def ministry_search(drop=None):
    """B10.21 Dated ministry search results; the change removes one listed society from them."""
    return {"run": "2026-12-01", "source": "synthetic ministry search results",
            "ids": [i for i in ("MIN-ATT-1", "SOC-SMALL-1", "AB-2") if i != drop]}


def clippings(second_edition=False):
    """B10.22 A Hindi placement and an English placement; the change adds an Urdu edition of the same title."""
    rows = [{"id": "CLIP-1", "publication": "Dainik (Synthetic) Prabhat", "edition": "Alpha City", "district": "Alpha",
             "language": "hi", "issue_date": "2026-11-20", "page": 7, "pr_department": "DIPR-SYN-A",
             "pr_number": "DIPR/2026/1187", "issuer_printed": "Executive Engineer, Rural Works Division (Synthetic) Alpha",
             "reference": "RWD-A/2026/31", "deadline": "2026-12-10 15:00",
             "text": "synthetic replica: e-tender RWD-A/2026/31, rural road repair, bids by 10.12.2026 15:00"},
            {"id": "CLIP-3", "publication": "Morning (Synthetic) Herald", "edition": "Alpha City", "district": "Alpha",
             "language": "en", "issue_date": "2026-11-22", "page": 11, "pr_department": "DIPR-SYN-A",
             "pr_number": "DIPR/2026/1190", "issuer_printed": "Block Development Office (Synthetic) Kappa",
             "reference": "BDO-K/2026/4", "deadline": "2026-12-12 14:00",
             "text": "synthetic replica: sealed quotations BDO-K/2026/4, hand pump repair, by 12.12.2026 14:00"}]
    if second_edition:
        rows.insert(1, {"id": "CLIP-2", "publication": "Dainik (Synthetic) Prabhat", "edition": "Beta Town",
                        "district": "Beta", "language": "ur", "issue_date": "2026-11-21", "page": 5,
                        "pr_department": "DIPR-SYN-A", "pr_number": "DIPR/2026/1192",
                        "issuer_printed": "Executive Engineer, Rural Works Division (Synthetic) Alpha",
                        "reference": "RWD-A/2026/31", "deadline": "2026-12-10 15:00",
                        "text": "synthetic replica (Urdu edition): e-tender RWD-A/2026/31, bids by 10.12.2026 15:00"})
    return rows


PRINT_ISSUERS = {"Executive Engineer, Rural Works Division (Synthetic) Alpha": "RWD-ALPHA",
                 "Block Development Office (Synthetic) Kappa": "BDO-KAPPA"}


def issuer_registers(confirmed=True):
    """B10.23 The Rural Works Division's own dated register; the group change withholds that confirmation."""
    rows = [{"tender_id": "RWD-A-2026-31", "reference": "RWD-A/2026/31", "pr_numbers": ["DIPR/2026/1187",
                                                                                        "DIPR/2026/1192"],
             "lots": ["1"]}] if confirmed else []
    return {"RWD-ALPHA": {"edition": "2026-11-19", "source": "synthetic issuer tender register", "rows": rows}}


def web_corrections(extension=False):
    """B10.23 An aggregator echo of a date change; the change adds the issuer's online-only extension after print."""
    rows = [{"id": "WEB-AGG-1", "tender_id": "RWD-A-2026-31", "source": "aggregator", "published": "2026-11-25",
             "channel": "web-only", "deadline": "2026-12-20 15:00"}]
    if extension:
        rows.append({"id": "WEB-ISS-1", "tender_id": "RWD-A-2026-31", "source": "issuer", "published": "2026-11-27",
                     "channel": "web-only", "deadline": "2026-12-17 15:00"})
    return rows


OFFICIAL = [{"tender_id": "RWD-A-2026-31", "issuer": "RWD-ALPHA", "reference": "RWD-A/2026/31", "lots": ["1"]},
            {"tender_id": "WRD-B-2026-77", "issuer": "WRD-BETA", "reference": "WRD-B/2026/77", "lots": ["1", "2"]},
            {"tender_id": "PHD-C-2026-12", "issuer": "PHD-GAMMA", "reference": "PHD-C/2026/12", "lots": ["1"]}]
EXISTING = {"WRD-B-2026-77"}


def route_leads(one_bid=False):
    """B10.24 Press, agency and offline leads; the change feeds one official bid through all three routes."""
    rows = [{"id": "PL-1", "route": "press", "issuer": "RWD-ALPHA", "reference": "RWD-A/2026/31", "lot": "1"},
            {"id": "AG-1", "route": "agency", "issuer": "WRD-BETA", "reference": "WRD-B/2026/77", "lot": "2"},
            {"id": "OF-1", "route": "offline", "issuer": "BDO-KAPPA", "reference": "BDO-K/2026/4", "lot": "1"}]
    if one_bid:
        rows += [{"id": "PL-2", "route": "press", "issuer": "PHD-GAMMA", "reference": "PHD-C/2026/12", "lot": "1"},
                 {"id": "AG-2", "route": "agency", "issuer": "PHD-GAMMA", "reference": "PHD-C / 2026 / 12", "lot": "1"},
                 {"id": "OF-2", "route": "offline", "issuer": "PHD-GAMMA", "reference": "PHD-C/2026/12", "lot": "1"}]
    return rows


INACCESSIBLE = [{"edition_id": "ED-UR-DELTA", "publication": "Dainik (Synthetic) Prabhat", "language": "ur",
                 "district": "Delta", "reason": "e-paper archive behind subscription"},
                {"edition_id": "ED-HI-GAMMA", "publication": "Lok (Synthetic) Vani", "language": "hi",
                 "district": "Gamma", "reason": "no archive for issues before 2026-12-01"}]


def gap_reviews(drop_quote=None):
    """B10.25 Review rows for each blocked edition; the change removes one licence quote."""
    rows = {"ED-UR-DELTA": {"owner": "source-desk lead (role)", "next_action": "request e-paper licence terms",
                           "due": "2027-01-15", "licence_cost": {"amount_inr": 18000, "period": "year",
                                                                 "quote_ref": "synthetic quote Q-2026-11"}},
            "ED-HI-GAMMA": {"owner": "coverage reviewer (role)", "next_action": "ask publisher for archive access",
                            "due": "2027-01-31", "licence_cost": {"amount_inr": 9600, "period": "year",
                                                                  "quote_ref": "synthetic quote Q-2026-14"}}}
    if drop_quote:
        rows[drop_quote] = dict(rows[drop_quote], licence_cost=None)
    return rows


def campus_feed(admission=False):
    """B10-2 An institute feed on its permitted tenders path; the change posts an admission notice there too."""
    rows = [{"id": "G-EQ-52", "institute": "INST-ALPHA", "url": INST + "/tenders/ia-cps-2026-52", "owner": "INST-ALPHA",
             "text": equipment_notices()[0]["text"]}]
    if admission:
        rows.append({"id": "G-ADM-3", "institute": "INST-ALPHA", "url": INST + "/tenders/ia-adm-2026-3",
                     "owner": "INST-ALPHA",
                     "text": "Institute (Synthetic) Alpha invites applications for M.Tech admissions 2027.\n"
                             "Ref: IA/ADM/2026/3\nLast date 2026-12-31\n"
                             "Signed: Assistant Registrar, Academic Section, Institute (Synthetic) Alpha, Main Campus\n"})
    return rows


def campus_corrigenda(admission=False):
    """B10-2 The eligibility corrigendum; the change adds a date notice citing the admission reference."""
    rows = [corrigendum()]
    if admission:
        rows.append(dict(corrigendum("IA/ADM/2026/3"), id="CORR-ADM", text="admission last date extended"))
    return rows


CAMPUS_OFFICES = {"INST-ALPHA": "INST-A-CPS"}
