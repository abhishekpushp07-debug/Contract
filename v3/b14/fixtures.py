"""B14 synthetic fixtures modelled on the phase spec's examples; nothing here was observed on a real portal."""
from copy import deepcopy

SYNTHETIC = True
AS_OF = "2026-12-14"
PORTAL = "https://mp-portal.invalid"

# ---- group 1: sector map (labels modelled on public department names; links and codes are synthetic) ----
_SECTORS = (
    ("S1", "प्रशासन", (("gad", "सामान्य प्रशासन विभाग"), ("home", "गृह विभाग"), ("rev", "राजस्व विभाग"),
                      ("law", "विधि एवं विधायी कार्य विभाग"), ("parl", "संसदीय कार्य विभाग"), ("jail", "जेल विभाग"))),
    ("S2", "वित्त", (("fin", "वित्त विभाग"), ("ctax", "वाणिज्यिक कर विभाग"),
                    ("plan", "योजना, आर्थिक एवं सांख्यिकी विभाग"), ("coop", "सहकारिता विभाग"))),
    ("S3", "कृषि", (("agri", "किसान कल्याण तथा कृषि विकास विभाग"), ("horti", "उद्यानिकी एवं खाद्य प्रसंस्करण विभाग"),
                   ("ah", "पशुपालन एवं डेयरी विभाग"), ("fish", "मछुआ कल्याण तथा मत्स्य विकास विभाग"),
                   ("wrd", "जल संसाधन विभाग"), ("nvda", "नर्मदा घाटी विकास विभाग"))),
    ("S4", "ऊर्जा", (("energy", "ऊर्जा विभाग"), ("nre", "नवीन एवं नवकरणीय ऊर्जा विभाग"), ("mineral", "खनिज साधन विभाग"),
                    ("env", "पर्यावरण विभाग"))),
    ("S5", "स्वास्थ्य", (("phfw", "लोक स्वास्थ्य एवं परिवार कल्याण विभाग"), ("dme", "चिकित्सा शिक्षा विभाग"),
                        ("ayush", "आयुष विभाग"), ("gas", "भोपाल गैस त्रासदी राहत एवं पुनर्वास विभाग"),
                        ("phed", "लोक स्वास्थ्य यांत्रिकी विभाग"))),
    ("S6", "शिक्षा", (("school", "स्कूल शिक्षा विभाग"), ("higher", "उच्च शिक्षा विभाग"),
                     ("tech", "तकनीकी शिक्षा, कौशल विकास एवं रोजगार विभाग"), ("sports", "खेल एवं युवा कल्याण विभाग"),
                     ("culture", "संस्कृति विभाग"))),
    ("S7", "कल्याण", (("scw", "अनुसूचित जाति कल्याण विभाग"), ("tribal", "जनजातीय कार्य विभाग"),
                     ("obc", "पिछड़ा वर्ग तथा अल्पसंख्यक कल्याण विभाग"), ("wcd", "महिला एवं बाल विकास विभाग"),
                     ("sj", "सामाजिक न्याय एवं दिव्यांगजन कल्याण विभाग"),
                     ("food", "खाद्य, नागरिक आपूर्ति एवं उपभोक्ता संरक्षण विभाग"))),
    ("S8", "अधोसंरचना", (("pwd", "लोक निर्माण विभाग"), ("udh", "नगरीय विकास एवं आवास विभाग"),
                        ("prd", "पंचायत एवं ग्रामीण विकास विभाग"), ("transport", "परिवहन विभाग"),
                        ("aviation", "विमानन विभाग"), ("forest", "वन विभाग"))),
    ("S9", "उद्योग", (("industry", "औद्योगिक नीति एवं निवेश प्रोत्साहन विभाग"),
                     ("msme", "सूक्ष्म, लघु और मध्यम उद्यम विभाग"), ("sci", "विज्ञान एवं प्रौद्योगिकी विभाग"),
                     ("tourism", "पर्यटन विभाग"), ("labour", "श्रम विभाग"))),
)
DEPT_CODES = [code for _, _, items in _SECTORS for code, _ in items]
DEPT_LABELS = {code: label for _, _, items in _SECTORS for code, label in items}


