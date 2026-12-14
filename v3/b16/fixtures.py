"""B16 synthetic fixtures modelled on the phase spec's shapes; every value is a synthetic replica, never an observation."""
from copy import deepcopy

SYNTHETIC = True

# ---------------------------------------------------------------- group 1: Marathi office history (MH01-MH05, MH07)
# (selector code, Marathi heading, English search label); 43 unchanged headings plus the three 24 June successors.
DEPARTMENTS = [
    (1, "सामान्य प्रशासन विभाग", "General Administration"), (2, "गृह विभाग", "Home"),
    (3, "महसूल व वन विभाग", "Revenue and Forest"), (4, "वित्त विभाग", "Finance"), (5, "नियोजन विभाग", "Planning"),
    (6, "कृषी विभाग", "Agriculture"), (7, "सार्वजनिक बांधकाम विभाग", "Public Works"),
    (8, "जलसंपदा विभाग", "Water Resources"), (9, "नगर विकास विभाग", "Urban Development"),
    (11, "ग्राम विकास विभाग", "Rural Development"), (12, "शालेय शिक्षण विभाग", "School Education"),
    (13, "उच्च व तंत्र शिक्षण विभाग", "Higher and Technical Education"),
    (14, "वैद्यकीय शिक्षण व औषधी द्रव्ये विभाग", "Medical Education and Drugs"),
    (15, "सार्वजनिक आरोग्य विभाग", "Public Health"), (16, "गृहनिर्माण विभाग", "Housing"),
    (17, "पर्यावरण व वातावरणीय बदल विभाग", "Environment and Climate Change"),
    (18, "पाणीपुरवठा व स्वच्छता विभाग", "Water Supply and Sanitation"), (19, "आदिवासी विकास विभाग", "Tribal Development"),
    (20, "सामाजिक न्याय व विशेष सहाय्य विभाग", "Social Justice and Special Assistance"),
    (21, "महिला व बालविकास विभाग", "Women and Child Development"),
    (22, "अन्न, नागरी पुरवठा व ग्राहक संरक्षण विभाग", "Food, Civil Supplies and Consumer Protection"),
    (23, "विधी व न्याय विभाग", "Law and Judiciary"), (24, "संसदीय कार्य विभाग", "Parliamentary Affairs"),
    (25, "पर्यटन विभाग", "Tourism"), (26, "सांस्कृतिक कार्य विभाग", "Cultural Affairs"),
    (27, "मराठी भाषा विभाग", "Marathi Language"), (28, "अल्पसंख्याक विकास विभाग", "Minority Development"),
    (29, "इतर मागास बहुजन कल्याण विभाग", "Other Backward Bahujan Welfare"),
    (30, "कौशल्य विकास व उद्योजकता विभाग", "Skill Development and Entrepreneurship"),
    (31, "मृद व जलसंधारण विभाग", "Soil and Water Conservation"), (32, "सहकार व पणन विभाग", "Cooperation and Marketing"),
    (33, "मदत व पुनर्वसन विभाग", "Relief and Rehabilitation"), (34, "माहिती तंत्रज्ञान विभाग", "Information Technology"),
    (35, "रोजगार हमी योजना विभाग", "Employment Guarantee Scheme"), (36, "दिव्यांग कल्याण विभाग", "Divyang Welfare"),
    (37, "बंदरे विकास विभाग", "Ports Development"), (38, "मत्स्यव्यवसाय विभाग", "Fisheries"),
    (39, "फलोत्पादन विभाग", "Horticulture"), (40, "वस्त्रोद्योग विभाग", "Textiles"), (41, "परिवहन विभाग", "Transport"),
    (42, "राज्य उत्पादन शुल्क विभाग", "State Excise"), (43, "क्रीडा व युवक कल्याण विभाग", "Sports and Youth Welfare"),
    (44, "नागरी हवाई वाहतूक विभाग", "Civil Aviation"),
    (52, "उद्योग विभाग", "Industries"), (53, "ऊर्जा विभाग", "Energy"), (54, "कामगार विभाग", "Labour"),
]
COMBINED = (10, "उद्योग, ऊर्जा व कामगार विभाग", "Industries, Energy and Labour")
SEARCH_LABELS = {mr: en for _code, mr, en in DEPARTMENTS + [COMBINED]}
ENERGY = "ऊर्जा विभाग"
TEMPLATE = "नमुना विभाग"  # hidden template heading that the page never shows


def headings(version="2026-06-24"):
    """Heading order of a dated directory version; 23 June still shows the combined code-10 heading."""
    rows = [d for d in DEPARTMENTS if d[0] < 52]
    return rows + ([COMBINED] if version < "2026-06-24" else [d for d in DEPARTMENTS if d[0] >= 52])


