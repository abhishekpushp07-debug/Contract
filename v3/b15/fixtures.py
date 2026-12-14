"""B15 synthetic fixtures modelled on the spec's Delhi examples; no record here was observed on a real site."""
from copy import deepcopy

from v3.b15.common import sha

SYNTHETIC = True
AS_OF = "2026-12-14"

# ---------------------------------------------------------------- group 1: GNCTD directory (DL01 shape, 4 pages)
DIR_URL = "https://delhi.syn.invalid/directory?page=%d"
PAGE_SIZES = (50, 50, 50, 32)
REFERENCE = {"pages": 4, "labels": 182, "hosts": 180, "source": "synthetic replica of the DL01 reference counts"}
CATEGORY_TYPES = {"Departments": "department", "Directorates": "directorate", "Corporations and Boards": "statutory-body",
                  "Hospitals": "hospital", "Training Institutes": "training-institute", "Other Offices": "other-office"}
FILLER_CATEGORIES = ("Departments", "Directorates", "Corporations and Boards", "Other Offices")
# (page, office ID, raw label, link, directory heading)
NAMED = [
    (1, "TRANSPORT", "Transport Department", "https://transport.syn-delhi.invalid/", "Departments"),
    (1, "DTC", "Delhi Transport Corporation", "https://dtc.syn-delhi.invalid/", "Corporations and Boards"),
    (1, "DJB", "Delhi Jal Board", "https://djb.syn-delhi.invalid/", "Corporations and Boards"),
    (1, "PWD", "Public Works Department", "https://pwd.syn-delhi.invalid/", "Departments"),
    (1, "IFC", "Irrigation and Flood Control Department", "https://ifc.syn-delhi.invalid/", "Departments"),
    (2, "DOE", "Directorate of Education", "https://edudel.syn-delhi.invalid/", "Directorates"),
    (2, "DHE", "Directorate of Higher Education", "https://highered.syn-delhi.invalid/", "Directorates"),
    (2, "DTTE", "Department of Training and Technical Education", "https://tte.syn-delhi.invalid/", "Departments"),
    (2, "HFW", "Department of Health and Family Welfare", "https://health.syn-delhi.invalid/", "Departments"),
    (2, "DGHS", "Directorate General of Health Services", "https://health.syn-delhi.invalid/dghs/", "Directorates"),
    (3, "GTBH", "Guru Teg Bahadur Hospital", "https://gtbh.syn-delhi.invalid/", "Hospitals"),
    (3, "DSCI-E", "Delhi State Cancer Institute (East)", "https://WWW.dsci.syn-delhi.invalid/", "Hospitals"),
    (3, "DSCI-W", "Delhi State Cancer Institute (West)", "https://dsci.syn-delhi.invalid/west/", "Hospitals"),
    (3, "SCERT", "State Council of Educational Research and Training", "https://scert.syn-delhi.invalid/",
     "Training Institutes"),
    (3, "ITDEPT", "Department of Information Technology", "https://it.syn-delhi.invalid/", "Departments"),
    (3, "CEO", "Chief Electoral Officer, Delhi", "https://ceo.syn-delhi.invalid/", "Other Offices"),
    (4, "REVENUE", "Revenue Department", "https://revenue.syn-delhi.invalid/", "Departments"),
    (4, "DM-CENTRAL", "District Magistrate (Central)", "https://dmcentral.syn-delhi.invalid/", "Other Offices"),
    (4, "DM-WEST", "West District", "https://dmwest.syn-delhi.invalid/", "Other Offices"),
    (4, "DM-SOUTH", "District Magistrate (South)", "https://dmsouth.syn-delhi.invalid/", "Other Offices"),
    (4, "ACAD-EN", "Hindi Academy", "https://hindiacademy.syn-delhi.invalid/", "Other Offices"),
    (4, "ACAD-HI", "हिन्दी अकादमी", "https://hindi-academy.syn-delhi.invalid/", "Other Offices"),
]
UNCHARTERED = ("SYN-OFF-077", "SYN-OFF-151", "ACAD-HI")


def directory_rows(omit=(), academy_same_url=False):
    """B15.01 Every directory row in page order; fillers are numbered synthetic offices on their own hosts."""
    rows, filler = [], 0
    named = {p: [r for r in NAMED if r[0] == p] for p in range(1, 5)}
    for page, size in enumerate(PAGE_SIZES, start=1):
        for _, oid, label, href, cat in named[page]:
            if oid == "ACAD-HI" and academy_same_url:
                href = "https://hindiacademy.syn-delhi.invalid/"
            rows.append({"page": page, "office": oid, "label": label, "href": href, "category": cat})
        while sum(1 for r in rows if r["page"] == page) < size:
            filler += 1
            rows.append({"page": page, "office": "SYN-OFF-%03d" % filler, "label": "SYN GNCTD Office %03d" % filler,
                         "href": "https://office-%03d.syn-delhi.invalid/" % filler,
                         "category": FILLER_CATEGORIES[filler % 4]})
    return [r for r in rows if r["office"] not in omit]