def dept_url(code):
    return "%s/dept/%s" % (PORTAL, code)


def panels(same_label_link=False, tab_label=None):
    """Nine sector panels; each repeats its tab anchor as a heading link before its department links."""
    out = []
    for sid, label, items in _SECTORS:
        tab = {"id": sid, "label": tab_label[1] if tab_label and tab_label[0] == sid else label,
               "href": "#sector-" + sid.lower()}
        rows = [{"label": tab["label"], "href": tab["href"]}]
        rows += [{"label": dept, "href": dept_url(code)} for code, dept in items]
        if same_label_link and sid == "S4":
            rows.append({"label": "ऊर्जा", "href": dept_url("urja-mission")})
        rows.append({"label": "ऊपर जाएँ", "href": "#top"})
        out.append({"tab": tab, "items": rows})
    return out


def remit_links(tribal_title=False):
    return {"scw": {"label": DEPT_LABELS["scw"], "slug": "sc-st-welfare",
                    "title": "Scheduled Castes and Tribal Welfare" if tribal_title else "Scheduled Castes Welfare"},
            "tribal": {"label": DEPT_LABELS["tribal"], "slug": "tribal-affairs", "title": "Tribal Affairs"},
            "obc": {"label": DEPT_LABELS["obc"], "slug": "obc-minority-welfare", "title": "Backward Classes Welfare"}}


ALLOCATION_ORDERS = [
    {"id": "SYN-AO-2019-07", "effective": "2019-07-01", "clauses": {"scw": ["sc", "st"], "obc": ["obc"]}},
    {"id": "SYN-AO-2024-04", "effective": "2024-04-01", "clauses": {"scw": ["sc"], "tribal": ["st"], "obc": ["obc"]}},
]
SUBJECT_BUYERS = [
    {"id": "BUY-ST-HOSTELS", "subject": "st"},
    {"id": "BUY-SC-SCHOLAR", "subject": "sc"},
    {"id": "BUY-ST-2020", "subject": "st", "as_of": "2020-01-15"},
]

HEALTH_DEPTS = {"phfw": DEPT_LABELS["phfw"], "dme": DEPT_LABELS["dme"], "ayush": DEPT_LABELS["ayush"]}
HEALTH_DELEGATIONS = [
    {"order": "SYN-DO-PH-2023-02", "department": "phfw", "agency": "MPPHSCL", "scope": ["drugs", "equipment"],
     "effective": "2023-02-01"},
    {"order": "SYN-DO-ME-2024-06", "department": "dme", "agency": "MPPHSCL", "scope": ["equipment"],
     "effective": "2024-06-01"},
    {"order": "SYN-DO-AY-2022-09", "department": "ayush", "agency": "DIR-AYUSH", "scope": ["drugs"],
     "effective": "2022-09-01"},
]
HEALTH_ENTITIES = {
    "MPPHSCL": {"kind": "agency", "department": None},
    "DIR-AYUSH": {"kind": "directorate", "department": "ayush"},
    "H-DH-BPL": {"kind": "hospital", "department": "phfw"},
    "H-MCH-01": {"kind": "hospital", "department": "dme"},
    "H-AY-01": {"kind": "hospital", "department": "ayush"},
}


def central_orders(ayush_site=False):
    rc = {"id": "SYN-MPPHSCL-RC-0457", "issuer": "MPPHSCL", "for": "phfw", "scope": "drugs", "date": "2026-10-01",
          "delivery": ["H-DH-BPL"] + (["H-AY-01"] if ayush_site else [])}
    po = {"id": "SYN-MPPHSCL-PO-0512", "issuer": "MPPHSCL", "for": "dme", "scope": "equipment",
          "date": "2026-11-02", "delivery": ["H-MCH-01"]}
    return [rc, po]


def health(ayush_site=False):
    return (HEALTH_DEPTS, HEALTH_DELEGATIONS, HEALTH_ENTITIES, central_orders(ayush_site))


_MPPGCL = "SYN-CIN-MPPGCL-0001"