def directory_html(version="2026-06-24", commented_energy=False, visible_energy_copy=False, extra=()):
    """MH01-like page: visible h3 headings, one hidden template and optional commented or visible Energy copies."""
    parts = ["<html><body><main>", '<h3 hidden class="dept">%s</h3>' % TEMPLATE]
    for code, mr, _en in list(headings(version)) + list(extra):
        parts.append('<section class="dept"><h3>%s</h3><ul><li><a href="https://d%02d.mh-directory.invalid/">%s</a>'
                     "</li></ul></section>" % (mr, code, mr))
        if commented_energy and mr == ENERGY:
            parts.append("<!-- <section class=\"dept\"><h3>%s</h3></section> -->" % ENERGY)
    if visible_energy_copy:
        parts.append('<section class="dept"><h3>%s</h3></section>' % ENERGY)
    parts.append('<footer><h4>संपर्क</h4></footer></main></body></html>')
    return "\n".join(parts)


KIND_BY_SLOT = {0: "department", 1: "directorate"}
# three repeated URLs: (heading index, slot) re-uses the URL of (heading index, slot)
REPEATS = {(17, 1): (8, 1), (33, 2): (2, 2), (34, 0): (0, 0)}


def directory_links(spaced_repeat=False):
    """MH01-like link table: 170 links under 46 headings (32 headings carry 4 links, 14 carry 3)."""
    rows, index = [], {}
    for i, (_code, mr, _en) in enumerate(headings()):
        for slot in range(4 if i < 32 else 3):
            if slot in KIND_BY_SLOT:
                kind = KIND_BY_SLOT[slot]
            elif slot == 2:
                kind = "authority" if i % 2 else "company"
            else:
                kind = "service" if i % 2 == 0 else "social"
            index[(i, slot)] = {"heading": mr, "slot": slot, "kind": kind,
                                "url": "https://d%02d-l%d.mh-directory.invalid/" % (i, slot)}
            rows.append(index[(i, slot)])
    for target, source in REPEATS.items():
        index[target]["url"] = index[source]["url"]
        index[target]["kind"] = index[source]["kind"]
    if spaced_repeat:
        index[(17, 1)]["url"] = index[(17, 1)]["url"] + "   "
    return rows


# (corp ID, legal name, short name, MH01 parent heading, holding parent ID)
CORPORATIONS = [
    ("SYN-CORP-01", "Maharashtra Industrial Development Corporation", "MIDC", "उद्योग विभाग", None),
    ("SYN-CORP-02", "Maharashtra State Electricity Board Holding Company Limited", "MSEB Holding", "ऊर्जा विभाग", None),
    ("SYN-CORP-03", "Maharashtra State Electricity Distribution Company Limited", "MSEDCL", "ऊर्जा विभाग",
     "SYN-CORP-02"),
    ("SYN-CORP-04", "Maharashtra State Electricity Transmission Company Limited", "MAHATRANSCO", "ऊर्जा विभाग",
     "SYN-CORP-02"),
    ("SYN-CORP-05", "Maharashtra State Power Generation Company Limited", "MAHAGENCO", "ऊर्जा विभाग", "SYN-CORP-02"),
    ("SYN-CORP-06", "City and Industrial Development Corporation of Maharashtra Limited", "CIDCO", "नगर विकास विभाग",
     None),
    ("SYN-CORP-07", "Maharashtra State Road Development Corporation Limited", "MSRDC", "सार्वजनिक बांधकाम विभाग", None),
    ("SYN-CORP-08", "Maharashtra State Road Transport Corporation", "MSRTC", "परिवहन विभाग", None),
    ("SYN-CORP-09", "Maharashtra Tourism Development Corporation Limited", "MTDC", "पर्यटन विभाग", None),
    ("SYN-CORP-10", "Maharashtra State Warehousing Corporation", "MSWC", "सहकार व पणन विभाग", None),
    ("SYN-CORP-11", "Maharashtra Small Scale Industries Development Corporation Limited", "MSSIDC", "उद्योग विभाग",
     None),
    ("SYN-CORP-12", "Maharashtra Agro Industries Development Corporation Limited", "MAIDC", "कृषी विभाग", None),
    ("SYN-CORP-13", "Maharashtra State Police Housing and Welfare Corporation Limited", "MSPHWC", "गृह विभाग", None),
    ("SYN-CORP-14", "Maharashtra Krishna Valley Development Corporation", "MKVDC", "जलसंपदा विभाग", None),
    ("SYN-CORP-15", "Godavari Marathwada Irrigation Development Corporation", "GMIDC", "जलसंपदा विभाग", None),
    ("SYN-CORP-16", "Vidarbha Irrigation Development Corporation", "VIDC", "जलसंपदा विभाग", None),
    ("SYN-CORP-17", "Tapi Irrigation Development Corporation", "TIDC", "जलसंपदा विभाग", None),
    ("SYN-CORP-18", "Konkan Irrigation Development Corporation", "KIDC", "जलसंपदा विभाग", None),
    ("SYN-CORP-19", "Maharashtra Airport Development Company Limited", "MADC", "नागरी हवाई वाहतूक विभाग", None),
    ("SYN-CORP-20", "Maharashtra State Textile Corporation Limited", "MSTC", "वस्त्रोद्योग विभाग", None),
    ("SYN-CORP-21", "Mahatma Phule Backward Class Development Corporation Limited", "MPBCDC",
     "सामाजिक न्याय व विशेष सहाय्य विभाग", None),
    ("SYN-CORP-22", "Maharashtra State Cooperative Tribal Development Corporation Limited", "MSCTDC",
     "आदिवासी विकास विभाग", None),
    ("SYN-CORP-23", "Maharashtra State Handicapped Finance and Development Corporation", "MSHFDC",
     "दिव्यांग कल्याण विभाग", None),
    ("SYN-CORP-24", "Maharashtra Film Stage and Cultural Development Corporation Limited", "MFSCDC",
     "सांस्कृतिक कार्य विभाग", None),
    ("SYN-CORP-25", "Maharashtra State Seeds Corporation Limited", "MAHABEEJ", "कृषी विभाग", None),
    ("SYN-CORP-26", "Maharashtra Metro Rail Corporation Limited", "MAHAMETRO", "नगर विकास विभाग", None),
    ("SYN-CORP-27", "Maharashtra State Mining Corporation Limited", "MSMC", "उद्योग विभाग", None),
    ("SYN-CORP-28", "Maharashtra Fisheries Development Corporation Limited", "MFDC", "मत्स्यव्यवसाय विभाग", None),
]


