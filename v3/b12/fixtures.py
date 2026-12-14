"""B12 synthetic fixtures: every name, host, reference, date and count is a synthetic replica, never an observation."""
from calendar import monthrange

SYNTHETIC = True
EPROC = "https://ap-eproc.invalid"
S, E = "2026-11-01T09:00:00Z", "2027-11-01T00:00:00Z"
T1, T2, T3 = "1007468", "1006192", "993206"  # public portal IDs quoted by the spec, used as synthetic replicas

# ---------------------------------------------------------------- group 1: state and delegated buyers
HEADINGS = [("H01", "Agriculture; Cooperation"), ("H02", "Animal Husbandry; Fisheries"), ("H03", "Law"),
            ("H04", "Home"), ("H05", "Energy"), ("H06", "Finance"), ("H07", "Health, Medical and Family Welfare"),
            ("H08", "School Education; Higher Education"), ("H09", "Panchayat Raj; Rural Development"),
            ("H10", "Municipal Administration and Urban Development"), ("H11", "Water Resources"),
            ("H12", "Transport, Roads and Buildings"), ("H13", "Consumer Affairs, Food and Civil Supplies"),
            ("H14", "Revenue"), ("H15", "Industries and Commerce"), ("H16", "Social Welfare; Tribal Welfare"),
            ("H17", "Legislature")]


def volume(shared_law_home=False):
    """B12.01 A 17-line synthetic Volume III; the change puts Law and Home on one shared line H03."""
    lines = [{"code": c, "text": t} for c, t in HEADINGS]
    if shared_law_home:
        lines = [{"code": "H03", "text": "Law; Home"} if r["code"] == "H03" else r for r in lines if r["code"] != "H04"]
    return {"source": "AP01-SYN", "edition": "SYN-BUDGET-2026-27-VOL-III", "synthetic": True, "headings": lines}


DEPT_OF = {"Agriculture": "AGRI", "Cooperation": "AGRI", "Animal Husbandry": "AHDF", "Fisheries": "AHDF",
           "Law": "LAW", "Home": "HOME", "Energy": "ENERGY", "Finance": "FIN",
           "Health, Medical and Family Welfare": "HMFW", "School Education": "SE", "Higher Education": "HE",
           "Panchayat Raj": "PRRD", "Rural Development": "PRRD",
           "Municipal Administration and Urban Development": "MAUD", "Water Resources": "WR",
           "Transport, Roads and Buildings": "TRB", "Consumer Affairs, Food and Civil Supplies": "CAFCS",
           "Revenue": "REV", "Industries and Commerce": "IND", "Social Welfare": "SW", "Tribal Welfare": "TW"}


def allocation(treasury=False):
    """B12.02 Synthetic dated allocation order; the change allocates a treasury line to its directorate."""
    entries = [{"function": f, "dept": d} for f, d in DEPT_OF.items()]
    if treasury:
        entries.append({"function": "Treasuries and Accounts", "dept": "DTA"})
    return {"order": "SYN-GO-ALLOC-2026-01", "effective": "2026-04-01", "entries": entries}


_CODES = [("AGRI", "Commissionerate of Agriculture"), ("AHDF", "Directorate of Animal Husbandry"),
          ("LAW", "Law Department Purchase Cell"), ("HOME", "Police Purchase Committee"),
          ("ENERGY", "APGENCO"), ("ENERGY", "APPDCL"), ("HMFW", "APMSIDC"), ("SE", "Samagra Shiksha State Office"),
          ("HE", "Commissionerate of Collegiate Education"), ("PRRD", "Zilla Parishad Guntur"),
          ("MAUD", "APCRDA"), ("MAUD", "Guntur Municipal Corporation"),
          ("MAUD", "Mangalagiri Tadepalli Municipal Corporation"), ("WR", "Water Resources Circle Guntur"),
          ("TRB", "Roads and Buildings Circle Vijayawada"), ("CAFCS", "APSCSCL"),
          ("REV", "Collectorate Krishna"), ("IND", "APIIC"), ("SW", "Social Welfare Residential Society"),
          ("TW", "Tribal Welfare Engineering Wing")]