def energy(sarni=False):
    units = [
        {"unit": "SGTPS", "station": "Birsinghpur thermal power station", "site": "Birsinghpur, Umaria",
         "company": "M.P. Power Generating Co. Ltd.", "cin": _MPPGCL, "record": "SYN-UR-01"},
        {"unit": "SSTPP", "station": "Khandwa thermal power project", "site": "Dongaliya, Khandwa",
         "company": "MP Power Generating Company Limited", "cin": _MPPGCL, "record": "SYN-UR-02"},
        {"unit": "TR-BPL-400", "station": "400 kV substation", "site": "Bhopal",
         "company": "M.P. Power Transmission Co. Ltd.", "cin": "SYN-CIN-MPPTCL-0002", "record": "SYN-UR-03"},
        {"unit": "HYD-UNK", "station": "Small hydel unit", "site": "Unknown", "company": "Unstated",
         "cin": "", "record": "SYN-UR-04"},
    ]
    if sarni:
        units.insert(1, {"unit": "STPS", "station": "Sarni thermal power station", "site": "Sarni, Betul",
                         "company": "MPPGCL", "cin": _MPPGCL, "record": "SYN-UR-05"})
    return units


LOCAL_REGISTERS = {
    "municipal": [{"code": "ULB-BPL", "name": "Bhopal Municipal Corporation", "jurisdiction": "Bhopal"},
                  {"code": "ULB-SHR", "name": "Sehore Municipal Council", "jurisdiction": "Sehore"}],
    "development-authority": [{"code": "DA-BDA", "name": "Bhopal Development Authority", "jurisdiction": "Bhopal"},
                              {"code": "DA-IDA", "name": "Indore Development Authority", "jurisdiction": "Indore"}],
    "panchayat": [{"code": "ZP-BPL", "name": "Zila Panchayat Bhopal", "jurisdiction": "Bhopal"},
                  {"code": "JP-BRS", "name": "Janpad Panchayat Berasia", "jurisdiction": "Bhopal"}],
    "district-office": [{"code": "COL-BPL", "name": "Collectorate Bhopal", "jurisdiction": "Bhopal"},
                        {"code": "COL-UMR", "name": "Collectorate Umaria", "jurisdiction": "Umaria"},
                        {"code": "COL-NEW", "name": "Collectorate (new district)", "jurisdiction": "New"}]}


def local_orders(drop_bda=False):
    rows = [
        {"order": "SYN-UDH-2021-11", "office": "ULB-BPL", "jurisdiction": "Bhopal", "parent": "udh",
         "effective": "2021-11-01"},
        {"order": "SYN-UDH-2021-12", "office": "ULB-SHR", "jurisdiction": "Sehore", "parent": "udh",
         "effective": "2021-12-01"},
        {"order": "SYN-UDH-2020-03", "office": "DA-BDA", "jurisdiction": "Bhopal", "parent": "udh",
         "effective": "2020-03-01"},
        {"order": "SYN-UDH-2020-04", "office": "DA-IDA", "jurisdiction": "Indore", "parent": "udh",
         "effective": "2020-04-01"},
        {"order": "SYN-PRD-2022-01", "office": "ZP-BPL", "jurisdiction": "Bhopal", "parent": "prd",
         "effective": "2022-01-01"},
        {"order": "SYN-PRD-2022-02", "office": "JP-BRS", "jurisdiction": "Sehore", "parent": "prd",
         "effective": "2022-02-01"},
        {"order": "SYN-REV-2019-05", "office": "COL-BPL", "jurisdiction": "Bhopal", "parent": "rev",
         "effective": "2019-05-01"},
        {"order": "SYN-REV-2019-06", "office": "COL-UMR", "jurisdiction": "Umaria", "parent": "rev",
         "effective": "2019-06-01"},
        {"order": "SYN-REV-2027-01", "office": "COL-NEW", "jurisdiction": "New", "parent": "rev",
         "effective": "2027-01-01"},
    ]
    return [r for r in rows if not (drop_bda and r["office"] == "DA-BDA")]


def g1(**kw):
    return (panels(tab_label=kw.get("tab_label")), remit_links(), ALLOCATION_ORDERS, SUBJECT_BUYERS, health(),
            energy(), LOCAL_REGISTERS, local_orders(), AS_OF)