def corp_directory():
    """MH07-like corporation directory with 28 entries."""
    return [{"corp_id": cid, "legal_name": name, "short": short, "holding": parent}
            for cid, name, short, _heading, parent in CORPORATIONS]


def corp_links(midc_second=False):
    """MH01 company links with the destination page's printed legal name and corporate ID."""
    rows = []
    for cid, name, short, heading, _parent in CORPORATIONS:
        rows.append({"heading": heading, "label": short, "url": "https://%s.invalid/" % short.lower().replace(" ", ""),
                     "destination": {"legal_name": name, "corp_id": cid}})
    # one link carries only the short name: no destination evidence, so it stays a search hint
    rows.append({"heading": "गृहनिर्माण विभाग", "label": "MSRDC", "url": "https://msrdc-news.invalid/",
                 "destination": None})
    if midc_second:
        rows.append({"heading": "नगर विकास विभाग", "label": "MIDC", "url": "https://midc.invalid/",
                     "destination": {"legal_name": CORPORATIONS[0][1], "corp_id": CORPORATIONS[0][0]}})
    return rows


MERGE_PROPOSALS = [{"keep": "SYN-CORP-07", "drop": "SYN-CORP-08", "basis": "short-name-prefix MSR", "evidence": None},
                   {"keep": "SYN-CORP-02", "drop": "SYN-CORP-03", "basis": "shared name stem", "evidence": None}]


def selector():
    """MH02-like resolutions selector: dated intervals; code 10 ends 23 June 2026 and splits into 52, 53 and 54."""
    rows = [{"code": c, "label": mr, "from": None, "to": None, "topics": [en.casefold()], "successor_of": None}
            for c, mr, en in DEPARTMENTS if c < 52]
    rows.append({"code": 10, "label": COMBINED[1], "from": None, "to": "2026-06-23",
                 "topics": ["energy", "industries", "labour"], "successor_of": None})
    for c, mr, en in DEPARTMENTS[-3:]:
        rows.append({"code": c, "label": mr, "from": "2026-06-24", "to": None, "topics": [en.casefold()],
                     "successor_of": 10})
    return rows


def resolution_notices(energy_day="2026-06-23"):
    """Dated GR notices with their archived department label exactly as printed."""
    return [
        {"id": "GR-SYN-ENERGY", "date": energy_day, "topic": "energy", "archived_label": COMBINED[1]},
        {"id": "GR-SYN-IND", "date": "2026-06-24", "topic": "industries", "archived_label": "उद्योग विभाग"},
        {"id": "GR-SYN-LAB", "date": "2026-06-25", "topic": "labour", "archived_label": "कामगार विभाग"},
        {"id": "GR-SYN-OLD", "date": "2025-03-01", "topic": "energy", "archived_label": COMBINED[1]},
        {"id": "GR-SYN-AMB", "date": "2026-06-26", "topic": None, "archived_label": COMBINED[1]},
        {"id": "GR-SYN-HOUSING", "date": "2026-06-23", "topic": "housing", "archived_label": "गृहनिर्माण विभाग"},
    ]


DISTRICTS = ["Ahilyanagar", "Akola", "Amravati", "Beed", "Bhandara", "Buldhana", "Chandrapur",
             "Chhatrapati Sambhajinagar", "Dharashiv", "Dhule", "Gadchiroli", "Gondia", "Hingoli", "Jalgaon", "Jalna",
             "Kolhapur", "Latur", "Mumbai City", "Mumbai Suburban", "Nagpur", "Nanded", "Nandurbar", "Nashik",
             "Palghar", "Parbhani", "Pune", "Raigad", "Ratnagiri", "Sangli", "Satara", "Sindhudurg", "Solapur", "Thane",
             "Wardha", "Washim", "Yavatmal"]