EXPORT = {"id": "SYN-BUYER-EXPORT-2026-11", "synthetic": True,
          "codes": [{"code": "APB-%02d" % (i + 1), "dept": d, "office": o} for i, (d, o) in enumerate(_CODES)]}
ON = "2026-11-30"
TREASURY_ROW = {"id": "AP01-SYN/APX-2#treasuries-and-accounts", "source": "AP01-SYN/APX-2",
                "function": "Treasuries and Accounts", "line": "Treasuries and Accounts"}

DELEGATIONS = [{"order": "SYN-GO-HMFW-12", "agency": "APMSIDC", "for": "HMFW", "from": "2025-04-01"},
               {"order": "SYN-GO-SE-04", "agency": "Samagra Shiksha State Office", "for": "SE", "from": "2025-06-01"},
               {"order": "SYN-GO-CS-09", "agency": "APSCSCL", "for": "CAFCS", "from": "2024-04-01"}]


def rate_contracts(second_school=False):
    """B12.03 Three statewide rate contracts; the change adds a second education consignee to the school one."""
    school = [{"unit": "KGBV Tenali (synthetic)", "dept": "SE"}]
    if second_school:
        school.append({"unit": "Model School Repalle (synthetic)", "dept": "SE"})
    return [{"id": "RC-1", "ref": "SYN/APMSIDC/RC/2026/07", "issuer": "APMSIDC", "item": "essential medicines",
             "clause": {"no": "3", "order": "SYN-GO-HMFW-12"},
             "consignees": [{"unit": "District Hospital Guntur (synthetic)", "dept": "HMFW"},
                            {"unit": "Area Hospital Tenali (synthetic)", "dept": "HMFW"}]},
            {"id": "RC-2", "ref": "SYN/SS/RC/2026/02", "issuer": "Samagra Shiksha State Office",
             "item": "school furniture", "clause": {"no": "5", "order": "SYN-GO-SE-04"}, "consignees": school},
            {"id": "RC-3", "ref": "SYN/APSCSCL/RC/2026/11", "issuer": "APSCSCL", "item": "fortified rice bags",
             "clause": {"no": "2", "order": "SYN-GO-CS-09"},
             "consignees": [{"unit": "MLS Point Vijayawada (synthetic)", "dept": "CAFCS"}]}]


RELATIONS = [{"station": "SYN-TPS-A", "company": "APGENCO", "from": "2010-04-01", "to": None},
             {"station": "SYN-TPS-B", "company": "APGENCO", "from": "2010-04-01", "to": None},
             {"station": "SYN-TPS-P", "company": "APPDCL", "from": "2015-08-01", "to": None},
             {"station": "SYN-TPS-P", "company": "APGENCO", "from": "2008-01-01", "to": "2015-07-31"}]
P_PKG = "SYN-APPDCL-PKG-31"
COVERS = {"COV-" + T1: {"text": "Synthetic replica cover\nIssued by: APGENCO\nStation: SYN-TPS-A\n"},
          "COV-" + T2: {"text": "Synthetic replica cover\nIssued by: APGENCO\nStation: SYN-TPS-B\n", "control": "AP09"},
          "COV-P31": {"text": "Synthetic replica cover\nIssued by: APPDCL\nStation: SYN-TPS-P\n"}}


def power_listing(appdcl_heading="APPDCL"):
    """B12.04 A group listing of three packages; the change files the APPDCL package under an APGENCO heading."""
    return [{"package": T1, "heading": "APGENCO", "station": "SYN-TPS-A", "date": "2025-11-20", "cover": "COV-" + T1},
            {"package": T2, "heading": "APGENCO", "station": "SYN-TPS-B", "date": "2025-10-02", "cover": "COV-" + T2},
            {"package": P_PKG, "heading": appdcl_heading, "station": "SYN-TPS-P", "date": "2025-11-05",
             "cover": "COV-P31"}]