# ---- group 2: MP Tenders (page shapes modelled on the spec; hosts, IDs and counts are synthetic) ----
MPT = "https://mptenders.invalid"
ORG_ROWS = [[1, "Public Works Department", 14], [2, "Urban Administration and Development", 9],
            [3, "Water Resources Department", 6], [4, "Finance Department", 1]]


def org_pages(expired=False):
    view = {"route": "public-org-view", "url": MPT + "/org-view", "status": 200,
            "text": "Tenders by Organisation", "headers": ["S.No", "Organisation Name", "Tender Count"],
            "rows": deepcopy(ORG_ROWS)}
    if expired:
        view["text"] = "Your session has expired. Please login again. Tenders by Organisation"
    export = {"route": "authorised-export", "url": MPT + "/export/org.csv", "status": 200, "text": "",
              "headers": ["S.No", "Organisation Name", "Tender Count"], "rows": deepcopy(ORG_ROWS)}
    return {"export": export, "view": view}


FILTERS = {"stage": "active", "from": "2026-12-01", "to": "2026-12-14"}


def org_view(filters=None):
    return {"filters": dict(filters or FILTERS), "rows": [
        {"tender_id": "2026_PWD_400101_1", "organisation": "Public Works Department||CE Bhopal Zone",
         "office_district": "Bhopal"},
        {"tender_id": "2026_UAD_400202_1", "organisation": "Urban Administration and Development||BMC Bhopal",
         "office_district": "Bhopal"},
        {"tender_id": "2026_WRD_400303_1", "organisation": "Water Resources Department||EE Indore",
         "office_district": "Indore"},
        {"tender_id": "2026_PHED_400404_1", "organisation": "Public Health Engineering||EE Sehore",
         "office_district": "Sehore"}]}


def loc_view(other_district=False, filters=None):
    return {"filters": dict(filters or FILTERS), "rows": [
        {"tender_id": "2026_PWD_400101_1", "district": "Bhopal"},
        {"tender_id": "2026_UAD_400202_1", "district": "Raisen" if other_district else "Bhopal"},
        {"tender_id": "2026_WRD_400303_1", "district": "Indore"},
        {"tender_id": "2026_FIN_412345_1", "district": "Bhopal"}]}


def rfp_notices(session_link=False):
    detail = (MPT + "/nicgep/app;jsessionid=SYNTHETIC0?id=2026_FIN_412345_1&session=T" if session_link
              else MPT + "/tender/2026_FIN_412345_1")
    return [{"id": "MP09-SYN-01", "department": "Finance", "project_ref": "IFMIS-NG/SI/2026/01",
             "detail_url": detail},
            {"id": "MP09-SYN-02", "department": "Revenue", "project_ref": "RCMS/SI/2026/04",
             "detail_url": MPT + "/nicgep/app?page=FrontEndLatestActiveTenders&session=T"}]


def rfp_listing(drop_finance=False):
    rows = [{"tender_id": "2026_FIN_412345_1", "organisation": "Finance Department||Directorate of Treasuries",
             "reference": "MPSeDC/IFMIS-NG/SI/2026/01"},
            {"tender_id": "2026_PWD_400101_1", "organisation": "Public Works Department||CE Bhopal Zone",
             "reference": "PWD/BPL/2026/77"}]
    return [r for r in rows if not (drop_finance and r["tender_id"].startswith("2026_FIN"))]


MPPGCL_VERIFIED = {"cin": "SYN-CIN-MPPGCL-0001",
                   "names": ["Madhya Pradesh Power Generating Company Limited", "M.P. Power Generating Co. Ltd."]}
EPUB = "https://epublish.invalid"


def enquiry_links(other_utility=False):
    return [{"id": "ENQ-SGTPS", "href": EPUB + ("/list?org=mpptcl" if other_utility else "/list?org=mppgcl-sgtps"),
             "notices": ["SYN-ENQ-2026-101", "SYN-ENQ-2026-102"]},
            {"id": "ENQ-SSTPP", "href": EPUB + "/list?org=mppgcl-sstpp", "notices": ["SYN-ENQ-2026-201"]}]