NO_ZP = ("Mumbai City", "Mumbai Suburban")
CORPORATION_NAMES = ["Brihanmumbai", "Thane", "Navi Mumbai", "Kalyan-Dombivli", "Ulhasnagar", "Bhiwandi-Nizampur",
                     "Mira-Bhayandar", "Vasai-Virar", "Panvel", "Pune", "Pimpri-Chinchwad", "Nashik", "Malegaon",
                     "Ahilyanagar", "Dhule", "Jalgaon", "Chhatrapati Sambhajinagar", "Nanded-Waghala", "Latur",
                     "Parbhani", "Nagpur", "Amravati", "Akola", "Chandrapur", "Kolhapur", "Sangli-Miraj-Kupwad",
                     "Solapur", "Ichalkaranji", "Jalna"]


def district_code(name):
    return "SYN-D-%02d" % (DISTRICTS.index(name) + 1)


def local_registers():
    """MH03 districts, MH04 Zilla Parishad links and MH05 municipal corporations, each with its own date."""
    return {
        "districts": {"as_of": "2026-06-24", "rows": [{"name": d, "code": district_code(d), "zp": d not in NO_ZP}
                                                      for d in DISTRICTS]},
        "rural": {"as_of": "2026-06-24", "rows": [{"name": d, "code": district_code(d)} for d in DISTRICTS
                                                  if d not in NO_ZP]},
        "corporations": {"as_of": "2026-06-24", "rows": [{"name": c} for c in CORPORATION_NAMES]},
    }


def overview(omit_palghar=False):
    """Overview text with stale stated totals (Devanagari digits) and its listed Zilla Parishad names."""
    names = [d for d in DISTRICTS if d not in NO_ZP and not (omit_palghar and d == "Palghar")]
    return {"text": "महाराष्ट्रात ३६ जिल्हे, ३३ जिल्हा परिषदा आणि २८ महानगरपालिका आहेत.", "rural_names": names}


# ---------------------------------------------------------------- group 2: MahaTenders (MH08, MH14)
ORG_HEADERS = ["S.No", "Organisation Name", "Tender Count"]
EXPIRY_TEXT = "Your session has expired. Please start again from the home page."
CAPTURED = "2026-12-14T10:00"


def portal_org_names():
    names = [en + " Department" for _c, _mr, en in DEPARTMENTS[:30]]
    return names + ["Maharashtra Housing and Area Development Authority", "Maharashtra Jeevan Pradhikaran",
                    "Maharashtra State Road Development Corporation", "Zilla Parishad Pune",
                    "Pune Municipal Corporation", "Maharashtra Industrial Development Corporation",
                    "Maharashtra Synthetic Board"]


def org_pages(expired_page=None, drop_capture=False, wrong_total=False):
    """Navigation (two pages: 25 + 12 rows) and one-page authorised export of a 37-organisation list."""
    names = portal_org_names()
    rows = [[str(i + 1), n, str((i * 7) % 23 + 1)] for i, n in enumerate(names)]

    def page(route, no, of, chunk):
        return {"route": route, "status": 200, "page": no, "of": of, "text": "", "headers": list(ORG_HEADERS),
                "rows": chunk, "stated_total": 36 if wrong_total else len(rows),
                "captured_at": None if drop_capture else CAPTURED}

    nav = [page("navigation", 1, 2, rows[:25]), page("navigation", 2, 2, rows[25:])]
    if expired_page:
        nav[expired_page - 1] = {"route": "navigation", "status": 200, "page": expired_page, "of": 2,
                                 "text": EXPIRY_TEXT, "headers": [], "rows": [], "stated_total": None,
                                 "captured_at": CAPTURED}
    return {"navigation": nav, "export": [page("authorised-export", 1, 1, rows)]}


def portal_orgs(extra_branch=False):
    """Portal organisation chains with portal IDs and the raw path exactly as shown."""
    rows = [
        {"org_id": "MT-ORG-016", "path": ["Housing Department", "Maharashtra Housing and Area Development Authority",
                                          "Mumbai Housing and Area Development Board"]},
        {"org_id": "MT-ORG-017", "path": ["Housing Department", "Maharashtra Housing and Area Development Authority",
                                          "Pune Housing and Area Development Board"]},
        {"org_id": "MT-ORG-018", "path": ["Water Supply and Sanitation Department", "Maharashtra Jeevan Pradhikaran"]},
        {"org_id": "MT-ORG-007", "path": ["Public Works Department", "PWD Pune Region"]},
        {"org_id": "MT-ORG-011", "path": ["Rural Development Department", "Zilla Parishad Pune"]},
        {"org_id": "MT-ORG-090", "path": ["Maharashtra Synthetic Board"]},
    ]
    if extra_branch:
        rows.append({"org_id": "MT-ORG-099", "path": ["Directorate of Synthetic Schemes", "Nashik Office"]})
    return rows


UNITS = [
    {"unit_id": "U-MHADA", "name": "Maharashtra Housing and Area Development Authority", "dept": 16, "parent": None},
    {"unit_id": "U-MHADB", "name": "Mumbai Housing and Area Development Board", "dept": 16, "parent": "U-MHADA"},
    {"unit_id": "U-PHADB", "name": "Pune Housing and Area Development Board", "dept": 16, "parent": "U-MHADA"},
    {"unit_id": "U-MJP", "name": "Maharashtra Jeevan Pradhikaran", "dept": 18, "parent": None},
    {"unit_id": "U-PWD-PUNE", "name": "PWD Pune Region", "dept": 7, "parent": None},
    {"unit_id": "U-ZP-PUNE", "name": "Zilla Parishad Pune", "dept": 11, "parent": None},
    {"unit_id": "U-NHADB", "name": "Nagpur Housing and Area Development Board", "dept": 16, "parent": "U-MHADA"},
]