JUR_ORDERS = [{"office": "Guntur Municipal Corporation", "code": "JUR-ULB-GNT", "order": "SYN-GO-MA-101",
               "from": "2015-01-01", "to": None},
              {"office": "Mangalagiri Tadepalli Municipal Corporation", "code": "JUR-ULB-MTMC",
               "order": "SYN-GO-MA-245", "from": "2021-03-18", "to": None},
              {"office": "APCRDA", "code": "JUR-DA-CRDA", "order": "SYN-GO-MA-207", "from": "2014-12-30", "to": None},
              {"office": "Zilla Parishad Guntur", "code": "JUR-ZP-GNT", "order": "SYN-GO-PR-033",
               "from": "2006-08-01", "to": None},
              {"office": "Collectorate Krishna", "code": "JUR-DIST-KRI", "order": "SYN-GO-REV-411",
               "from": "2022-04-04", "to": None}]
PLACES = {"Tadepalli": "JUR-ULB-MTMC", "Amaravati": "JUR-DA-CRDA", "Guntur": "JUR-ULB-GNT", "Tenali": "JUR-ZP-GNT",
          "Machilipatnam": "JUR-DIST-KRI"}


def local_notices(address="Ward 7, Tadepalli"):
    """B12.05 Four local notices; the change rewrites only the first notice's project address."""
    return [{"id": "LN-1", "issuer": "Mangalagiri Tadepalli Municipal Corporation", "date": "2026-11-10",
             "address": address},
            {"id": "LN-2", "issuer": "APCRDA", "date": "2026-11-12", "address": "Seed access road, Amaravati"},
            {"id": "LN-3", "issuer": "Zilla Parishad Guntur", "date": "2026-11-14", "address": "Mandal office, Tenali"},
            {"id": "LN-4", "issuer": "Collectorate Krishna", "date": "2026-11-16", "address": "Collectorate, Machilipatnam"}]


# ---------------------------------------------------------------- group 2: direct AP eProcurement
AT_UTC = "2026-12-01T05:00:00Z"


def eproc_terms(listing_rule=True):
    """B12.06 Synthetic usage terms: public listing pages may be extracted; the daily export has no grant."""
    rules = [{"id": "r-ap-public", "action": "extract", "path": "/public/", "owner": "AP-EPROC", "class": "notice",
              "effect": "allow", "start": S, "end": E}] if listing_rule else []
    return {"snapshots": [{"id": "ap-eproc-terms-2026-11", "origin": EPROC, "url": EPROC + "/terms", "observed_at": S,
                           "evidence": "synthetic portal terms of use, para 2", "rules": rules}]}


LISTING_ROWS = [(T1, "SYN-TPS-A"), ("SYN-1007475", "SYN-TPS-A"), (T2, "SYN-TPS-B")]
LOGIN_FORM = ('<html><body><form action="/login" method="post"><input name="user">'
              '<input type="password" name="pass"><button>Sign in</button></form></body></html>')


def listing_response(login=False, rows=None):
    """B12.06 A synthetic public list response; the change replaces it with a login form."""
    body = LOGIN_FORM if login else "<table>%s</table>" % "".join(
        '<tr data-tender="%s" data-station="%s"><td>synthetic</td></tr>' % r for r in (rows or LISTING_ROWS))
    return {"id": "AP02-SYN-LIST", "url": EPROC + "/public/tenders", "status": 200, "observed_at": "2026-12-01T10:30",
            "body": body}


EXPORT_RESPONSE = {"id": "AP02-SYN-EXPORT", "url": EPROC + "/export/daily", "status": 200,
                   "observed_at": "2026-12-01T10:35",
                   "body": '<table><tr data-tender="%s" data-station="SYN-TPS-A"><td>x</td></tr></table>' % T1}


def bound_captures(drop_last=False):
    """B12.07 Two category captures; the change removes the last visible Works ID."""
    works = [T1, "SYN-1007475", "SYN-1007502"]
    return [{"category": "Works", "observed_at": "2026-12-01T10:30", "ids": works[:-1] if drop_last else works,
             "enabled": ["buyer", "district", "stage", "pagination"],
             "controls": {"buyer": "APGENCO", "district": "NTR", "stage": "Bid Submission", "page_size": 10,
                          "last_page": 1}},
            {"category": "Services", "observed_at": "2026-12-01T10:32", "ids": [T2, "SYN-1006230", "SYN-1006288"],
             "enabled": ["buyer", "district", "stage", "pagination"],
             "controls": {"buyer": "APGENCO", "district": "YSR Kadapa", "stage": "Bid Submission", "page_size": 10,
                          "last_page": 1}}]


