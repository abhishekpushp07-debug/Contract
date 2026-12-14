"""B13 synthetic fixtures modelled on the phase spec's own examples; none of these values was observed on a live site."""
from copy import deepcopy

SYNTHETIC = True
AS_OF = "2026-12-14"
NOW = "2026-12-14T09:00"

# ---------------------------------------------------------------- group 1: allocations, filters, grants, logos
DEPARTMENTS = ("AGRI", "BASIC-EDU", "ENERGY", "FIN", "HOME", "IIDD", "INFO", "IRR", "MED", "PWD", "RD", "URB")
ORDERS = {
    "SYN-ALLOC-2026-03": {"date": "2026-03-25", "effective": "2026-03-25", "departments": list(DEPARTMENTS)},
    "SYN-ALLOC-2026-07": {"date": "2026-07-10", "effective": "2026-07-10", "departments": ["PWD", "RD"]},
}
_PORTFOLIOS = (
    ("P-C1", "cabinet", ["FIN", "HOME"], "SYN-ALLOC-2026-03"),
    ("P-C2", "cabinet", ["IIDD", "INFO"], "SYN-ALLOC-2026-03"),
    ("P-C3", "cabinet", ["PWD", "URB"], "SYN-ALLOC-2026-03"),
    ("P-C4", "cabinet", ["ENERGY", "IRR"], "SYN-ALLOC-2026-03"),
    ("P-C5", "cabinet", ["AGRI", "BASIC-EDU"], "SYN-ALLOC-2026-03"),
    ("P-I1", "independent-charge", ["MED"], "SYN-ALLOC-2026-03"),
    ("P-I2", "independent-charge", ["RD"], "SYN-ALLOC-2026-07"),
    ("P-S1", "state", ["IIDD"], "SYN-ALLOC-2026-03"),
    ("P-S2", "state", ["PWD"], "SYN-ALLOC-2026-07"),
)


def portfolios(unavailable=()):
    """B13.01 Synthetic UP01-shaped portfolio rows; `unavailable` portfolio links answer 404."""
    return [{"id": pid, "category": cat, "holder": "SYN portfolio holder " + pid, "departments": list(depts),
             "order": order, "link": "https://upgov.invalid/allocation/%s.pdf" % order.lower(),
             "link_status": 404 if pid in unavailable else 200} for pid, cat, depts, order in _PORTFOLIOS]


TIERS = (("निदेशालय", "directorate", "BASIC-EDU"), ("निगम", "corporation", "IIDD"), ("चिकित्सालय", "hospital", "MED"),
         ("विद्यालय", "school", "BASIC-EDU"), ("कार्यालय", "local-office", "RD"))
PATTERNED, ROSTERED = 130, 110
GENERIC_SINGLES = ("निदेशालय", "विद्यालय", "स्थानीय कार्यालय")
DUPLICATED = ("लोक निर्माण विभाग", "उत्तर प्रदेश जल निगम", "नगर निगम", "जिला चिकित्सालय")
GENERIC = {"निदेशालय": "directorate", "विद्यालय": "school", "स्थानीय कार्यालय": "local-office",
           "नगर निगम": "municipal-corporation", "जिला चिकित्सालय": "hospital", "चिकित्सालय": "hospital",
           "hospitals": "hospital", "schools": "school", "directorates": "directorate", "corporations": "corporation"}


def _patterned(i):
    word, tier, parent = TIERS[i % len(TIERS)]
    return "सिंथेटिक %s %03d" % (word, i + 1), tier, parent


def options(same_label=None, extra=()):
    """B13.02 Synthetic UP02 filter: one blank placeholder, 141 options, 137 labels and four duplicate pairs."""
    labels = [_patterned(i)[0] for i in range(PATTERNED)] + list(GENERIC_SINGLES)
    for n, label in enumerate(DUPLICATED):
        labels.insert(10 + 30 * n, label)
        labels.append(label + (" " if label == "नगर निगम" else ""))  # raw trailing space kept, grouped as one label
    rows = [{"value": "", "label": "-- सभी विभाग --"}]
    rows += [{"value": str(1001 + n), "label": label} for n, label in enumerate(labels)]
    if same_label:
        first, second = same_label
        label = next(r["label"] for r in rows if r["value"] == first)
        for row in rows:
            if row["value"] == second:
                row["label"] = label
    rows += [dict(r) for r in extra]
    return rows