ICT_REF = "ICT Cell/A/E-Tender/08/2026"
ICT_TENDER = "2026_MHADA_1234567_1"


def ict_route(drop_detail=False):
    """MahaTenders list, detail, files and corrigendum for the ICT reference, plus MHADA's own scan copy."""
    return {
        "list": [{"tender_id": ICT_TENDER, "reference": "ICT Cell / A / E-Tender / 08 / 2026",
                  "org": "Housing Department||Maharashtra Housing and Area Development Authority"},
                 {"tender_id": "2026_MHADA_1234570_1", "reference": "MB/EE/Q-12/2026",
                  "org": "Housing Department||Mumbai Housing and Area Development Board"}],
        "detail": {} if drop_detail else {ICT_TENDER: {"reference": ICT_REF,
                                                       "url": "https://mahatenders.invalid/detail/" + ICT_TENDER}},
        "files": {ICT_TENDER: [{"name": "tender_document.pdf", "sha": "1f" * 32}]},
        "corrigenda": {ICT_TENDER: [{"no": 1, "name": "corrigendum_1.pdf", "sha": "2e" * 32}]},
        "issuer_copy": {"reference": ICT_REF, "url": "https://mhada.invalid/tenders/ict-08-2026.pdf",
                        "sha": "3d" * 32},
    }


SAMPLE_AT = "2026-12-14T09:30"


def manual_sample():
    """Manual sample frozen per route and stage before the portal comparison."""
    return [
        {"route": "mahatenders/mhada", "stage": "active", "source_id": ICT_TENDER,
         "dates": {"published": "2026-11-20", "close": "2026-12-11T15:00"},
         "files": ["https://mahatenders.invalid/files/%s/tender_document.pdf" % ICT_TENDER]},
        {"route": "mahatenders/mhada", "stage": "amended", "source_id": "2026_MHADA_1234570_1",
         "dates": {"published": "2026-11-25", "close": "2026-12-12T15:00"},
         "files": ["https://mahatenders.invalid/files/2026_MHADA_1234570_1/corrigendum_1.pdf"]},
        {"route": "mahatenders/pwd", "stage": "closed", "source_id": "2026_PWD_1111111_1",
         "dates": {"published": "2026-10-01", "close": "2026-10-30T15:00"},
         "files": ["https://mahatenders.invalid/files/2026_PWD_1111111_1/nit.pdf"]},
        {"route": "mahatenders/zp-pune", "stage": "active", "source_id": None, "dates": {}, "files": [],
         "reachable": False},
    ]


def observed_sample(replaced_link=False):
    rows = [{k: deepcopy(v) for k, v in item.items() if k != "reachable"} for item in manual_sample()[:3]]
    if replaced_link:
        rows[1]["files"] = ["https://mahatenders.invalid/files/2026_MHADA_1234570_1/corrigendum_1_rev.pdf"]
    return {"captured_at": "2026-12-14T11:00", "items": rows}


def listing_page(no, ids, last=False):
    return {"status": 200, "page": no, "text": "", "rows": list(ids), "last": last}


def listing_ids(no):
    return ["2026_MH_%06d_1" % (500000 + (no - 1) * 10 + k) for k in range(1, 11)]


def full_listing(final_extra=False):
    pages = [listing_page(n, listing_ids(n), last=(n == 4)) for n in range(1, 5)]
    if final_extra:
        pages[3]["rows"].append("2026_MH_500041_1")
    return pages


def expired_listing_page(no):
    return {"status": 200, "page": no, "text": EXPIRY_TEXT, "rows": [], "last": False}


# ---------------------------------------------------------------- group 3: municipal and utility routes (MH09-MH13)
IVIEW_TEXT = "Portal Runtime Error: an exception occurred while processing a request for iView tenders.list"


def civic_offices():
    return [
        {"office": "MyBMC", "kind": "municipal", "url": "https://mybmc.invalid/tenders"},
        {"office": "PMC", "kind": "municipal", "url": "https://pmc.invalid/tenders"},
        {"office": "NMC", "kind": "municipal", "url": "https://nmc.invalid/tenders"},
        {"office": "BMC K/East ward", "kind": "ward", "url": "https://mybmc.invalid/wards/k-east"},
        {"office": "MMRDA", "kind": "regional-authority", "url": "https://mmrda.invalid/tenders"},
    ]


def civic_responses(iview=False):
    rows = {
        "MyBMC": [{"id": "BMC-SYN-2026-1101", "title": "Desilting of nullahs", "published": "2026-12-09"},
                  {"id": "BMC-SYN-2026-1088", "title": "Road resurfacing", "published": "2026-12-02"}],
        "PMC": [{"id": "PMC-SYN-2026-0451", "title": "Water meter supply", "published": "2026-12-10"}],
        "NMC": [{"id": "NMC-SYN-2026-0302", "title": "Street light repairs", "published": "2026-12-08"}],
        "BMC K/East ward": [],
        "MMRDA": [{"id": "MMRDA-SYN-2026-77", "title": "Metro depot cleaning", "published": "2026-12-11"}],
    }
    out = {name: {"status": 200, "text": "", "rows": deepcopy(r)} for name, r in rows.items()}
    if iview:
        out["MyBMC"]["text"] = IVIEW_TEXT  # the stale rows stay in the HTML beneath the error
    return out