INDEPENDENT = {"Works": {"observed_at": "2026-12-01T10:50", "first": T1, "last": "SYN-1007502",
                         "source": "synthetic dated issuer list W-2026-12-01"},
               "Services": {"observed_at": "2026-12-01T10:55", "first": T2, "last": "SYN-1006288",
                            "source": "synthetic dated issuer list S-2026-12-01"}}
TITLE = "Annual maintenance of coal handling plant (synthetic)"


def portal_rows(same_label=False):
    """B12.08 Two portal rows with the same title; the change gives both the bare group buyer label."""
    return [{"portal_id": T1, "label": "APGENCO" if same_label else "APGENCO/SYN-TPS-A", "station": "SYN-TPS-A",
             "work_ref": "SYN/TPS-A/CHP/2025-26/14", "fy": "2025-26", "title": TITLE},
            {"portal_id": T2, "label": "APGENCO" if same_label else "APGENCO/SYN-TPS-B", "station": "SYN-TPS-B",
             "work_ref": "SYN/TPS-B/CHP/2025-26/09", "fy": "2025-26", "title": TITLE}]


SOURCE_FILES = {T1: {"station": "SYN-TPS-A", "work_ref": "SYN/TPS-A/CHP/2025-26/14", "fy": "2025-26"},
                T2: {"station": "SYN-TPS-B", "work_ref": "SYN/TPS-B/CHP/2025-26/09", "fy": "2025-26"}}


def schedule(download_end="14/12/2025 11:00 AM", drop_close=False):
    """B12.09 A synthetic AP07-style schedule for 1007468; the change moves the download cutoff."""
    rows = [("Document Download Start Date", "20/11/2025 10:00 AM"), ("Document Download End Date", download_end),
            ("Bid Submission Closing Date", "14/12/2025 06:00 PM"),
            ("Physical Submission Last Date", "15/12/2025 03:00 PM"),
            ("Technical Bid Opening Date", "16/12/2025 11:30 AM"), ("Price Bid Opening Date", "To be intimated"),
            ("Bid Validity", "180 days")]
    return [r for r in rows if not (drop_close and r[0].startswith("Bid Submission"))]


def listing_rows(blank_second=False):
    """B12.10 Four listing rows with detail and amendment links; the change blanks the second row's station."""
    return [{"portal_id": T1, "station": "SYN-TPS-A", "detail": EPROC + "/public/detail/" + T1,
             "amendment": EPROC + "/public/amendment/" + T1},
            {"portal_id": T2, "station": "" if blank_second else "SYN-TPS-B", "detail": EPROC + "/public/detail/" + T2,
             "amendment": None},
            {"portal_id": T3, "station": "", "detail": EPROC + "/public/detail/" + T3,
             "amendment": EPROC + "/public/amendment/" + T3},
            {"portal_id": "SYN-1007475", "station": "", "detail": EPROC + "/public/detail/SYN-1007475",
             "amendment": None}]


LINKED = {T2: {"doc": "AP10-SYN", "station": "SYN-TPS-B"}, T3: {"doc": "AP08-SYN", "station": "SYN-HPS-C"},
          "SYN-1007475": {"doc": "DET-SYN-75", "station": None}}


# ---------------------------------------------------------------- group 3: station and district files
def pdf(clauses, producer="SYN-WRITER 1.0", created="2025-11-20"):
    """B12 A synthetic PDF-like byte string: metadata lines then numbered operative clauses."""
    head = "%%PDF-1.4 synthetic replica\n%%Producer: {}\n%%Created: {}\n".format(producer, created)
    return (head + "".join("Clause %s: %s\n" % kv for kv in clauses)).encode("utf-8")


INVITE_1007468 = pdf([("1", "Annual maintenance of coal handling plant, SYN-TPS-A"),
                      ("4", "Bid submission closing: 14/12/2025 06:00 PM"), ("7", "Earnest money: as per schedule")])