def roster():
    """B13.05 Synthetic official office roster: 110 patterned offices, PWD, Jal Nigam and two unused entries."""
    rows = []
    for i in range(ROSTERED):
        label, tier, parent = _patterned(i)
        rows.append({"office_id": "SYN-OFF-%03d" % (i + 1), "name": label, "tier": tier, "parent": parent,
                     "verified": True})
    rows += [{"office_id": "SYN-OFF-PWD-HQ", "name": "लोक निर्माण विभाग", "tier": "department", "parent": "PWD",
              "verified": True},
             {"office_id": "SYN-OFF-UPJN", "name": "उत्तर प्रदेश जल निगम", "tier": "corporation", "parent": "URB",
              "verified": True},
             {"office_id": "SYN-OFF-PWD-CE", "name": "लोक निर्माण विभाग, मुख्य अभियन्ता कार्यालय",
              "tier": "directorate", "parent": "PWD", "verified": True},
             {"office_id": "SYN-OFF-DH-LKO", "name": "SYN District Hospitals Lucknow", "tier": "hospital",
              "parent": "MED", "verified": True}]
    return rows


ROSTER_EDITION = "SYN-OFFICE-ROSTER-2026-11-30"

GRANT_TEXT = {"011": "SYN कृषि एवं सम्बद्ध विभाग", "047": "SYN लोक निर्माण विभाग (भवन)", "058": "SYN चिकित्सा एवं स्वास्थ्य",
              "062": "SYN ऊर्जा विभाग", "071": "SYN अवस्थापना एवं औद्योगिक विकास विभाग",
              "094": "SYN सिंचाई एवं जल संसाधन विभाग (कार्य)", "096": "SYN सिंचाई एवं जल संसाधन विभाग (अधिष्ठान)"}


def grants(copy_094_to_096=False):
    """B13.03 Synthetic UP03 grant list with three-character codes; the change copies 094's wording to 096."""
    rows = [{"code": code, "description": text} for code, text in sorted(GRANT_TEXT.items())]
    if copy_094_to_096:
        rows[-1]["description"] = GRANT_TEXT["094"]
    return rows


def grant_mappings():
    cited = [("011", "AGRI"), ("047", "PWD"), ("058", "MED"), ("062", "ENERGY"), ("071", "IIDD"), ("094", "IRR")]
    rows = [{"grant": g, "dept": d, "order": "SYN-ALLOC-2026-03", "clause": "SYN schedule item %s" % g}
            for g, d in cited]
    rows.append({"grant": "096", "dept": "IRR", "order": None, "clause": None})  # claimed, not yet documented
    return rows


AUTHORITIES = (("L1", "Noida Authority", "noida.invalid", "NOIDA", "SYN New Okhla Industrial Development Authority"),
               ("L2", "Greater Noida Authority", "greaternoida.invalid", "GNIDA",
                "SYN Greater Noida Industrial Development Authority"),
               ("L3", "YEIDA", "yamuna.invalid", "YEIDA", "SYN Yamuna Expressway Industrial Development Authority"),
               ("L4", "UPSIDA", "upsida.invalid", "UPSIDA", "SYN UP State Industrial Development Authority"),
               ("L5", "UPEIDA", "upeida.invalid", "UPEIDA", "SYN UP Expressways Industrial Development Authority"),
               ("L6", "GIDA", "gida.invalid", "GIDA", "SYN Gorakhpur Industrial Development Authority"))


def logos(greater_noida_text=None):
    """B13.04 Six synthetic UP04 logos; the change gives Greater Noida text that folds like Noida's."""
    rows = [{"id": lid, "text": text, "href": "https://%s/" % site} for lid, text, site, _, _ in AUTHORITIES]
    if greater_noida_text is not None:
        rows[1]["text"] = greater_noida_text
    return rows


MASTHEADS = {site: {"legal_name": name, "code": code} for _, _, site, code, name in AUTHORITIES}
AUTHORITY_DIRECTORY = {"edition": "SYN-IIDD-DIRECTORY", "date": "2026-11-02",
                       "entries": {code: {"parent": "IIDD"} for _, _, _, code, _ in AUTHORITIES}}

# ---------------------------------------------------------------- group 2: UP eTender organisations and links
ORG_HEADERS = ["S.No", "Organisation Name", "Tender Count"]