def directory_pages(drop_page=None, academy_same_url=False):
    """B15.01 DL01-shaped pages keyed by URL; each states 'page n of 4' and links to the next page."""
    rows = directory_rows(academy_same_url=academy_same_url)
    pages = {}
    for n in range(1, 5):
        if n == drop_page:
            continue
        pages[DIR_URL % n] = {"page": n, "of": 4, "next": DIR_URL % (n + 1) if n < 4 else None,
                              "rows": [{"label": r["label"], "href": r["href"], "category": r["category"]}
                                       for r in rows if r["page"] == n]}
    return pages


def charters():
    """B15.02 Charter or signed-notice evidence per office; DJB's type comes from the signed NIT (DL07 shape)."""
    out = {
        "TRANSPORT": ("department", "GNCTD", "charter", "SYN-TBR-2026/TRANSPORT"),
        "DTC": ("statutory-body", "TRANSPORT", "charter", "SYN-RTC-NOTIFICATION/DTC"),
        "DJB": ("statutory-body", "UD", "signed-notice", "NIT 05 (2026-27)"),
        "PWD": ("department", "GNCTD", "charter", "SYN-TBR-2026/PWD"),
        "IFC": ("department", "GNCTD", "charter", "SYN-TBR-2026/IFC"),
        "DOE": ("directorate", "EDUCATION", "charter", "SYN-TBR-2026/DOE"),
        "DHE": ("directorate", "HTE", "charter", "SYN-TBR-2026/DHE"),
        "DTTE": ("department", "GNCTD", "charter", "SYN-TBR-2026/DTTE"),
        "HFW": ("department", "GNCTD", "charter", "SYN-TBR-2026/HFW"),
        "DGHS": ("directorate", "HFW", "charter", "SYN-TBR-2026/DGHS"),
        "GTBH": ("hospital", "HFW", "signed-notice", "SYN-GTBH/ADMN/2026/01"),
        "DSCI-E": ("hospital", "HFW", "charter", "SYN-DSCI-SOCIETY-MOA"),
        "DSCI-W": ("hospital", "HFW", "charter", "SYN-DSCI-SOCIETY-MOA"),
        "SCERT": ("training-institute", "EDUCATION", "charter", "SYN-TBR-2026/SCERT"),
        "ITDEPT": ("department", "GNCTD", "charter", "SYN-TBR-2026/IT"),
        "CEO": ("other-office", "ECI", "signed-notice", "SYN-CEO/ADMN/2026/02"),
        "REVENUE": ("department", "GNCTD", "charter", "SYN-TBR-2026/REVENUE"),
        "DM-CENTRAL": ("other-office", "REVENUE", "charter", "SYN-REV-ORDER/DISTRICTS"),
        "DM-WEST": ("other-office", "REVENUE", "charter", "SYN-REV-ORDER/DISTRICTS"),
        "DM-SOUTH": ("other-office", "REVENUE", "charter", "SYN-REV-ORDER/DISTRICTS"),
        "ACAD-EN": ("other-office", "ART", "charter", "SYN-ACADEMY-RESOLUTION"),
    }
    out = {k: {"type": t, "parent": p, "evidence": {"kind": kind, "ref": r, "source": "DL07" if k == "DJB" else
                                                     "synthetic charter"}} for k, (t, p, kind, r) in out.items()}
    for r in directory_rows():
        if r["office"].startswith("SYN-OFF-") and r["office"] not in UNCHARTERED:
            out[r["office"]] = {"type": CATEGORY_TYPES[r["category"]], "parent": "GNCTD",
                                "evidence": {"kind": "charter", "ref": "SYN-CHARTER-" + r["office"][-3:],
                                             "source": "synthetic charter"}}
    return out


# DSCI campuses are one society (linked); the health department and DGHS are distinct bodies; academy has no proof.
IDENTITY = [{"ids": ["DSCI-E", "DSCI-W"], "same_legal_identity": True, "ref": "SYN-DSCI-SOCIETY-MOA"},
            {"ids": ["DGHS", "HFW"], "same_legal_identity": False, "ref": "SYN-TBR-2026/DGHS"}]
NAME_PAIRS = [["ACAD-EN", "ACAD-HI"]]