REVISED_1007468 = pdf([("1", "Annual maintenance of coal handling plant, SYN-TPS-A"),
                       ("4", "Bid submission closing: 22/12/2025 06:00 PM"), ("7", "Earnest money: as per schedule")],
                      created="2025-12-10")
INVITE_1006192 = pdf([("1", "Annual maintenance of coal handling plant, SYN-TPS-B"),
                      ("4", "Bid submission closing: 10/11/2025 05:00 PM")], created="2025-10-02")
INVITE_993206 = pdf([("1", "Overhaul of unit auxiliaries, SYN-HPS-C"),
                     ("4", "Bid submission closing: 05/09/2025 03:00 PM")], created="2025-08-01")
REVISED_993206 = pdf([("1", "Overhaul of unit auxiliaries, SYN-HPS-C"),
                      ("4", "Bid submission closing: 19/09/2025 03:00 PM")], created="2025-09-01")


def link_observations(same_pdf=False):
    """B12.11 Invitation and amendment link responses; the change serves the same 1007468 PDF from the second URL."""
    return [{"url": EPROC + "/public/detail/" + T1, "role": "invitation", "portal_id": T1, "body": INVITE_1007468},
            {"url": EPROC + "/public/amendment/" + T1, "role": "amendment", "portal_id": T1,
             "body": INVITE_1007468 if same_pdf else REVISED_1007468},
            {"url": EPROC + "/public/detail/" + T2, "role": "invitation", "portal_id": T2, "body": INVITE_1006192}]


DETAILS_SHEET = {"doc": "AP10-SYN", "portal_id": T2, "work_ref": "SYN/TPS-B/CHP/2025-26/09", "estimate": "₹0"}
CONTROL_COVER = {"doc": "AP09-SYN", "work_ref": "SYN/TPS-B/CHP/2025-26/09"}


def second_file(metadata_changed=False):
    """B12.12 The 1006192 second file; the change rewrites its metadata and keeps every clause."""
    if metadata_changed:
        return pdf([("1", "Annual maintenance of coal handling plant, SYN-TPS-B"),
                    ("4", "Bid submission closing: 10/11/2025 05:00 PM")], producer="SYN-SCANNER 7.2",
                   created="2025-10-09")
    return INVITE_1006192


AS_OF = "2026-12-01T10:00"
CRDA_INVITES = [["SYN-CRDA-T%d" % i, "Synthetic capital works package %d" % i, close] for i, close in
                enumerate(["2026-11-20T15:00", "2026-11-28T15:00", "2026-12-05T15:00", "2026-12-10T15:00",
                           "2026-12-18T15:00"], start=1)]


def crda_page(bidder_column=False):
    """B12.13 An APCRDA notifications page with an invitations table and a 32-row awards table."""
    cols = ["Package No", "Name of Work", "Agreement Date"] + (["Successful Bidder"] if bidder_column else [])
    awards = [["SYN-CRDA-P%02d" % i, "Synthetic road package %d" % i, "2026-0%d-15" % (1 + i % 9)]
              + (["SYN Contractor %d" % (i % 7)] if bidder_column else []) for i in range(1, 33)]
    return [{"kind": "heading", "text": "Tender Notifications"},
            {"kind": "table", "id": "TBL-INV", "columns": ["Tender ID", "Name of Work", "Bid Submission End"],
             "rows": CRDA_INVITES},
            {"kind": "heading", "text": "Award of Contracts"},
            {"kind": "table", "id": "TBL-AWD", "columns": cols, "rows": awards}]


KNOWN_KRISHNA = {"KRI-SYN-2026-041": {"state": "open", "first_seen": "2026-11-20"},
                 "KRI-SYN-2026-044": {"state": "open", "first_seen": "2026-11-24"},
                 "KRI-SYN-2026-012": {"state": "closed", "first_seen": "2026-04-03"},
                 "KRI-SYN-2026-031": {"state": "closed", "first_seen": "2026-06-10"}}