def org_page(kind="ok"):
    """B13.06 Synthetic UP05 organisation view; `stale` keeps status 200 and headers but carries a UP06-style notice."""
    rows = [["1", "SYN Public Works Department", "12"], ["2", "SYN UP Jal Nigam", "4"], ["3", "SYN UPEIDA", "0"],
            ["4", "SYN Irrigation and Water Resources", "7"]]
    if kind == "ok":
        return {"status": 200, "headers": list(ORG_HEADERS), "rows": rows, "text": "Organisation wise tenders"}
    if kind == "stale":
        return {"status": 200, "headers": list(ORG_HEADERS), "rows": [],
                "text": "Your session has expired. Please login again to continue."}
    if kind == "empty":
        return {"status": 200, "headers": list(ORG_HEADERS), "rows": [], "text": "Organisation wise tenders. No records found"}
    if kind == "stale-unknown-wording":
        return {"status": 200, "headers": list(ORG_HEADERS), "rows": [], "text": "Please login again to continue."}
    if kind == "renamed":
        return {"status": 200, "headers": ["S.No", "Department", "Count"], "rows": rows, "text": ""}
    return {"status": 200, "headers": list(ORG_HEADERS), "rows": [rows[0], ["2", "SYN UP Jal Nigam", "5"]],
            "text": "Organisation wise tenders"}


VINDHYA = "SYN-UPEIDA/EOI/2026/14"
HOMEPAGE_LINKS = [{"id": "H1", "title": "EOI - Vindhya Expressway", "href": "https://upeida.invalid/upload/eoi-vindhya.pdf"},
                  {"id": "H2", "title": "EOI - SYN Bundelkhand link road",
                   "href": "https://upeida.invalid/upload/eoi-bundelkhand-link.pdf"}]


def eoi_extracts(replaced=False):
    """B13.07 Synthetic reviewed extracts of the two UP10 homepage PDFs; the change swaps in a look-alike EOI."""
    out = {"https://upeida.invalid/upload/eoi-vindhya.pdf":
           {"title": "EOI - Vindhya Expressway", "issuer": "SYN UPEIDA",
            "scope": "Consultancy for DPR of Vindhya Expressway", "reference": "SYN-UPEIDA / EOI / 2026 / 14"},
           "https://upeida.invalid/upload/eoi-bundelkhand-link.pdf":
           {"title": "EOI - SYN Bundelkhand link road", "issuer": "SYN UPEIDA",
            "scope": "Consultancy for SYN Bundelkhand link road", "reference": "SYN-UPEIDA/EOI/2026/16"}}
    if replaced:
        out["https://upeida.invalid/upload/eoi-vindhya.pdf"] = {
            "title": "EOI - Vindhya-Purvanchal Link Expressway", "issuer": "SYN UPEIDA",
            "scope": "Consultancy for DPR of Vindhya-Purvanchal Link Expressway", "reference": "SYN-UPEIDA/EOI/2026/19"}
    return out


ETENDER_RECORDS = [
    {"tender_id": "2026_SYN_UPEIDA_640001_1", "issuer": "SYN UPEIDA", "scope": "Consultancy for DPR of Vindhya Expressway",
     "reference": VINDHYA},
    {"tender_id": "2026_SYN_UPEIDA_640002_1", "issuer": "SYN UPEIDA",
     "scope": "Consultancy for SYN Bundelkhand link road", "reference": "SYN-UPEIDA/EOI/2026/16"},
    {"tender_id": "2026_SYN_NOIDA_700077_1", "issuer": "SYN NOIDA", "scope": "SYN sector 62 drain works",
     "reference": "SYN/NOIDA/2026/77", "close": "2026-12-05T15:00"},
]
# Spec-quoted public references (GEM/2026/B/8355364, BDL 67145) appear here only as synthetic replicas, never observed.
DAVOS_BID = "GEM/2026/B/8355364"


def davos_docs(clear_org=False):
    """B13.08 Synthetic UP08 page-1 extracts; the change clears the organisation field but keeps the bid ID."""
    docs = [{"doc": "UP08-p1", "bid_id": "GEM / 2026 / B / 8355364", "organisation": "SYN Invest UP",
             "office": "SYN Invest UP, Lucknow", "title": "SYN RFP for Davos event management"},
            {"doc": "UP08-annex", "bid_id": "GEM/2026/B/8355390", "organisation": "SYN Invest UP",
             "office": "SYN Invest UP, Lucknow", "title": "SYN RFP for Davos pavilion fabrication"}]
    if clear_org:
        docs[0]["organisation"] = ""
    return docs