# DL02-shaped budget pages: D-1..D-18 and D-19..D-36, each demand with named units.
NAMED_DEMANDS = {
    5: ("Revenue", ["Revenue Department"]),
    7: ("Education", ["Directorate of Education", "Directorate of Higher Education",
                      "Department of Training and Technical Education",
                      "State Council of Educational Research and Training"]),
    9: ("Health", ["Department of Health and Family Welfare", "Directorate General of Health Services",
                   "Guru Teg Bahadur Hospital", "Delhi State Cancer Institute"]),
    21: ("Transport", ["Transport Department", "Delhi Transport Corporation"]),
    24: ("Water supply", ["Delhi Jal Board"]),
    28: ("Public works", ["Public Works Department", "Irrigation and Flood Control Department"]),
}


def budget_pages(drop_page=None):
    pages, filler = [], 0
    for page, codes in ((1, range(1, 19)), (2, range(19, 37))):
        demands = []
        for n in codes:
            if n in NAMED_DEMANDS:
                title, units = NAMED_DEMANDS[n]
            else:
                filler += 1
                title, units = "SYN Demand %02d" % n, ["SYN GNCTD Office %03d" % filler]
            demands.append({"code": "D-%d" % n, "title": title, "units": list(units)})
        if page != drop_page:
            pages.append({"page": page, "year": "2026-27", "demands": demands})
    return pages


EDUCATION_ISSUERS = ["Directorate of Education", "Patrachar Vidyalaya", "DIET Keshav Puram",
                     "Directorate of Higher Education"]

# Buyer register for jurisdiction (statutory description DL07, civic record DL09/DL08, Union demand DL10 shapes).
BUYERS = {
    "DJB": {"name": "Delhi Jal Board", "worksite": "SYN Okhla, Delhi 110020",
            "evidence": {"kind": "statutory-description", "source": "DL07",
                         "enacted_by": "Legislative Assembly of the National Capital Territory of Delhi"}},
    "MCD": {"name": "Municipal Corporation of Delhi", "worksite": "SYN Civic Centre, Delhi 110002",
            "evidence": {"kind": "civic-record", "source": "DL09", "body": "municipal corporation"}},
    "POLICE": {"name": "Delhi Police", "worksite": "SYN Police HQ, Delhi 110001",
               "evidence": {"kind": "union-demand", "source": "DL10", "ministry": "Ministry of Home Affairs"}},
    "NDMC-C": {"name": "New Delhi Municipal Council", "worksite": "SYN Palika Kendra, Delhi 110001",
               "evidence": {"kind": "civic-record", "source": "DL08", "body": "municipal council"}},
    "DOE": {"name": "Directorate of Education", "worksite": "SYN Old Secretariat, Delhi 110054",
            "evidence": {"kind": "gnctd-allocation", "source": "synthetic charter"}},
    "PWD": {"name": "Public Works Department", "worksite": "SYN MSO Building, Delhi 110002",
            "evidence": {"kind": "gnctd-allocation", "source": "synthetic charter"}},
    "HFW": {"name": "Department of Health and Family Welfare", "worksite": "SYN Delhi Secretariat, Delhi 110002",
            "evidence": {"kind": "gnctd-allocation", "source": "synthetic charter"}},
    "GTBH": {"name": "Guru Teg Bahadur Hospital", "worksite": "SYN Dilshad Garden, Delhi 110095",
             "evidence": {"kind": "gnctd-allocation", "source": "synthetic charter"}},
    "SYN-UNK": {"name": "SYN Delhi Unverified Board", "worksite": "SYN Delhi 110003", "evidence": None},
}
COMMON_WORKSITE = "SYN Common Worksite, Delhi 110002"

# ---------------------------------------------------------------- group 2: Delhi eProcurement (DL03 shapes)
ORG_HEADERS = ["S.No", "Organisation Name", "Tender Count"]
ORG_ROWS = [(1, "Delhi Jal Board", 14), (2, "Public Works Department", 22), (3, "Directorate of Education", 5),
            (4, "Delhi Transport Corporation", 3), (5, "Irrigation and Flood Control Department", 4),
            (6, "Guru Teg Bahadur Hospital", 2)]
EXPIRY_TEXT = "Your session has expired. Please login again to continue."


def org_page(expired=False):
    if expired:
        return {"status": 200, "headers": [], "rows": [], "text": EXPIRY_TEXT}
    return {"status": 200, "headers": list(ORG_HEADERS), "rows": [list(r) for r in ORG_ROWS],
            "text": "Tenders by Organisation"}


def prior_store():
    return {"snapshot": {"at": "2026-12-07T10:00", "organisations": {
        "Delhi Jal Board": 12, "Public Works Department": 20, "Directorate of Education": 5,
        "Delhi Transport Corporation": 3, "Irrigation and Flood Control Department": 4,
        "Guru Teg Bahadur Hospital": 1}}, "failures": []}