def krishna_pages():
    """B12.14 Ten dated synthetic archive pages (November back to February), three IDs each."""
    pages = []
    for n in range(10):
        month = 11 - n
        ids = ["KRI-SYN-2026-%03d" % (100 - 3 * n - k) for k in range(3)]
        pages.append({"page": n + 1, "from": "2026-%02d-01" % month,
                      "to": "2026-%02d-%02d" % (month, monthrange(2026, month)[1]), "ids": ids})
    pages[5]["ids"][1] = "KRI-SYN-2026-031"
    pages[7]["ids"][0] = "KRI-SYN-2026-012"
    return pages


KRISHNA_COPIES = {"KRI-SYN-2026-012": {"doc": "ISS-SYN-012", "date": "2026-04-03"},
                  "KRI-SYN-2026-031": {"doc": "ISS-SYN-031", "date": "2026-06-10"},
                  "KRI-SYN-2026-100": {"doc": "ISS-SYN-100", "date": "2026-10-30"}}


def krishna_current(empty=False):
    """B12.14 The current Krishna category view; the change returns it empty."""
    return [] if empty else ["KRI-SYN-2026-041", "KRI-SYN-2026-044", "KRI-SYN-2026-050"]


SAND = ("Synthetic replica - sealed request\nDate: 15/10/2024\nTo: Executive Engineer (synthetic), Krishna district\n"
        "Sealed proposals for sand transport services to be delivered by hand or registered post\n"
        "Last date and time: 25/10/2024 03:00 PM\n")
CURRENT_SEALED = ("Synthetic replica - sealed request\nDate: 28/11/2026\nTo: Deputy Executive Engineer (synthetic), "
                  "Machilipatnam\nSealed quotations for borewell flushing to be delivered by hand only\n"
                  "Last date and time: 18/12/2026 11:00 AM\n")


def sealed(sand_listed="archive"):
    """B12.15 The archived October 2024 sand request and a current sealed request; the change lists the sand one."""
    return [{"id": "SYN-SAND-2024-10", "text": SAND, "listed_in": sand_listed},
            {"id": "SYN-SEALED-2026-11", "text": CURRENT_SEALED, "listed_in": "current"}]


def group3_observations():
    """B12-3 1007468 served identically from two URLs and 993206 with a clause-changing amendment."""
    return link_observations(same_pdf=True)[:2] + [
        {"url": EPROC + "/public/detail/" + T3, "role": "invitation", "portal_id": T3, "body": INVITE_993206},
        {"url": EPROC + "/public/amendment/" + T3, "role": "amendment", "portal_id": T3, "body": REVISED_993206}]


# ---------------------------------------------------------------- group 4: package and language checks
ORIGINAL_993206 = {"id": "SIGNED-993206", "portal_id": T3, "station": "SYN-HPS-C", "reference": "SYN/HPS-C/OH/2025-26/03",
                   "portal": "AP eProcurement", "close": "2025-09-05T15:00"}


def revision_993206(portal="AP eProcurement", quoted="2025-09-05T15:00"):
    """B12.16 The signed 993206 revision; the change names a different portal on the revision alone."""
    return {"id": "REV-993206-1", "portal_id": T3, "station": "SYN-HPS-C", "reference": "SYN/HPS-C/OH/2025-26 /03",
            "portal": portal, "quoted_prior_close": quoted, "new_close": "2025-09-19T15:00"}


def tender_register():
    return {T3: {"close": "2025-09-05T15:00", "state": "original", "history": [], "holds": []},
            T1: {"close": "2025-12-14T18:00", "state": "original", "history": [], "holds": []}}


def supply_package():
    """B12.17 A three-item package in two lots with shared submission terms."""
    item = lambda qty, unit: {"qty": qty, "unit": unit, "versions": [{"revision": "ORIG", "qty": qty}]}
    return {"id": "SYN-PKG-17", "terms": {"bid_close": "2026-12-22T15:00", "emd": "SYN-EMD-2-PERCENT",
                                         "validity_days": 180},
            "lots": {"L1": {"items": {"I-01": item(400, "MT"), "I-02": item(250, "MT")}},
                     "L2": {"items": {"I-03": item(1200, "bags")}}}}