GEM_RECORDS = [{"bid_id": DAVOS_BID, "organisation": "SYN Invest UP", "office": "SYN Invest UP, Lucknow"},
               {"bid_id": "GEM/2026/B/8355390", "organisation": "SYN Invest UP", "office": "SYN Invest UP, Lucknow"},
               {"bid_id": "GEM/2026/B/8355346", "organisation": "SYN Invest UP", "office": "SYN Invest UP, Lucknow"}]


def referrals(moved=False):
    """B13.09 Synthetic referral rows; the change moves the BDL 67145 referral to another state's website."""
    return [{"id": "BDL 67145",
             "referring_page": "https://otherstate.invalid/referrals" if moved else "https://upeida.invalid/tenders",
             "document": {"signed_by": "SYN BDL materials office", "issuer_code": "SYN-BDL",
                          "submission": "Bids shall be submitted online on https://eprocure.invalid/cppp only."}},
            {"id": "SYN-UPEIDA/2026/31", "referring_page": "https://upeida.invalid/tenders",
             "document": {"signed_by": "SYN UPEIDA, Lucknow", "issuer_code": "SYN-UPEIDA",
                          "submission": "Submit online at https://etender.up.invalid/nicgep/app"}}]


ISSUERS = {"SYN-BDL": "central-psu", "SYN-UPEIDA": "up-state"}
PO_ROSTER = {"edition": "SYN-PURCHASING-OFFICES-2026-12-01",
             "offices": {"SYN-UP-PWD-LKO": {"owner": "up-state", "dept": "PWD"},
                         "SYN-UP-MSCL": {"owner": "up-state", "dept": "MED"},
                         "SYN-CPWD-DEL": {"owner": "central", "dept": None}}}


def listings(central_in_lucknow=False):
    """B13.10 Synthetic state, GeM and central listings; the change moves the central buyer's delivery to Lucknow."""
    return [{"id": "ST-1", "source": "up-etender", "office": "SYN-UP-PWD-LKO", "delivery": "Lucknow"},
            {"id": "GEM-1", "source": "gem", "office": "SYN-UP-MSCL", "delivery": "Varanasi"},
            {"id": "CEN-1", "source": "central", "office": "SYN-CPWD-DEL",
             "delivery": "Lucknow" if central_in_lucknow else "New Delhi"},
            {"id": "CEN-2", "source": "central", "office": "SYN-UNLISTED-OFFICE", "delivery": "Lucknow"}]


# ---------------------------------------------------------------- group 3: publicity and local offices
def ads(drop_deadline=False):
    """B13.11 Synthetic UP02 advertisements with release order, publication and reference dates."""
    rows = [{"id": "AD-SYN-0101", "release_order": "RO/SYN/2026/1452", "publication": "2026-11-20",
             "reference_date": "2026-11-18", "issuer_code": "NOIDA", "reference": "SYN/NOIDA/2026/77",
             "text": "निविदा संदर्भ SYN/NOIDA/2026/77 दिनांक १८-११-२०२६। ई-निविदा जमा करने की अंतिम तिथि "
                     "०५-१२-२०२६ अपराह्न ०३:०० बजे तक है।"},
            {"id": "AD-SYN-0102", "release_order": "RO/SYN/2026/1460", "publication": "2026-11-22",
             "reference_date": "2026-11-21", "issuer_code": "GIDA", "reference": "SYN/GIDA/2026/12",
             "text": "Sealed bids in hard copy by registered post. Last date of submission 08-12-2026 03:00 PM."}]
    if drop_deadline:
        rows[0]["text"] = "निविदा संदर्भ SYN/NOIDA/2026/77 दिनांक १८-११-२०२६। विस्तृत विवरण वेबसाइट पर उपलब्ध है।"
    return rows