EPROC_EXPECTED = ["DHE", "DJB", "DOE", "DTC", "GTBH", "IFC", "PWD", "TRANSPORT"]


def portal_snapshot(extra=(), kind="portal-snapshot", list_date=None):
    rows = [{"org_id": "SYN-P-01", "path": ["Govt of NCT of Delhi", "Delhi Jal Board", "Executive Engineer (IT)"]},
            {"org_id": "SYN-P-02", "path": ["Govt of NCT of Delhi", "Delhi Jal Board", "Executive Engineer (Okhla)"]},
            {"org_id": "SYN-P-03", "path": ["Govt of NCT of Delhi", "Public Works Department", "EE M-12"]},
            {"org_id": "SYN-P-04", "path": ["Govt of NCT of Delhi", "Directorate of Education", "Patrachar Vidyalaya"]},
            {"org_id": "SYN-P-05", "path": ["Govt of NCT of Delhi", "Delhi Transport Corporation", "CME"]},
            {"org_id": "SYN-P-06", "path": ["Govt of NCT of Delhi", "Irrigation and Flood Control Department",
                                            "EE Flood Control"]},
            {"org_id": "SYN-P-07", "path": ["Govt of NCT of Delhi", "Directorate of Higher Education", "Admin"]},
            {"org_id": "SYN-P-08", "path": ["Govt of NCT of Delhi", "SYN Delhi Industrial Corporation", "Projects"]}]
    return {"kind": kind, "observed": "2026-12-07", "list_date": list_date, "permitted": True,
            "rows": rows + [dict(r) for r in extra]}


PORTAL_ONLY_EXTRA = {"org_id": "SYN-P-09", "path": ["Govt of NCT of Delhi", "SYN Delhi Skill Mission", "Admin"]}

DJB_ID, DE_ID = "2026_DJB_298986_1", "2025_DE_281261_1"
EXPECTED_ISSUERS = {DJB_ID: {"issuer": "Delhi Jal Board", "source": "DL07"},
                    DE_ID: {"issuer": "Directorate of Education", "source": "DL06"}}


def lookups(education_unavailable=False):
    out = {DJB_ID: {"status": 200, "tender_id": DJB_ID, "org_chain": "Delhi Jal Board||Executive Engineer (IT)",
                    "title": "SYN selection of a system integrator for DJB IT services"},
           DE_ID: {"status": 200, "tender_id": DE_ID, "org_chain": "Directorate of Education||Patrachar Vidyalaya",
                   "title": "SYN RFQ for relocation of the Patrachar Vidyalaya office"}}
    if education_unavailable:
        out[DE_ID] = {"status": 404, "text": "Tender not found"}
    return out


GEM_BID = "GEM/2022/B/2059577"
GEM_REVISION_URL = "https://gem.syn.invalid/bidding/bid/showbidDocument/2059577?rev=2"
GEM_HOME = "https://gem.syn.invalid/"


def edu_gem_notice(link=GEM_REVISION_URL):
    return {"id": "SYN-DOE-ELIB-CORR", "source": "DL06", "issuer": "Directorate of Education",
            "text": "Corrigendum: procurement of e-library resources, GeM Bid No. GEM/2022/B/2059577. "
                    "The delivery period stands revised to 60 days.", "link": link}


GEM_PAGES = {GEM_REVISION_URL: {"bid_number": GEM_BID, "revision": 2,
                                "changed_text": "The delivery period stands revised to 60 days."},
             "https://gem.syn.invalid/bidding/bid/showbidDocument/2059578?rev=1": {
                 "bid_number": "GEM/2022/B/2059578", "revision": 1,
                 "changed_text": "The delivery period stands revised to 60 days."},
             GEM_HOME: {"homepage": True, "title": "Government e-Marketplace (synthetic)"}}

FACILITIES = ["SYN Dialysis Centre, %s Zone" % z for z in
              ("Civil Lines", "Karol Bagh", "Rohini", "Narela", "Shahdara North", "Shahdara South", "Najafgarh")]
MCD_PPP = {"id": "SYN-MCD-PPP", "source": "DL09", "buyer": "Municipal Corporation of Delhi",
           "reference": "SYN-MCD/PHD/PPP-DIALYSIS/2026/01", "facilities": list(FACILITIES)}


def central_listing(replace=None):
    facilities = ["  " + f.upper() for f in reversed(FACILITIES)]
    if replace:
        old, new = replace
        facilities = [new if f.strip().casefold() == old.casefold() else f for f in facilities]
    return {"id": "SYN-CPP-REC", "host": "eprocure.syn.invalid", "tender_id": "2026_MCD_SYN_88213_1",
            "org_chain": "Municipal Corporation of Delhi||Public Health Department",
            "reference": "SYN-MCD / PHD / PPP-DIALYSIS / 2026 / 01", "facilities": facilities}