def quantity_lines(double=False):
    """B12.17 The revised schedule; the change doubles item I-02 in lot L1."""
    return [{"id": "QL-1", "package": "SYN-PKG-17", "lot": "L1", "item": "I-02", "qty": 500, "revision": "REV-Q1"}] \
        if double else []


def crda_listing(same_text=False):
    """B12.18 Two APCRDA listing rows; the change gives phases 1A and 1B one identical description."""
    common = "Trunk infrastructure roads in capital city (synthetic)"
    return [{"id": "792527", "description": common if same_text else common + ", phase 1A"},
            {"id": "792545", "description": common if same_text else common + ", phase 1B"}]


PHASE_ROWS = [{"id": "792527", "phase": "1A", "package": "SYN-CRDA-PKG-1A-03", "source": "AP04-SYN page 2 row 3"},
              {"id": "792545", "phase": "1B", "package": "SYN-CRDA-PKG-1B-01", "source": "AP04-SYN page 2 row 7"}]
PR_GNT, RWS_TNL = "SYN Panchayat Raj Division Guntur", "SYN Rural Water Supply Division Tenali"


def variant_copies(shared_place=False):
    """B12.19 Telugu and English copies of one work plus an unrelated work; the change gives it the same place name."""
    return [{"id": "TE-14", "lang": "te", "office": PR_GNT, "reference": "SYN/PRGNT/2026/14",
             "place": "Synthetipalem", "text": "సింథటిక్ పాలెం రహదారి పనులు"},
            {"id": "EN-14", "lang": "en", "office": PR_GNT, "reference": "SYN/PRGNT/2026/ 14",
             "place": "Synthetipalem", "text": "Road works at Synthetipalem (synthetic)"},
            {"id": "EN-08", "lang": "en", "office": RWS_TNL, "reference": "SYN/RWSTNL/2026/08",
             "place": "Synthetipalem" if shared_place else "Kalpitapuram", "text": "Pipeline extension (synthetic)"}]


WORK_SCHEDULES = {(PR_GNT, "SYN/PRGNT/2026/14"): {"site": "SITE-SYN-0141", "schedule": "WS-SYN-14"}}


def round_documents(reissue=False):
    """B12.20 An awarded water project and a withdrawn road call; the change reissues the water project."""
    docs = [{"id": "D1", "kind": "call", "project": "PRJ-SYN-WATER-7", "call": "CALL-SYN-2025-031",
             "title": "Water treatment plant operation (synthetic)", "date": "2025-06-01"},
            {"id": "D2", "kind": "award", "project": "PRJ-SYN-WATER-7", "cites": "CALL-SYN-2025-031", "date": "2025-09-10"},
            {"id": "D3", "kind": "call", "project": "PRJ-SYN-ROAD-2", "call": "CALL-SYN-2025-040",
             "title": "Road widening (synthetic)", "date": "2025-07-01"},
            {"id": "D4", "kind": "withdrawal", "project": "PRJ-SYN-ROAD-2", "cites": "CALL-SYN-2025-040",
             "date": "2025-07-20"}]
    if reissue:
        docs.append({"id": "D5", "kind": "call", "project": "PRJ-SYN-WATER-7", "call": "CALL-SYN-2026-007",
                     "title": "Water treatment plant operation (synthetic)", "date": "2026-02-01"})
    return docs


# ---------------------------------------------------------------- group 5: AP holdout
DEVELOPMENT = (T1, T2, T3, P_PKG)
REGISTERS = [{"id": T1, "sector": "energy", "route": "portal", "state_entry": None},
             {"id": T2, "sector": "energy", "route": "portal", "state_entry": None},
             {"id": "SYN-EN-2026-44", "sector": "energy", "route": "portal", "state_entry": None},
             {"id": "SYN-WR-2026-11", "sector": "water", "route": "portal", "state_entry": "ST-1"},
             {"id": "SYN-RB-2026-05", "sector": "roads", "route": "portal", "state_entry": "ST-2"},
             {"id": "SYN-HM-2026-03", "sector": "health", "route": "portal", "state_entry": None},
             {"id": "SYN-ULB-GNT-2026-21", "sector": "municipal", "route": "local", "state_entry": None},
             {"id": "SYN-ZP-GNT-2026-04", "sector": "rural", "route": "local", "state_entry": None}]