LANDINGS = {
    EPUB + "/list?org=mppgcl-sgtps": {"organisation": "Madhya Pradesh Power Generating Company Limited||CE (Purchase)"},
    EPUB + "/list?org=mppgcl-sstpp": {"organisation": "M.P. Power Generating Co. Ltd.||SSTPP Khandwa"},
    EPUB + "/list?org=mpptcl": {"organisation": "Madhya Pradesh Power Transmission Company Limited||CE (Procurement)"},
}

MP_OFFICES = [{"code": "OFF-SGTPS", "issuer": "Madhya Pradesh Power Generating Company Limited", "unit": "SGTPS"},
              {"code": "OFF-PWD-BPL", "issuer": "Public Works Department Madhya Pradesh", "unit": "CE-BPL"}]


def central_notices(union_site_in_mp=False):
    return [{"id": "GEM/2026/B/6100001", "source": "gem", "issuer": "Madhya Pradesh Power Generating Company Limited",
             "unit": "SGTPS", "delivery_state": "Madhya Pradesh"},
            {"id": "GEM/2026/B/6100002", "source": "gem", "issuer": "Public Works Department Madhya Pradesh",
             "unit": "CE-BPL", "delivery_state": "Madhya Pradesh"},
            {"id": "SYN-CPPP-2026-0042", "source": "central", "issuer": "Central Public Works Department",
             "unit": "CPWD-DIV-9", "delivery_state": "Madhya Pradesh" if union_site_in_mp else "Rajasthan"},
            {"id": "GEM/2026/B/6100003", "source": "gem", "issuer": "Rajasthan Public Works Department",
             "unit": "CE-JPR", "delivery_state": "Rajasthan"}]


# ---- group 3: health, power and districts (T-numbers and dates from the spec; files and texts synthetic) ----
PHSCL = "https://mpphscl.invalid/files/"


def mp05_sections(repeat_958=False):
    active = {"heading": "Active Tenders", "rows": [
        {"ref": "T-957", "files": [PHSCL + "T957-nit.pdf", PHSCL + "T957-boq.xls"]},
        {"ref": "T-958", "files": [PHSCL + "T958-nit.pdf"]},
        {"ref": "T-959", "files": [PHSCL + "T959-nit.pdf"]}]}
    updates = {"heading": "Latest Updates", "rows": [
        {"ref": "T-957", "files": [PHSCL + "T957-boq.xls", PHSCL + "T957-prebid.pdf"]}]}
    corrigendum = {"heading": "Latest Corrigendum", "rows": [
        {"ref": "T - 959", "files": [PHSCL + "T959-corr1.pdf"]}]}
    if repeat_958:
        updates["rows"].append({"ref": "T-958", "files": [PHSCL + "T958-nit.pdf", PHSCL + "T958-addendum1.pdf"]})
    return [active, updates, corrigendum]


ATTACHMENT_ROUTES = ("mp06-direct",)


def mppgcl_files(quantity="5,000"):
    calendar = {"name": "SYN-MPPGCL-calendar-2027.pdf", "route": "mp06-direct", "pages": [
        "MPPGCL enquiry (synthetic). Printing and supply of wall calendars 2027. Quantity: %s Nos." % quantity,
        "Last date of receipt of offers: 07.12.2026 up to 15:00 hrs (IST). Offers received late are not opened."]}
    diary = {"name": "SYN-MPPGCL-diary-2027.pdf", "route": "mp06-direct", "pages": [
        "MPPGCL enquiry (synthetic). Supply of diaries 2027. Quantity: 1,200 Nos.",
        "Terms page.", "Last date of submission of offers: 09.12.2026 till 17:30 hours"]}
    return [calendar, diary]