SWAPPED_FACILITY = (FACILITIES[6], "SYN Dialysis Centre, Keshav Puram Zone")

# Notices that all carry a Delhi worksite; the buyer's controlling government decides each group filter.
WORKSITE_NOTICES = [
    {"id": "N-DJB", "buyer": "DJB", "worksite": "SYN Okhla, Delhi 110020", "ref": DJB_ID},
    {"id": "N-MCD", "buyer": "MCD", "worksite": "SYN Rohini, Delhi 110085", "ref": "2026_MCD_SYN_88213_1"},
    {"id": "N-POL", "buyer": "POLICE", "worksite": "SYN Police Lines, Delhi 110009", "ref": "SYN-DP/PROV/2026/31"},
    {"id": "N-POL-2", "buyer": "POLICE", "worksite": "SYN Training Range, Haryana 122001", "ref": "SYN-DP/PROV/2026/32"},
]

# ---------------------------------------------------------------- group 3: institutional routes
EOI = {"title": "Expression of Interest for an SYN urban greening study", "issuer": "Department of Environment",
       "published": "2026-05-12", "ref": "SYN-ENV/EOI/2026/02"}
CEO_NOTICE = {"title": "SYN notice for empanelment of media agencies", "issuer": "Chief Electoral Officer, Delhi",
              "published": "2026-03-16", "ref": "SYN-CEO/MEDIA/2026/04"}
BOARD_CURRENT = [dict(EOI), dict(CEO_NOTICE),
                 {"title": "SYN road resurfacing", "issuer": "Public Works Department", "published": "2026-06-02",
                  "ref": "SYN-PWD/EE-M-12/2026/118"}]
BOARD_ARCHIVE = [{"title": "SYN pipeline repair", "issuer": "Delhi Jal Board", "published": "2026-01-20",
                  "ref": "SYN-DJB/EE-OKHLA/2025-26/77"},
                 {"title": "SYN bus depot works", "issuer": "Delhi Transport Corporation", "published": "2025-11-03",
                  "ref": "SYN-DTC/CME/2025/55"}]
TRACKED = [{"key": "EOI-0512", "published": "2026-05-12", "ref": "SYN-ENV/EOI/2026/02"},
           {"key": "CEO-0316", "published": "2026-03-16", "ref": "SYN-CEO/MEDIA/2026/04"}]


def board_moved():
    """B15.11 The March CEO notice leaves the current list and appears in the archive."""
    current = [dict(n) for n in BOARD_CURRENT if n["ref"] != CEO_NOTICE["ref"]]
    return current, [dict(n) for n in BOARD_ARCHIVE] + [dict(CEO_NOTICE)]


LOW_VALUE_LINK = {"label": "Low value tenders (below ₹ 5 lakh)", "url": "https://delhi.syn.invalid/lowvalue"}
LOW_VALUE_HOPS = [{"url": "https://delhi.syn.invalid/lowvalue", "status": 301,
                   "location": "https://lvt.syn-delhi.invalid/home"},
                  {"url": "https://lvt.syn-delhi.invalid/home", "status": 200, "text": "Low value tender notices"}]
LOW_VALUE_NOTICES = [{"ref": "SYN-LV/2023/118", "date": "2023-11-02"}, {"ref": "SYN-LV/2024/007", "date": "2024-02-10"},
                     {"ref": "SYN-LV/UNDATED", "date": None}]
THRESHOLD_ORDERS = [{"id": "SYN-FIN/2016/LV-01", "threshold": "₹ 5 lakh", "effective": "2016-04-01",
                     "until": "2021-03-31"},
                    {"id": "SYN-FIN/2021/LV-02", "threshold": "₹ 5 lakh", "effective": "2021-04-01", "until": None}]
CURRENT_ORDER = "SYN-FIN/2021/LV-02"


def rfqs(strip_patrachar=False):
    rows = [{"id": "DL06-R1", "branch": "Patrachar Vidyalaya", "issued": "2025-09-15", "portal_id": DE_ID,
             "title": "RFQ for relocation of the Patrachar Vidyalaya office (SYN)",
             "pdf": b"%PDF-1.4 SYN Patrachar Vidyalaya relocation RFQ"},
            {"id": "DL06-R2", "branch": "IT Branch", "issued": "2026-07-01", "portal_id": None,
             "title": "RFQ for SYN printer cartridges", "pdf": b"%PDF-1.4 SYN IT branch RFQ"},
            {"id": "DL06-R3", "branch": "Planning Branch", "issued": "2026-08-12", "portal_id": "2026_DE_SYN_300417_1",
             "title": "RFQ for SYN furniture", "pdf": b"%PDF-1.4 SYN planning branch RFQ"},
            {"id": "DL06-R4", "branch": "", "issued": "2026-08-20", "portal_id": None,
             "title": "RFQ (SYN) with no branch line", "pdf": None}]
    if strip_patrachar:
        rows[0]["portal_id"] = None
    return rows