def district_lists(sand=False):
    """Current and archive notice rows by district office, each row with its transaction terms text."""
    pune_archive = [
        {"id": "ZP-PUNE-2025-07-018", "date": "2025-07-14", "title": "स्टेशनरी साहित्य निविदा",
         "terms": "कार्यालयीन स्टेशनरी खरेदीसाठी पुरवठादारांकडून दरपत्रके मागविण्यात येत आहेत"},
        {"id": "ZP-PUNE-2025-06-011", "date": "2025-06-03", "title": "संगणक दुरुस्ती",
         "terms": "computer repair services purchase order to be issued to the lowest rate"},
    ]
    if sand:
        pune_archive.insert(1, {"id": "COLL-PUNE-2025-07-019", "date": "2025-07-14", "title": "वाळू निविदा सूचना",
                                "terms": "वाळू गटांचा जाहीर लिलाव; बोलीदार शासनास हातची किंमत भरतील"})
    return {
        "Pune": {"current": [{"id": "ZP-PUNE-2026-12-004", "date": "2026-12-05", "title": "औषध पुरवठा",
                              "terms": "औषधे पुरवठा करण्यासाठी निविदा"}], "archive": pune_archive},
        "Nashik": {"current": [], "archive": [{"id": "ZP-NASHIK-2025-09-002", "date": "2025-09-10",
                                               "title": "furniture", "terms": "purchase of office furniture"}]},
        "Wardha": {"current": [{"id": "ZP-WARDHA-2026-11-001", "date": "2026-11-21", "title": "school kits",
                                "terms": "supply of school kits"}], "archive": None},
    }


MHADA_MENU = [
    ("MHADA Authority", "Chief Officer, Maharashtra Housing and Area Development Authority"),
    ("Mumbai Board", "Executive Engineer, Mumbai Housing and Area Development Board"),
    ("Konkan Board", "Executive Engineer, Konkan Housing and Area Development Board"),
    ("Pune Board", "Executive Engineer, Pune Housing and Area Development Board"),
    ("Nashik Board", "Executive Engineer, Nashik Housing and Area Development Board"),
    ("Nagpur Board", "Executive Engineer, Nagpur Housing and Area Development Board"),
    ("Chhatrapati Sambhajinagar Board", "Executive Engineer, Chhatrapati Sambhajinagar Housing and Area Development Board"),
    ("Amravati Board", "Executive Engineer, Amravati Housing and Area Development Board"),
    ("Repairs Board", "Executive Engineer, Mumbai Building Repairs and Reconstruction Board"),
]
MHADA_ISSUERS = [
    {"issuer": "MHADA", "office": "Maharashtra Housing and Area Development Authority"},
    {"issuer": "MHADB", "office": "Mumbai Housing and Area Development Board"},
    {"issuer": "KHADB", "office": "Konkan Housing and Area Development Board"},
    {"issuer": "PHADB", "office": "Pune Housing and Area Development Board"},
    {"issuer": "NSHADB", "office": "Nashik Housing and Area Development Board"},
    {"issuer": "NHADB", "office": "Nagpur Housing and Area Development Board"},
    {"issuer": "CSHADB", "office": "Chhatrapati Sambhajinagar Housing and Area Development Board"},
    {"issuer": "AHADB", "office": "Amravati Housing and Area Development Board"},
    {"issuer": "MBRRB", "office": "Mumbai Building Repairs and Reconstruction Board"},
]


def mhada_menu():
    return [{"label": label, "documents": [{"signed_by": signer}]} for label, signer in MHADA_MENU]


def mhadb_quotations(same_titles=False):
    """Two unnumbered MHADB quotations of 8 December with different scope and file evidence."""
    rows = [
        {"issuer": "MHADB", "date": "2026-12-08", "number": None, "title": "Quotation for drainage line repairs",
         "scope": "repair of drainage line at a transit camp, 120 m", "file_sha": "a1" * 32},
        {"issuer": "MHADB", "date": "2026-12-08", "number": None, "title": "Quotation for supply of materials",
         "scope": "supply of cleaning materials for 6 months", "file_sha": "b2" * 32},
        {"issuer": "MHADB", "date": "2026-12-01", "number": "MB/EE/Q-12/2026", "title": "Quotation for painting",
         "scope": "painting of office", "file_sha": "c3" * 32},
    ]
    if same_titles:
        rows[1]["title"] = rows[0]["title"]
    return rows