def utility_notices(ash_between=False):
    rows = [
        {"id": "SYN-MPPGCL-E-01", "title": "Supply of boiler tube spares", "text": "Price payable by MPPGCL."},
        {"id": "SYN-MPPGCL-E-02", "title": "Supply of coal mill grinding rollers", "text": "Price payable by MPPGCL."},
        {"id": "SYN-MPPGCL-W-03", "title": "Civil works for ash dyke raising", "text": "Works contract."},
        {"id": "SYN-MPPGCL-R-04", "title": "Registration of transporters for fly ash", "text": "No purchase."},
        {"id": "SYN-MPPGCL-D-05", "title": "Allocation of dry fly ash to brick makers",
         "text": "Price to be paid by the allottee to MPPGCL."},
    ]
    if ash_between:
        rows.insert(1, {"id": "SYN-MPPGCL-D-06", "title": "Dry ash from SGTPS silos for supply to cement units",
                        "text": "Allocation of dry ash; price to be paid by the allottee to MPPGCL."})
    return rows


TOURISM_TENDERS = ["02/MPTB/TRG/2020", "07/MPTB/DM/2021"]


def tourism_items(hindi_job=False):
    rows = [{"id": "MP08-01", "lang": "en", "heading": "Cancellation of Tender No. 02/MPTB/TRG/2020"},
            {"id": "MP08-02", "lang": "hi", "heading": "निविदा क्रमांक ०२/MPTB/TRG/२०२० निरस्त करने संबंधी सूचना"},
            {"id": "MP08-04", "lang": "en", "heading": "Request for Proposal for digital media agency"},
            {"id": "MP08-05", "lang": "en", "heading": "Engagement of Assistant Manager on contractual basis"}]
    if hindi_job:
        rows.insert(2, {"id": "MP08-03", "lang": "hi", "heading": "संविदा आधार पर सहायक प्रबंधक के पदों हेतु भर्ती विज्ञापन"})
    return rows


BHOPAL_ACTIVE = {"status": 200, "rows": [], "message": "No Records Found"}


def bhopal_archive(committee=False):
    rows = [{"id": "MP11-SYN-2024-03-11", "date": "2024-03-11", "title": "Hiring of vehicles for general election 2024",
             "text": "Sealed rates are invited from vehicle owners and agencies for hire of vehicles."},
            {"id": "MP11-SYN-2024-02-02", "date": "2024-02-02", "title": "Order on election duty staff",
             "text": "Order: staff are deputed for election duty."}]
    if committee:
        rows.append({"id": "MP11-SYN-2024-03-20", "date": "2024-03-20",
                     "title": "Constitution of committee for vehicle hire",
                     "text": "A committee is constituted to open and evaluate the sealed rates invited for vehicle hire."})
    return rows


def mp05_captures(repeat=False):
    caps = [{"id": "CAP-1", "sections": mp05_sections()}]
    if repeat:
        caps.append({"id": "CAP-2", "sections": list(reversed(mp05_sections())) + mp05_sections()[:1]})
    return caps


# ---- group 4: changes to terms (20 May EOI, 9 Jul deadline, clause 19(i) from the spec; values synthetic) ----
EOI_REF = "SYN-MPPGCL/SGTPS/EOI/2026/05"
EOI = {"ref": EOI_REF, "date": "2026-05-20", "closing": "2026-06-10T15:00",
       "clauses": {"12": "Eligibility: two similar works in five years",
                   "19(i)": "Earnest money deposit Rs 2,00,000 by demand draft"}}


def correction(deposit="Earnest money deposit Rs 1,00,000 by demand draft or bank guarantee", cited_ref=EOI_REF,
               cited_date="20.05.2026"):
    return {"id": "MP07-SYN-P1", "page": 1, "visual_check": "pending", "announces": ["closing", "19(i)"],
            "cites": {"ref": cited_ref, "date": cited_date},
            "items": [{"field": "closing", "value": "2026-07-09T15:00"},
                      {"field": "clause", "clause": "19(i)", "value": deposit}]}


def mp05_attachments(cs_in_corrigendum=False):
    return [{"section": "Latest Updates", "t": "T-874", "file": "T874-status.pdf",
             "text": "Final status: rate contract finalised for lot 1 to 4"},
            {"section": "Latest Corrigendum", "t": "T-938", "file": "T938-clar.pdf",
             "text": "Clarification to pre-bid queries raised by bidders"},
            {"section": "Latest Corrigendum" if cs_in_corrigendum else "Latest Updates", "t": "T-902",
             "file": "T902-cs.pdf", "text": "Comparative statement of technical bids"},
            {"section": "Latest Corrigendum", "t": "T-938", "file": "T938-corr2.pdf",
             "text": "Corrigendum 2: bid due date extended"}]