def authority_sites(broken_archive=None, homepage_down=None):
    """B13.12 Synthetic per-authority homepage, archive and permitted-notice observations."""
    out = {}
    for _, _, site, code, _ in AUTHORITIES:
        base = "https://%s/" % site
        out[code] = {"homepage": {"url": base, "status": 200}, "archive": {"url": base + "archive", "status": 200},
                     "notice": {"url": base + "notice-1.pdf", "permitted": True,
                                "submission": "https://etender.up.invalid/nicgep/app"}}
    out["GIDA"]["archive"] = {"url": None, "status": None}
    out["YEIDA"]["notice"]["permitted"] = False
    if broken_archive:
        out[broken_archive]["archive"]["status"] = 404
    if homepage_down:
        out[homepage_down]["homepage"]["status"] = 503
    return out


def up07_listings(extra_prebid=False):
    """B13.13 Synthetic UP07 listings: the 2026 trade show and a separate empanelment call."""
    trade = {"listing": "IUP-L-07", "title": "SYN trade show 2026: selection of agency",
             "solicitation": "SYN-IUP/TS/2026/01",
             "attachments": [{"file": "ts2026-rfp.pdf", "role": "rfp", "cites": "SYN-IUP/TS/2026/01"},
                             {"file": "ts2026-prebid-response.pdf", "role": "pre-bid-response",
                              "cites": "SYN-IUP / TS / 2026 / 01"},
                             {"file": "ts2026-notice.pdf", "role": "notice", "cites": "SYN-IUP/TS/2026/01"}]}
    if extra_prebid:
        trade["attachments"].append({"file": "ts2026-prebid-response-2.pdf", "role": "pre-bid-response",
                                     "cites": "SYN-IUP/TS/2026/01"})
    emp = {"listing": "IUP-L-03", "title": "SYN empanelment of agencies", "solicitation": "SYN-IUP/EMP/2026/03",
           "attachments": [{"file": "emp-rfp.pdf", "role": "rfp", "cites": "SYN-IUP/EMP/2026/03"},
                           {"file": "emp-ts-note.pdf", "role": "notice", "cites": "SYN-IUP/TS/2026/02"}]}
    return [trade, emp]


NN_SIGN = "नगर आयुक्त, नगर निगम, लखनऊ"
DDMA_SIGN = "मुख्य कार्यपालक अधिकारी, जिला आपदा प्रबंधन प्राधिकरण, लखनऊ"
BLOCK_SIGN = "खण्ड विकास अधिकारी, विकास खण्ड गोसाईंगंज, लखनऊ"
DISTRICT_BANNER = "कार्यालय जिलाधिकारी, लखनऊ"


def lucknow_attachments(block_under_district_banner=False):
    """B13.14 Synthetic UP12 archive attachments with banner and signature blocks."""
    rows = [{"file": "nn-lko-road.pdf", "banner": "नगर निगम, लखनऊ", "signature": NN_SIGN},
            {"file": "ddma-lko-shelter.pdf", "banner": DISTRICT_BANNER, "signature": DDMA_SIGN},
            {"file": "gosainganj-handpump.pdf", "banner": "विकास खण्ड गोसाईंगंज, लखनऊ", "signature": BLOCK_SIGN}]
    if block_under_district_banner:
        rows.append({"file": "gosainganj-drain.pdf", "banner": DISTRICT_BANNER, "signature": BLOCK_SIGN})
    return rows


LUCKNOW_REGISTER = {"edition": "SYN-LKO-OFFICE-REGISTER", "date": "2026-10-15", "entries": [
    {"id": "SYN-LKO-NN", "tier": "municipal", "name": "SYN Nagar Nigam Lucknow", "signers": [NN_SIGN]},
    {"id": "SYN-LKO-DDMA", "tier": "district", "name": "SYN District Disaster Management Authority Lucknow",
     "signers": [DDMA_SIGN]},
    {"id": "SYN-LKO-BLK-GSG", "tier": "block", "name": "SYN Gosainganj block", "signers": [BLOCK_SIGN]},
    {"id": "SYN-LKO-DM", "tier": "district", "name": "SYN District Magistrate office Lucknow",
     "signers": ["जिलाधिकारी, लखनऊ"]}]}
LOCAL_TIERS = ("municipal-corporation", "town-body", "block", "district-panchayat")
LOCAL_REGISTER = {"edition": "SYN-UP-LOCAL-BODY-REGISTER", "date": "2026-10-01", "bodies": [
    {"id": "SYN-LB-MC-01", "tier": "municipal-corporation"}, {"id": "SYN-LB-MC-02", "tier": "municipal-corporation"},
    {"id": "SYN-LB-NPP-01", "tier": "town-body"}, {"id": "SYN-LB-NPP-07", "tier": "town-body"},
    {"id": "SYN-LB-KP-01", "tier": "block"}, {"id": "SYN-LB-KP-02", "tier": "block"},
    {"id": "SYN-LB-ZP-01", "tier": "district-panchayat"}, {"id": "SYN-LB-ZP-02", "tier": "district-panchayat"}]}