QUOTATION = {"ref": "D/2024", "buyer": "New Delhi Municipal Council", "published": "2026-11-20",
             "subject": "SYN quotation for medical store consumables",
             "clause": "Sealed quotations shall be dropped in the tender box at the Medical Store, Palika Kendra, "
                       "by 03:00 PM on 04-12-2026."}
ETENDER = {"portal_id": "2026_NDMC_301903_1", "buyer": "New Delhi Municipal Council", "published": "2026-11-25",
           "subject": "SYN supply of medical consumables",
           "clause": "Online bid submission end date: 10-12-2026 15:00 on the eProcurement portal."}

CEO_PDF = b"%PDF-1.4 SYN media notice signed by the Chief Electoral Officer"
IT_PDF = b"%PDF-1.4 SYN RFP for data centre services signed by the IT secretary"
DOCUMENTS = {sha(CEO_PDF): {"ref": "SYN-CEO/MEDIA/2026/04", "signature": "Chief Electoral Officer, Delhi",
                            "title": "SYN notice for empanelment of media agencies"},
             sha(IT_PDF): {"ref": "SYN-IT/RFP/2026/11", "signature": "Secretary (IT), Department of Information Technology",
                           "title": "RFP for SYN data centre services"}}
SIGNATORIES = {"chief electoral officer, delhi": "CEO", "secretary (it), department of information technology": "ITDEPT"}
HOST_OWNERS = {"it.syn-delhi.invalid": "ITDEPT", "delhi.syn.invalid": "BOARD"}


def postings(ceo_under_it=False):
    rows = [{"id": "P1", "url": "https://delhi.syn.invalid/notices/ceo-media", "heading": "Notices",
             "attachment": CEO_PDF},
            {"id": "P2", "url": "https://it.syn-delhi.invalid/procurement/rfp-11", "heading": "IT Procurement",
             "attachment": IT_PDF},
            {"id": "P3", "url": "https://delhi.syn.invalid/tenders/it-rfp-11", "heading": "Tenders",
             "attachment": IT_PDF}]
    if ceo_under_it:
        rows[0] = dict(rows[0], url="https://it.syn-delhi.invalid/procurement/ceo-media", heading="IT Procurement")
    return rows


# ---------------------------------------------------------------- group 4: identity by effective date
SIGNED_NIT = {"source": "DL07", "signed": True, "issuer": "Delhi Jal Board", "nit": "NIT 05 (2026-27)",
              "rfp": "DJB/IT-RFP/2026-27/03", "portal_id": DJB_ID,
              "title": "SYN selection of a system integrator for DJB IT services"}
LISTINGS = [{"id": "L-PORTAL", "source": "delhi-eproc", "refs": [DJB_ID]},
            {"id": "L-BOARD", "source": "djb-board", "refs": ["NIT 05 (2026-27)"]}]
RFP_ONLY_LISTING = {"id": "L-RFP", "source": "it-board", "refs": ["DJB/IT-RFP/2026-27/03"]}

SCHEDULE = [("Date of issue of RFP", "09.10.2026"),
            ("Pre-bid meeting", "16.10.2026 at 11:00 hrs"),
            ("Last date and time for receipt of bids", "30.10.2026 at 15:00 hrs"),
            ("Date and time of opening of technical bids", "30.10.2026 at 15:30 hrs")]


def schedule(reverse=False):
    rows = [list(r) for r in SCHEDULE]
    if reverse:
        rows[2], rows[3] = rows[3], rows[2]
    return rows


ABACUS = [{"file": "SYN-PEC686-EOI.pdf", "body": b"%PDF SYN Abacus EOI PEC/686", "kind": "eoi", "ref": "PEC/686",
           "effective": "2023-03-27", "deadline": "2023-04-11"},
          {"file": "SYN-PEC686-EXT.pdf", "body": b"%PDF SYN Abacus extension PEC/686", "kind": "extension",
           "ref": "PEC/686", "effective": "2023-04-10", "deadline": "2023-04-18"},
          {"file": "SYN-PEC686-CAN.pdf", "body": b"%PDF SYN Abacus cancellation PEC/686", "kind": "cancellation",
           "ref": "PEC/686", "effective": "2023-05-02"}]

IT_REGISTER = {"SYN-IT/RFP/2026/11": {"id": "IT-1", "title": "RFP for SYN data centre services",
                                      "date": "2026-09-02", "state": "open"},
               "SYN-IT/RFP/2026/12": {"id": "IT-2", "title": "RFP for SYN data centre services (Phase II)",
                                      "date": "2026-10-05", "state": "open"}}