TRANSCO_ROWS = [
    {"rfx": "7000042411", "call": 1, "zone": "Karad", "site": "mahatransco",
     "office": "Superintending Engineer, EHV Construction Circle, Karad", "title": "Supply of 33 kV cable",
     "end": "19.12.2026 15:00"},
    {"rfx": "7000042403", "call": 1, "zone": "Nagpur", "site": "mahatransco",
     "office": "Superintending Engineer, EHV Projects Circle, Nagpur", "title": "Supply of 220 kV isolators",
     "end": "22.12.2026 15:00"},
]


def msedcl_notice(destination="https://etender.msedcl.invalid/bids"):
    return {"notice": "MSEDCL-SYN-EXT-2026-27-01", "bidding_link": destination}


CHANNELS = {"msedcl-bidding": "etender.msedcl.invalid"}


def issuer_docs(drop_reply=False):
    rows = [
        {"doc": "DOC-QTN-01", "pages": ["कोटेशन मागविण्यात येत आहेत: office chairs",
                                        "Sealed quotations shall be submitted by hand at the inward section."]},
        {"doc": "DOC-EMP-02", "pages": ["Empanelment of structural consultants", "Eligibility criteria",
                                        "Applications shall be sent by email to the office mailbox."]},
        {"doc": "DOC-RATE-03", "pages": ["Rate enquiry for printing of forms",
                                         "Rates shall be submitted through the portal before the due date."]},
    ]
    if drop_reply:
        rows[2]["pages"][1] = "Specimen form attached."
    return rows


LOCAL_BODIES = [
    {"name": "Ashti", "district": "Wardha", "class": "Nagar Panchayat", "code": "SYN-LB-WDA-ASHTI"},
    {"name": "Ashti", "district": "Beed", "class": "Nagar Panchayat", "code": "SYN-LB-BED-ASHTI"},
    {"name": "Arvi", "district": "Wardha", "class": "Municipal Council", "code": "SYN-LB-WDA-ARVI"},
]


def ashti_notice(with_district=True):
    office = "नगर पंचायत आष्टी, जि. बीड" if with_district else "नगर पंचायत आष्टी"
    return {"id": "NP-ASHTI-SYN-2026-14", "local_name": "Ashti", "class": "Nagar Panchayat", "office": office,
            "title": "Solar street light supply", "terms": "supply of solar street lights, rates invited",
            "route": "civic-page", "portal_ref": None}


ASHTI_OFFICE = {"office": "Ashti Nagar Panchayat (Beed)", "kind": "municipal", "url": "https://np-ashti-beed.invalid/"}
ASHTI_RESPONSE = {"status": 200, "text": "", "rows": [{"id": "NP-ASHTI-SYN-2026-14", "title": "Solar street light supply",
                                                     "published": "2026-12-03"}]}
DISTRICT_MARATHI = {"बीड": "Beed", "वर्धा": "Wardha", "पुणे": "Pune"}

# ---------------------------------------------------------------- group 4: revisions and office IDs (MH10, MH11, MH14, MH15)


def ict_ocr(emd="₹98,176"):
    return [{"field": "emd", "text": emd, "page": 2}, {"field": "download_close", "text": "04/12/2026 15:00", "page": 1}]


ICT_REVIEW = [{"field": "emd", "value": "₹98,176", "page": 2, "reviewed_at": "2026-12-14"},
              {"field": "download_close", "value": "04/12/2026 15:00", "page": 1, "reviewed_at": "2026-12-14"}]

ICT_TENDER_FIELDS = {"reference": ICT_REF, "fields": {"download_close": "2026-12-04T15:00",
                                                      "submission_close": "2026-12-04T15:00",
                                                      "opening": "2026-12-07T15:00"}}


def corrigendum_1(opening="14/12/2026 15:00"):
    return {"reference": "ICT Cell / A / E-Tender / 08 / 2026", "no": 1, "dated": "2026-12-03",
            "sha": "4c" * 32, "rows": [{"field": "download_close", "new": "11/12/2026 15:00"},
                                       {"field": "submission_close", "new": "11/12/2026 15:00"},
                                       {"field": "opening", "new": opening}]}


MSEDCL_TENDERS = [
    {"office": "MSEDCL Corporate Office", "fy": "2026-27", "number": "T-26"},
    {"office": "MSEDCL Corporate Office", "fy": "2026-27", "number": "T-27"},
    {"office": "MSEDCL Corporate Office", "fy": "2025-26", "number": "T-27"},
    {"office": "MSEDCL Corporate Office", "fy": "2026-27", "number": "T-28"},
]


def msedcl_extension(numbers=("T-26",)):
    return {"doc_sha": "5b" * 32, "office": "MSEDCL Corporate Office", "fy": "2026-27", "cites": list(numbers),
            "title": "Extension of due date"}


def mh10_calls(mirror=False):
    rows = [
        {"site": "mahatransco", "rfx": "7000042399", "call": 8, "title": "Eighth call: supply of earthing material",
         "cites": None},
        {"site": "mahatransco", "rfx": "7000042399", "call": 7, "title": "Seventh call: supply of earthing material",
         "cites": None},
        {"site": "mahatransco", "rfx": "7000042400", "call": 1, "title": "Supply of insulators", "cites": None},
        {"site": "mahatransco", "rfx": "7000042400", "call": 2, "title": "Second call: supply of insulators",
         "cites": {"rfx": "7000042400", "call": 1}},
        {"site": "mahatransco", "rfx": "7000042411", "call": 1, "title": "Supply of 33 kV cable", "cites": None},
    ]
    if mirror:
        rows.append({"site": "state-mirror", "rfx": "7000042399", "call": 8,
                     "title": "Eighth call: supply of earthing material", "cites": None})
    return rows