def local_notices(drop_district_panchayat=False):
    """B13.15 Synthetic signed notices; the town body also has a notice signed by another office."""
    rows = [{"id": "N-MC-01", "body": "SYN-LB-MC-01", "signed_by": "SYN-LB-MC-01"},
            {"id": "N-NPP-01a", "body": "SYN-LB-NPP-01", "signed_by": "SYN-LKO-DM"},
            {"id": "N-NPP-01b", "body": "SYN-LB-NPP-01", "signed_by": "SYN-LB-NPP-01"},
            {"id": "N-KP-01", "body": "SYN-LB-KP-01", "signed_by": "SYN-LB-KP-01"},
            {"id": "N-ZP-01", "body": "SYN-LB-ZP-01", "signed_by": "SYN-LB-ZP-01"}]
    return [r for r in rows if not (drop_district_panchayat and r["id"] == "N-ZP-01")]


# ---------------------------------------------------------------- group 4: rounds and events
def july_notices(same_title_other_work=False):
    """B13.16 Synthetic July 2024 municipal notices; the change copies the August title onto a different work ID."""
    rows = [{"id": "SYN-LMC-2024-07-15", "date": "2024-07-15", "title": "Resurfacing of internal roads, Zone 3",
             "work_id": "SYN-WK-0457", "package": "SYN-PKG-Z3-ROADS", "reference": "SYN/LMC/2024/112"},
            {"id": "SYN-LMC-2024-07-22", "date": "2024-07-22", "title": "Desilting of drains, Zone 5",
             "work_id": "SYN-WK-0461", "package": "SYN-PKG-Z5-DRAINS", "reference": "SYN/LMC/2024/118"}]
    if same_title_other_work:
        rows[0]["title"] = "Second Call: Resurfacing of internal roads, Zone 3"
        rows[0]["work_id"] = "SYN-WK-0499"
    return rows


SECOND_CALLS = [{"id": "SYN-LMC-2024-08-30", "date": "2024-08-30", "title": "Second Call: Resurfacing of internal roads, Zone 3",
                 "work_id": "SYN-WK-0457", "package": "SYN-PKG-Z3-ROADS", "prior_reference": "SYN/LMC/2024/112"},
                {"id": "SYN-LMC-2024-08-30b", "date": "2024-08-30", "title": "Second Call: Desilting of drains, Zone 5",
                 "work_id": "SYN-WK-0461", "package": "SYN-PKG-Z5-DRAINS", "prior_reference": "SYN / LMC / 2024 / 118"}]


def up07_calls(drop_prior_reference=False):
    """B13.17 Synthetic Invest UP calls: empanelment, its re-tender and an unrelated trade show call."""
    return [{"id": "CALL-EMP-1", "issued": "2026-05-10", "reference": "SYN-IUP/EMP/2026/03",
             "title": "Empanelment of agencies for investor outreach", "cites": []},
            {"id": "CALL-EMP-2", "issued": "2026-07-02", "reference": "SYN-IUP/EMP/2026/03-R",
             "title": "Re-tender: Empanelment of agencies for investor outreach",
             "cites": [] if drop_prior_reference else ["SYN-IUP / EMP / 2026 / 03"]},
            {"id": "CALL-TS-1", "issued": "2026-09-01", "reference": "SYN-IUP/TS/2026/01",
             "title": "SYN trade show 2026: selection of agency", "cites": []}]


TRADE_BID = "SYN-IUP/TS/2026/01"
TRADE_TERMS = {"close": "2026-12-18T15:00", "opening": "2026-12-19T15:00", "emd": "INR 2,00,000"}
RFP_CLAUSES = {"RFP 3.1": "close", "RFP 3.2": "opening", "RFP 4.2": "scope", "RFP 5.2": "emd"}