SEED = "b12-holdout-2026-12"


def state_entries(unrelated=False):
    """B12.22 Two state register entries; the change replaces the water entry's package with an unrelated code."""
    return [{"id": "ST-1", "division": "SYN Water Resources Division Guntur",
             "package": "SYN-WR-PKG-99" if unrelated else "SYN-WR-PKG-11", "ref": "SYN/WR/GNT/2026/11"},
            {"id": "ST-2", "division": "SYN Roads Division Vijayawada", "package": "SYN-RB-PKG-05",
             "ref": "SYN/RB/VJA/2026/05"}]


PROJECT_ENTRIES = [{"id": "PO-1", "division": "SYN Water Resources Division Guntur", "package": "SYN-WR-PKG-11",
                    "ref": "SYN-PO/WR/2026/7"},
                   {"id": "PO-2", "division": "SYN Roads Division Vijayawada", "package": "SYN-RB-PKG-05",
                    "ref": "SYN/RB/VJA/2026/05"}]
CONFIRMATIONS = [{"state": "ST-1", "project": "PO-1", "package": "SYN-WR-PKG-11", "doc": "XREF-SYN-1"}]
RESULTS = [{"id": "RES-1", "invitation": "INV-SYN-1", "published": "2026-10-20"},
           {"id": "RES-2", "invitation": "INV-SYN-2", "published": "2026-11-05"},
           {"id": "RES-3", "invitation": "INV-SYN-3", "published": "2026-11-20", "cited_issue": "2026-09-15",
            "cited_close": "2026-10-01"}]
INVITATIONS = {"INV-SYN-1": {"issued": "2026-09-01", "close": "2026-09-20"},
               "INV-SYN-2": {"issued": "2026-10-01", "close": "2026-10-15"}}


def discoveries(award_date=False):
    """B12.23 First discovery per invitation; the change sets INV-SYN-2's first discovery to its award publication."""
    second = {"first": "2026-11-05", "via": "result"} if award_date else {"first": "2026-10-03", "via": "listing"}
    return {"INV-SYN-1": {"first": "2026-09-03", "via": "listing"}, "INV-SYN-2": second}


RESTART_STORE = {T1: {"revision": 0, "close": "2025-12-14T18:00", "seen": ["N-0"]},
                 T2: {"revision": 0, "close": "2025-11-10T17:00", "seen": ["M-0"]}}
ORIGINAL_NOTICE = {"id": "N-0", "tender": T1, "revision": 0, "close": "2025-12-14T18:00"}
EXTENSION = {"id": "N-1", "tender": T1, "revision": 1, "close": "2025-12-22T18:00"}


def window(original_last=False):
    """B12.24 The overlapping replay window; the change replays the original notice after the newer extension."""
    return [EXTENSION, ORIGINAL_NOTICE] if original_last else [ORIGINAL_NOTICE, EXTENSION]


MATRIX_BUYERS = [{"id": "APGENCO", "authority": "ENERGY"}, {"id": "APCRDA", "authority": "MAUD"},
                 {"id": "Water Resources Circle Guntur", "authority": "WR"}]


def portal_evidence(drop_apgenco=False):
    """B12.25 Portal invitations per buyer; the change removes APGENCO's portal evidence."""
    out = {"APGENCO": [{"portal_id": T3, "url": EPROC + "/public/detail/" + T3}],
           "APCRDA": [{"portal_id": "792527", "url": EPROC + "/public/detail/792527"}]}
    if drop_apgenco:
        del out["APGENCO"]
    return out


PORTAL_EVENTS = [{"portal_id": T3, "event": "REV-993206-1", "verified": True},
                 {"portal_id": "792527", "event": "SYN-CRDA-EVT-1", "verified": False}]
LOCAL_CHECKS = {"APGENCO": "station-board-checked", "APCRDA": "authority-site-checked",
                "Water Resources Circle Guntur": "unchecked"}
MANIFESTS = {"APGENCO": {"files": ["AP07-SYN", "AP08-SYN"], "complete": True},
             "APCRDA": {"files": ["AP04-SYN"], "complete": False}}