DM_TITLE = "Extension of date - RFP for digital media agency"


def tourism_extensions(second=False, second_signed="Extension No. 2 dated 19.10.2026 (signed)"):
    rows = [{"id": "MP08-EXT-01", "title": DM_TITLE, "issued": "2026-10-05", "bytes": "synthetic extension one",
             "signed_text": "Extension No. 1 dated 05.10.2026 (signed)"},
            {"id": "MP08-EXT-09", "title": "Extension of date - RFP for training partner", "issued": "2026-09-01",
             "bytes": "synthetic training extension", "signed_text": "Extension No. 1 dated 01.09.2026 (signed)"}]
    if second:
        rows.append({"id": "MP08-EXT-02", "title": "Extension of Date - RFP for Digital Media Agency",
                     "issued": "2026-10-19", "bytes": "synthetic extension two", "signed_text": second_signed})
    return rows


ELECTION_ORIGINALS = [{"id": "MP11-SYN-2023-07-CCTV", "ref": "ELEC/BPL/2023/118", "service": "CCTV"},
                      {"id": "MP11-SYN-2023-07-FLEX", "ref": "ELEC/BPL/2023/119", "service": "flex"}]


def election_revisions(drop_cctv_ref=False):
    cctv = {"id": "MP11-SYN-2023-08-CCTV", "title": "Revised rates - election material",
            "printed_ref": None if drop_cctv_ref else "ELEC / BPL / 2023 / 118",
            "schedule_service": "CCTV cameras with recording at counting centre"}
    flex = {"id": "MP11-SYN-2023-08-FLEX", "title": "Revised rates - election material",
            "printed_ref": "ELEC/BPL/2023/119", "schedule_service": "Flex banner printing"}
    return [cctv, flex]


def round_events(reissue_lot=False):
    rows = [{"id": "EV1", "date": "2026-08-01", "tender": "T-801", "call": 1, "kind": "publish", "lots": [1, 2]},
            {"id": "EV2", "date": "2026-09-10", "tender": "T-801", "call": 1, "lot": 1, "kind": "result",
             "outcome": "awarded"},
            {"id": "EV3", "date": "2026-09-12", "tender": "T-801", "call": 1, "lot": 2, "kind": "cancel"},
            {"id": "EV4", "date": "2026-08-05", "tender": "T-810", "call": 1, "kind": "publish", "lots": [1]},
            {"id": "EV5", "date": "2026-09-01", "tender": "T-810", "call": 1, "kind": "cancel"},
            {"id": "EV6", "date": "2026-09-20", "tender": "T-845", "call": 1, "kind": "publish", "lots": [1],
             "cites": {"tender": "T-810", "call": 1}}]
    if reissue_lot:
        rows.append({"id": "EV7", "date": "2026-10-01", "tender": "T-866", "call": 1, "kind": "publish",
                     "lots": [1], "cites": {"tender": "T-801", "call": 1, "lot": 2}})
    return rows


# ---- group 5: omissions (energy /Errors 200 from the spec; every other observation is synthetic) ----
def link_observations(error_codes=("energy",), missing_content=("aviation",), fixed=()):
    out = {}
    for code in DEPT_CODES:
        href = dept_url(code)
        if code in error_codes and code not in fixed:
            out[href] = {"final_url": PORTAL + "/Errors", "status": 200, "title": "Error",
                         "body": "An unexpected error has occurred."}
        elif code in missing_content and code not in fixed:
            out[href] = {"final_url": href + "/home", "status": 200, "title": "Home", "body": "Welcome"}
        else:
            out[href] = {"final_url": href + "/home", "status": 200, "title": DEPT_LABELS[code],
                         "body": DEPT_LABELS[code] + " (synthetic page)"}
    return out


NOW = "2026-12-14T12:00"