def clarifications(extra_no=False):
    """B13.18 Synthetic UP09 committee responses read with the corrigendum column."""
    rows = [{"q": 1, "clause": "RFP 4.2", "query": "Clarify venue count", "response": "As per RFP",
             "corrigendum": "No"},
            {"q": 2, "clause": "RFP 5.2", "query": "Reduce EMD", "response": "EMD revised", "corrigendum": "Yes",
             "change": {"field": "emd", "value": "INR 1,00,000"}}]
    if extra_no:
        rows.append({"q": 3, "clause": "RFP 3.1", "query": "Extend bid due date to 2026-12-22T15:00",
                     "response": "As per RFP", "corrigendum": "No",
                     "change": {"field": "close", "value": "2026-12-22T15:00"}})
    return rows


def davos_versions(open_plus_one=False):
    """B13.19 Synthetic UP08 published versions keyed by bid ID and milestone label."""
    rows = [{"version": 1, "published": "2026-11-28T10:00", "bid_id": DAVOS_BID,
             "milestones": {"bid_close": "2026-12-14T21:00", "bid_open": "2026-12-15T21:00",
                            "pre_bid": "2026-12-03T11:00"}},
            {"version": 2, "published": "2026-12-01T18:00", "bid_id": "GEM / 2026 / B / 8355364",
             "milestones": {"bid_close": "2026-12-14T21:00", "bid_open": "2026-12-15T21:00",
                            "pre_bid": "2026-12-04T11:00"}}]
    if open_plus_one:
        rows.append({"version": 3, "published": "2026-12-12T17:00", "bid_id": DAVOS_BID,
                     "milestones": {"bid_close": "2026-12-14T21:00", "bid_open": "2026-12-16T21:00"}})
    return rows


TENDER = "2026_SYN_UPPWD_88001_1"


def lot_events(cancel_lot_two=False, drop_change=False):
    """B13.20 Synthetic UP05 event list for a two-lot tender: publication, one dated revision per lot."""
    rows = [{"seq": 1, "tender": TENDER, "lot": "1", "kind": "published", "date": "2026-11-20",
             "terms": {"close": "2026-12-08T15:00", "emd": "INR 50,000"}},
            {"seq": 2, "tender": TENDER, "lot": "2", "kind": "published", "date": "2026-11-20",
             "terms": {"close": "2026-12-08T15:00", "emd": "INR 75,000"}},
            {"seq": 3, "tender": TENDER, "lot": "1", "kind": "corrigendum", "date": "2026-12-01",
             "terms": {"close": "2026-12-15T15:00"}},
            {"seq": 4, "tender": TENDER, "lot": "2", "kind": "corrigendum", "date": "2026-12-01",
             "terms": {"close": "2026-12-15T15:00"}}]
    if drop_change:
        rows = rows[:2]
    if cancel_lot_two:
        rows.append({"seq": 5, "tender": TENDER, "lot": "2", "kind": "cancelled", "date": "2026-12-05",
                     "confirmed": True})
    return rows


# ---------------------------------------------------------------- group 5: omissions
CURRENT_INDEX = {"url": "https://upeida.invalid/tenders/current", "rows": [], "message": "No Records Found"}
ARCHIVE_INDEX = [{"ref": "SYN-UPEIDA/EOI/2025/09", "title": "EOI - SYN expressway amenities 2025"},
                 {"ref": "SYN-UPEIDA/2025/44", "title": "SYN toll plaza maintenance 2025"}]


def homepage_links(insert_eoi=False):
    """B13.21 Synthetic UP10 homepage links; the change adds a visible EOI while the current index stays empty."""
    rows = [{"id": "H0", "kind": "eoi", "title": "EOI - SYN expressway amenities 2025", "ref": "SYN-UPEIDA/EOI/2025/09"},
            {"id": "HN", "kind": "other", "title": "SYN annual report", "ref": None}]
    if insert_eoi:
        rows.append({"id": "H1", "kind": "eoi", "title": "EOI - Vindhya Expressway", "ref": VINDHYA})
    return rows


UP_DISTRICTS = {"edition": "SYN-UP-DISTRICT-CODES (subset)", "date": "2026-04-01", "districts": [
    {"code": "SYN-UPD-LKO", "en": "Lucknow", "hi": "लखनऊ"}, {"code": "SYN-UPD-VNS", "en": "Varanasi", "hi": "वाराणसी"},
    {"code": "SYN-UPD-PRY", "en": "Prayagraj", "hi": "प्रयागराज"},
    {"code": "SYN-UPD-GBN", "en": "Gautam Buddha Nagar", "hi": "गौतम बुद्ध नगर"},
    {"code": "SYN-UPD-KNN", "en": "Kanpur Nagar", "hi": "कानपुर नगर"},
    {"code": "SYN-UPD-GKP", "en": "Gorakhpur", "hi": "गोरखपुर"}]}