def it_entries(drop_cited=False):
    rows = [{"id": "IT-2", "kind": "rfp", "ref": "SYN-IT/RFP/2026/12", "date": "2026-10-05",
             "title": "RFP for SYN data centre services (Phase II)"},
            {"id": "IT-3", "kind": "cancellation", "cites": "SYN-IT/RFP/2026/11", "date": None,
             "title": "Cancellation: RFP for SYN data centre services"},
            {"id": "IT-0", "kind": "rfp", "ref": "SYN-IT/RFP/2026/09", "date": "2026-08-01",
             "title": "RFP for SYN helpdesk"}]
    if drop_cited:
        rows[1]["cites"] = None
    return rows


IT_SINCE = "2026-10-01"
MCD_TRANSITION = "2022-05-22"
NDMC_EDITION = {
    "legal_buyers": [{"id": "L-NORTH", "name": "North Delhi Municipal Corporation", "evidence": "SYN DL09 transition",
                      "deactivated_on": MCD_TRANSITION},
                     {"id": "L-MCD", "name": "Municipal Corporation of Delhi", "evidence": "SYN DL09 civic record"},
                     {"id": "L-NDMC", "name": "New Delhi Municipal Council", "evidence": "SYN DL08 council record"}],
    "offices": [{"id": "O-NORTH", "name": "North DMC headquarters", "buyer_id": "L-NORTH", "evidence": "SYN DL09",
                 "deactivated_on": MCD_TRANSITION},
                {"id": "O-MCD", "name": "MCD headquarters", "buyer_id": "L-MCD", "evidence": "SYN DL09"},
                {"id": "O-NDMC", "name": "Palika Kendra", "buyer_id": "L-NDMC", "evidence": "SYN DL08"}],
    "successors": [{"buyer_id": "L-NORTH", "successor_id": "L-MCD", "effective_on": MCD_TRANSITION,
                    "evidence": "SYN DL09 transition"}],
}
ACRONYMS = {"ndmc": ["L-NORTH", "L-NDMC"]}
LEGAL_NAMES = {"north delhi municipal corporation": "O-NORTH", "municipal corporation of delhi": "O-MCD",
               "new delhi municipal council": "O-NDMC"}


def ndmc_notices(north_date="2022-05-23"):
    return [{"id": "NN-1", "printed": "NDMC", "legal_name": "North Delhi Municipal Corporation", "date": north_date},
            {"id": "NN-2", "printed": "NDMC", "legal_name": "New Delhi Municipal Council", "date": "2026-11-20"},
            {"id": "NN-3", "printed": "NDMC", "legal_name": None, "date": "2026-11-21"}]


# ---------------------------------------------------------------- group 5: omissions
HEALTH_UNITS = ["GTBH", "DSCI-E", "DSCI-W"]


def health_evidence(drop_dsci=False):
    out = {"GTBH": [{"ref": "SYN-GTBH/PUR/2026/41", "issuer": "GTBH", "date": "2026-11-12"}],
           "DSCI-E": [{"ref": "SYN-DSCI/E/2026/07", "issuer": "DSCI-E", "date": "2026-10-30"}],
           "DSCI-W": [{"ref": "SYN-DSCI/W/2026/03", "issuer": "DSCI-W", "date": "2026-09-18"}]}
    if drop_dsci:
        out["DSCI-E"], out["DSCI-W"] = [], []
    return out


BOARD_LINKS = {"DSCI-E": "https://health.syn-delhi.invalid/tenders/dsci", "DSCI-W": "https://health.syn-delhi.invalid/tenders/dsci",
               "GTBH": "https://health.syn-delhi.invalid/tenders/gtbh"}
EDU_STRATA = {"school": ["SYN Sarvodaya Vidyalaya 1", "SYN Sarvodaya Vidyalaya 2"], "diet": ["DIET Keshav Puram"],
              "iti": ["ITI Pusa"], "higher-education": ["Directorate of Higher Education"]}


def edu_observations(drop_iti=False):
    rows = [{"unit": "SYN Sarvodaya Vidyalaya 1", "publisher": "SYN Sarvodaya Vidyalaya 1", "ref": "SYN-SV1/2026/04",
             "date": "2026-10-03"},
            {"unit": "SYN Sarvodaya Vidyalaya 2", "publisher": "SYN Sarvodaya Vidyalaya 2", "ref": "SYN-SV2/2026/02",
             "date": "2026-09-14"},
            {"unit": "DIET Keshav Puram", "publisher": "DIET Keshav Puram", "ref": "SYN-DIET-KP/2026/11",
             "date": "2026-11-05"},
            {"unit": "ITI Pusa", "publisher": "ITI Pusa", "ref": "SYN-ITI-PUSA/2026/19", "date": "2026-10-21"},
            {"unit": "Directorate of Higher Education", "publisher": "Directorate of Higher Education",
             "ref": "SYN-DHE/2026/08", "date": "2026-11-17"}]
    return [r for r in rows if not (drop_iti and r["unit"] == "ITI Pusa")]