UTILITY_OFFICES = [
    {"utility": "MAHATRANSCO", "site": "mahatransco", "zone": "Nagpur", "series": "70000"},
    {"utility": "MAHATRANSCO", "site": "mahatransco", "zone": "Karad", "series": "70000"},
]
ACRONYMS = {"BMC": "Brihanmumbai Municipal Corporation", "PMC": "Pune Municipal Corporation"}


def nagpur_notice(title="Supply of 220 kV isolators"):
    return {"rfx": "7000042403", "site": "mahatransco", "location": "Nagpur",
            "office": "Superintending Engineer, EHV Projects Circle, Nagpur", "title": title}


def karad_notice():
    return {"rfx": "7000042411", "site": "mahatransco", "location": "Karad",
            "office": "Superintending Engineer, EHV Construction Circle, Karad", "title": "Supply of 33 kV cable"}


# ---------------------------------------------------------------- group 5: omissions (MH04, MH06, MH08, MH09)
ROUTES = ("mahatenders", "department-site")
EVENTS = ("invitation", "corrigendum", "cancellation")


def coverage_checks(drop_dept=None):
    rows = []
    for _code, mr, en in DEPARTMENTS:
        if mr == drop_dept:
            continue
        rows.append({"heading": mr, "route": "mahatenders", "event": "invitation", "state": "observed"})
        rows.append({"heading": mr, "route": "mahatenders", "event": "corrigendum",
                     "state": "observed" if en in ("Housing", "Public Works", "Water Resources") else "none-seen"})
    rows += [{"heading": "नागरी हवाई वाहतूक विभाग", "route": "department-site", "event": "invitation",
              "state": "inaccessible"},
             {"heading": "मराठी भाषा विभाग", "route": "mahatenders", "event": "cancellation", "state": "inactive"},
             {"heading": "बंदरे विकास विभाग", "route": "department-site", "event": "invitation",
              "state": "unresolved"}]
    return rows


def municipal_rows():
    """395 synthetic council rows; Ashti (Wardha) is the only real-looking local name."""
    rows = []
    classes = ("A Class Council", "B Class Council", "C Class Council", "Nagar Panchayat")
    pool = [d for d in DISTRICTS if d not in NO_ZP]
    for n in range(394):
        district = pool[n % len(pool)]
        rows.append({"district": district, "name": "%s Synthetic Body %03d" % (district, n + 1),
                     "class": classes[n % 4]})
    rows.append({"district": "Wardha", "name": "Ashti", "class": "Nagar Panchayat"})
    rows.sort(key=lambda r: (r["district"], r["name"]))
    return rows


def municipal_pages(insert_beed_ashti=False, per_page=50):
    rows = municipal_rows()
    if insert_beed_ashti:
        at = next(i for i, r in enumerate(rows) if r["name"] == "Ashti") + 1
        rows.insert(at, {"district": "Beed", "name": "Ashti", "class": "Nagar Panchayat"})
    pages = [rows[i:i + per_page] for i in range(0, len(rows), per_page)]
    return [{"page": i + 1, "of": len(pages), "stated_total": len(rows), "rows": deepcopy(p)}
            for i, p in enumerate(pages)]


def rural_links(yavtmal=False):
    rows = []
    for d in DISTRICTS:
        if d in NO_ZP:
            continue
        label = "Yavtmal" if (yavtmal and d == "Yavatmal") else d
        rows.append({"label": "%s Zilla Parishad" % label, "url": "https://zp-%s.invalid/" % d.lower().replace(" ", "-"),
                     "destination": {"office": "Zilla Parishad, %s" % d, "district_code": district_code(d)}})
    return rows


LOWER_TIER = {"Pune": {"panchayat_samiti": True, "villages": True},
              "Wardha": {"panchayat_samiti": True, "villages": False},
              "Gadchiroli": {"panchayat_samiti": False, "villages": False}}


def notice_files(replaced=False):
    return [
        {"notice": "N-ICT-08", "url": "https://mahatenders.invalid/files/ict08/tender.pdf",
         "data": b"%PDF-1.4 synthetic ICT tender v1" + (b" replaced" if replaced else b"")},
        {"notice": "N-ICT-08", "url": "https://mahatenders.invalid/files/ict08/corrigendum_1.pdf",
         "data": b"%PDF-1.4 synthetic corrigendum 1"},
        {"notice": "N-KARAD", "url": "https://mahatransco.invalid/rfx/7000042411.pdf",
         "data": b"%PDF-1.4 synthetic Karad RFx"},
        {"notice": "N-MIRROR", "url": "https://unlicensed-mirror.invalid/copy.pdf", "data": b"%PDF-1.4 mirror"},
    ]


PERMITTED_HOSTS = ("mahatenders.invalid", "mahatransco.invalid", "mhada.invalid")