def ad_territories(london=False):
    """B13.22 Synthetic UP02 circulation territories; the change sets one ad's territory to London."""
    return [{"id": "AD-SYN-0101", "territories": ["Lucknow", "गौतम बुद्ध नगर"]},
            {"id": "AD-SYN-0102", "territories": ["Bhopal", "लखनऊ"]},
            {"id": "AD-SYN-0103", "territories": ["London"] if london else ["Varanasi"]}]


def alias_variants(respell=False):
    """B13.23 Synthetic GeM and Invest UP buyer variants; the change respells the industrial department in English."""
    return [{"id": "V-GEM", "source": "gem", "label_en": "SYN Infrastructure and Industrial Development Department",
             "label_hi": None, "office": "SYN-OFF-IUP-LKO"},
            {"id": "V-IUP", "source": "investup",
             "label_en": "SYN Infrastucture & Industrial Devlopment Deptt." if respell
             else "SYN Infrastructure & Industrial Development Deptt.",
             "label_hi": "SYN अवस्थापना एवं औद्योगिक विकास विभाग", "office": "SYN-OFF-IUP-LKO"},
            {"id": "V-PWD", "source": "gem", "label_en": "SYN Public Works Department", "label_hi": None,
             "office": "SYN-OFF-PWD-LKO"},
            {"id": "V-X", "source": "gem", "label_en": "SYN Industrial Development Department", "label_hi": None,
             "office": None}]


DEPT_RECORDS = {"edition": "SYN-DEPARTMENT-RECORDS", "date": "2026-09-15", "departments": [
    {"id": "IIDD", "en": "SYN Infrastructure and Industrial Development Department",
     "hi": "SYN अवस्थापना एवं औद्योगिक विकास विभाग", "offices": ["SYN-OFF-IUP-LKO", "SYN-OFF-UPSIDA-KNP"]},
    {"id": "PWD", "en": "SYN Public Works Department", "hi": "SYN लोक निर्माण विभाग", "offices": ["SYN-OFF-PWD-LKO"]}]}

SECTOR_CHECKLIST = {"order": "SYN-ALLOC-2026-03", "order_date": "2026-03-25", "offices": [
    {"id": "SYN-OFF-UPPCL-LKO", "sector": "energy"}, {"id": "SYN-OFF-UPRVUNL", "sector": "energy"},
    {"id": "SYN-OFF-IRR-LKO-DIV1", "sector": "irrigation"}, {"id": "SYN-OFF-IRR-AGRA-DIV2", "sector": "irrigation"},
    {"id": "SYN-OFF-MED-DG", "sector": "health"}, {"id": "SYN-OFF-UPMSCL", "sector": "health"},
    {"id": "SYN-OFF-RD-COMM", "sector": "rural-development"}, {"id": "SYN-OFF-RD-DRDA-LKO", "sector": "rural-development"}]}


def sector_channels(drop_check=None):
    """B13.24 Synthetic verified buyers with tested publication routes; the change removes one irrigation check."""
    out = {o["id"]: {"buyer": "verified", "route": "https://etender.up.invalid/nicgep/app", "tested_on": "2026-12-10"}
           for o in SECTOR_CHECKLIST["offices"] if o["id"] != "SYN-OFF-RD-DRDA-LKO"}
    out["SYN-OFF-UPMSCL"]["route"] = "https://gem.invalid/"
    if drop_check:
        out[drop_check] = dict(out[drop_check], tested_on=None)
    return out


SECTOR_EXCEPTIONS = [{"office": "SYN-OFF-RD-DRDA-LKO", "reason": "no-publication-route-found", "dated": "2026-12-11",
                      "retest": "2027-01-11"}]
PORTAL_ORGS = [{"org": "SYN Public Works Department", "dept": "PWD"}, {"org": "SYN UP Jal Nigam", "dept": "URB"},
               {"org": "SYN UPEIDA", "dept": "IIDD"}, {"org": "SYN Irrigation and Water Resources", "dept": "IRR"},
               {"org": "SYN Unlisted Development Board", "dept": None}]


def fresh(value):
    return deepcopy(value)