INFRA_REQUIRED = ["PWD", "IFC", "DJB", "TRANSPORT", "DTC"]
INFRA_PREFIX = {"PWD": "SYN-PWD/", "IFC": "SYN-IFC/", "DJB": "DJB/", "TRANSPORT": "SYN-TPT/", "DTC": "SYN-DTC/"}


def infra_checks(dtc_uses_transport=False):
    rows = [{"buyer": "PWD", "date": "2026-11-28", "notice": "SYN-PWD/EE-M-12/2026/118", "issuer": "PWD"},
            {"buyer": "IFC", "date": "2026-11-19", "notice": "SYN-IFC/EE-FC-3/2026/27", "issuer": "IFC"},
            {"buyer": "DJB", "date": "2026-10-09", "notice": "DJB/IT-RFP/2026-27/03", "issuer": "DJB"},
            {"buyer": "TRANSPORT", "date": "2026-11-02", "notice": "SYN-TPT/ADMN/2026/09", "issuer": "TRANSPORT"},
            {"buyer": "DTC", "date": "2026-11-24", "notice": "SYN-DTC/CME/2026/61", "issuer": "DTC"}]
    if dtc_uses_transport:
        rows[4] = {"buyer": "DTC", "date": "2026-11-02", "notice": "SYN-TPT/ADMN/2026/09", "issuer": "TRANSPORT"}
    return rows


_OLD = ["Central", "East", "New Delhi", "North", "North East", "North West", "South", "South West", "West"]
_NOW = ["Central", "East", "New Delhi", "North", "North East", "North West", "Shahdara", "South", "South East",
        "South West", "West"]


def revenue_editions(extra=None):
    now = [{"code": "SYN-D%02d" % i, "name": n} for i, n in enumerate(_NOW, start=1)]
    if extra:
        now.append(dict(extra))
    return [{"edition": "2010-01-01", "source": "synthetic revenue district list",
             "districts": [{"code": "SYN-O%02d" % i, "name": n} for i, n in enumerate(_OLD, start=1)]},
            {"edition": "2026-04-01", "source": "synthetic revenue district list", "districts": now}]


EXTRA_DISTRICT = {"code": "SYN-D12", "name": "Outer North (SYN)"}
DISTRICT_OFFICES = ["DM-CENTRAL", "DM-WEST", "DM-SOUTH"]

ROSTER = {"portal_roster_date": "2026-11-30", "buyers": [
    {"id": "DJB", "parent": None}, {"id": "DOE", "parent": None}, {"id": "PWD", "parent": None},
    {"id": "HFW", "parent": None}, {"id": "GTBH", "parent": "HFW"}, {"id": "MCD", "parent": None},
    {"id": "NDMC-C", "parent": None}, {"id": "POLICE", "parent": None}]}
ROUTE_CHECKS = [
    {"buyer": "DJB", "route": "delhi-eproc", "checked": "2026-12-07", "status": 200, "rows": 14},
    {"buyer": "DOE", "route": "delhi-eproc", "checked": "2026-12-07", "status": 200, "rows": 5},
    {"buyer": "PWD", "route": "delhi-eproc", "checked": "2026-12-07", "status": 200, "rows": 22},
    {"buyer": "HFW", "route": "delhi-eproc", "checked": "2026-12-07", "status": 200, "rows": 0,
     "empty_notice": "No tenders available"},
    {"buyer": "GTBH", "route": "gtbh-board", "checked": "2026-12-08", "status": 200, "rows": 2},
    {"buyer": "MCD", "route": "mcd-portal", "checked": "2026-12-08", "status": 200, "rows": 6},
    {"buyer": "NDMC-C", "route": "ndmc-board", "checked": "2026-12-08", "status": 200, "rows": 3},
    {"buyer": "POLICE", "route": "central-portal", "checked": "2026-12-09", "status": 200, "rows": 1}]


def roster(dated=True, extra=()):
    out = deepcopy(ROSTER)
    if not dated:
        out["portal_roster_date"] = None
    out["buyers"] += [dict(b) for b in extra]
    return out


def route_checks(drop=(), replace=None, extra=()):
    rows = [dict(r) for r in ROUTE_CHECKS if r["buyer"] not in drop]
    if replace:
        rows = [dict(r, **replace[r["buyer"]]) if r["buyer"] in replace else r for r in rows]
    return rows + [dict(r) for r in extra]