def mp05_dates(opening_only=False):
    t958 = ([{"label": "Technical Bid Opening Date", "value": "2026-12-19T11:00"}] if opening_only else
            [{"label": "Last Date of Submission", "value": "2026-12-18T17:00"},
             {"label": "Technical Bid Opening Date", "value": "2026-12-19T11:00"}])
    return [{"t": "T-957", "section": "Active Tenders",
             "dates": [{"label": "Last Date of Submission", "value": "2026-12-20T17:00"},
                       {"label": "Bid Opening Date", "value": "2026-12-21T11:00"}]},
            {"t": "T-958", "section": "Active Tenders", "dates": t958},
            {"t": "T-959", "section": "Active Tenders",
             "dates": [{"label": "Last Date of Submission", "value": "2026-12-12T17:00"},
                       {"label": "Bid Opening Date", "value": "2026-12-13T11:00"}]},
            {"t": "T-955", "section": "Active Tenders",
             "dates": [{"label": "Last Date of Submission", "value": "2026-12-30T17:00"}]}]


SIGNED = {"T-959": {"cutoff": "2026-12-28T17:00"}, "T-955": {"cancelled": True}}


def captured_ids():
    rows = [{"tender_id": "2026_SYN_5000%02d_1" % n, "stage": "active", "published": "2026-12-%02d" % n}
            for n in range(1, 12)]
    rows += [{"tender_id": "2026_SYN_500003_1", "stage": "active", "published": "2026-12-03"},
             {"tender_id": "2026_SYN_500090_1", "stage": "active", "published": "2026-11-28"},
             {"tender_id": "2026_SYN_500091_1", "stage": "cancelled", "published": "2026-12-05"}]
    return rows


def dashboard(with_cancelled=False, breakdown=True):
    board = {"captured_at": "2026-12-14T09:00", "period": {"from": "2026-12-01", "to": "2026-12-14"},
             "stages": ["active", "cancelled"] if with_cancelled else ["active"],
             "count": 14 if with_cancelled else 12}
    if breakdown:
        board["by_stage"] = {"active": 12, "cancelled": 2} if with_cancelled else {"active": 12}
    return board


def archive_samples(gap_month=False):
    return [{"buyer": "Jabalpur district", "kind": "district", "name": "Jabalpur", "periods": {
                "2026-08": {"status": 200, "rows": 4, "pages": [1, 1]},
                "2026-09": {"status": 503, "rows": 0} if gap_month else {"status": 200, "rows": 3, "pages": [1, 1]},
                "2026-10": {"status": 200, "rows": 0, "message": "No Records Found"}}},
            {"buyer": "Indore Municipal Corporation", "kind": "municipal", "name": "Indore", "periods": {
                "2026-08": {"status": 200, "rows": 6, "pages": [1, 2]},
                "2026-09": {"status": 200, "rows": 0, "message": ""},
                "2026-10": {"status": 200, "rows": 2, "pages": [1, 1]}}},
            {"buyer": "Bhopal district", "kind": "district", "name": "Bhopal", "periods": {
                "2026-10": {"status": 200, "rows": 0, "message": "No Records Found"}}}]


UNROUTED = ("parl", "jail", "gas")
ROUTES = {code: None if code in UNROUTED else "MPT-ORG-" + code for code in DEPT_CODES}
ALIASES = {"Public Works Department": "pwd", "Urban Administration and Development": "udh",
           "Water Resources Department": "wrd", "Finance Department": "fin"}


def portal_orgs(extra_buyer=False):
    names = [row[1] for row in ORG_ROWS]
    return names + (["SYN State Skill Mission Board"] if extra_buyer else [])


ATTACHMENT_STATES = [{"id": "T-959/T959-corr1.pdf", "state": "resolved"},
                     {"id": "T-958/T958-addendum1.pdf", "state": "unread"},
                     {"id": "SYN-MPPGCL-diary-2027.pdf", "state": "resolved"}]
OWNERS = {"unmatched-department": "mp-roster-owner", "portal-only-buyer": "mp-roster-owner",
          "route-gap": "mp-route-owner", "unresolved-attachment": "mp-files-owner",
          "unmatched-local-unit": "mp-local-owner", "stale-source": "mp-source-owner"}
