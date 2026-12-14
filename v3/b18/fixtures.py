"""B18 synthetic fixtures modelled on the phase spec's examples; nothing here was observed on a real site."""
from copy import deepcopy

from v3.b18.common import SYNTHETIC  # noqa: F401  (every fixture in this module is synthetic)

KN = str.maketrans("0123456789", "೦೧೨೩೪೫೬೭೮೯")


def kn(n, width=0):
    return ("%0*d" % (width, n)).translate(KN)


# ---------------------------------------------------------------- group 1: bilingual department list
HEADINGS = [
    ("Agriculture", "ಕೃಷಿ ಇಲಾಖೆ"),
    ("Animal Husbandry and Fisheries", "ಪಶುಸಂಗೋಪನೆ ಮತ್ತು ಮೀನುಗಾರಿಕೆ ಇಲಾಖೆ"),
    ("Backward Classes Welfare", "ಹಿಂದುಳಿದ ವರ್ಗಗಳ ಕಲ್ಯಾಣ ಇಲಾಖೆ"),
    ("Commerce and Industries", "ವಾಣಿಜ್ಯ ಮತ್ತು ಕೈಗಾರಿಕೆ ಇಲಾಖೆ"),
    ("Co-operation", "ಸಹಕಾರ ಇಲಾಖೆ"),
    ("Personnel and Administrative Reforms", "ಸಿಬ್ಬಂದಿ ಮತ್ತು ಆಡಳಿತ ಸುಧಾರಣೆ ಇಲಾಖೆ"),
    ("e-Governance", "ಇ-ಆಡಳಿತ ಇಲಾಖೆ"),
    ("Energy", "ಇಂಧನ ಇಲಾಖೆ"),
    ("Finance", "ಆರ್ಥಿಕ ಇಲಾಖೆ"),
    ("Food, Civil Supplies and Consumer Affairs", "ಆಹಾರ, ನಾಗರಿಕ ಸರಬರಾಜು ಮತ್ತು ಗ್ರಾಹಕರ ವ್ಯವಹಾರಗಳ ಇಲಾಖೆ"),
    ("Forest, Ecology and Environment", "ಅರಣ್ಯ, ಜೀವಿಶಾಸ್ತ್ರ ಮತ್ತು ಪರಿಸರ ಇಲಾಖೆ"),
    ("Health and Family Welfare", "ಆರೋಗ್ಯ ಮತ್ತು ಕುಟುಂಬ ಕಲ್ಯಾಣ ಇಲಾಖೆ"),
    ("Higher Education", "ಉನ್ನತ ಶಿಕ್ಷಣ ಇಲಾಖೆ"),
    ("Home", "ಒಳಾಡಳಿತ ಇಲಾಖೆ"),
    ("Horticulture", "ತೋಟಗಾರಿಕೆ ಇಲಾಖೆ"),
    ("Housing", "ವಸತಿ ಇಲಾಖೆ"),
    ("Infrastructure Development", "ಮೂಲಸೌಕರ್ಯ ಅಭಿವೃದ್ಧಿ ಇಲಾಖೆ"),
    ("Kannada and Culture", "ಕನ್ನಡ ಮತ್ತು ಸಂಸ್ಕೃತಿ ಇಲಾಖೆ"),
    ("Labour", "ಕಾರ್ಮಿಕ ಇಲಾಖೆ"),
    ("Law", "ಕಾನೂನು ಇಲಾಖೆ"),
    ("Medical Education", "ವೈದ್ಯಕೀಯ ಶಿಕ್ಷಣ ಇಲಾಖೆ"),
    ("Minority Welfare", "ಅಲ್ಪಸಂಖ್ಯಾತರ ಕಲ್ಯಾಣ ಇಲಾಖೆ"),
    ("Planning, Programme Monitoring and Statistics", "ಯೋಜನೆ, ಕಾರ್ಯಕ್ರಮ ಸಂಯೋಜನೆ ಮತ್ತು ಸಾಂಖ್ಯಿಕ ಇಲಾಖೆ"),
    ("Primary and Secondary Education", "ಪ್ರಾಥಮಿಕ ಮತ್ತು ಪ್ರೌಢ ಶಿಕ್ಷಣ ಇಲಾಖೆ"),
    ("Public Works", "ಲೋಕೋಪಯೋಗಿ ಇಲಾಖೆ"),
    ("Revenue", "ಕಂದಾಯ ಇಲಾಖೆ"),
    ("Rural Development and Panchayat Raj", "ಗ್ರಾಮೀಣಾಭಿವೃದ್ಧಿ ಮತ್ತು ಪಂಚಾಯತ್ ರಾಜ್ ಇಲಾಖೆ"),
    ("Social Welfare", "ಸಮಾಜ ಕಲ್ಯಾಣ ಇಲಾಖೆ"),
    ("Sericulture", "ರೇಷ್ಮೆ ಇಲಾಖೆ"),
    ("Skill Development", "ಕೌಶಲ್ಯ ಅಭಿವೃದ್ಧಿ ಇಲಾಖೆ"),
    ("Tourism", "ಪ್ರವಾಸೋದ್ಯಮ ಇಲಾಖೆ"),
    ("Information and Public Relations", "ವಾರ್ತಾ ಮತ್ತು ಸಾರ್ವಜನಿಕ ಸಂಪರ್ಕ ಇಲಾಖೆ"),
    ("Transport", "ಸಾರಿಗೆ ಇಲಾಖೆ"),
    ("Urban Development", "ನಗರಾಭಿವೃದ್ಧಿ ಇಲಾಖೆ"),
    ("Water Resources", "ಜಲಸಂಪನ್ಮೂಲ ಇಲಾಖೆ"),
    ("Women and Child Development", "ಮಹಿಳಾ ಮತ್ತು ಮಕ್ಕಳ ಅಭಿವೃದ್ಧಿ ಇಲಾಖೆ"),
    ("Youth Empowerment and Sports", "ಯುವ ಸಬಲೀಕರಣ ಮತ್ತು ಕ್ರೀಡಾ ಇಲಾಖೆ"),
    ("Minor Irrigation", "ಸಣ್ಣ ನೀರಾವರಿ ಇಲಾಖೆ"),
    ("Parliamentary Affairs and Legislation", "ಸಂಸದೀಯ ವ್ಯವಹಾರಗಳು ಮತ್ತು ಶಾಸನ ರಚನೆ ಇಲಾಖೆ"),
    ("Muzrai", "ಮುಜರಾಯಿ ಇಲಾಖೆ"),
]
COMMERCE, DPAR, EGOV, ENERGY, FINANCE, HIGHER_ED, CULTURE, RDPR, IPR, UD, WATER, INFRA, EMPTY = (
    4, 6, 7, 8, 9, 13, 18, 27, 32, 34, 35, 17, 39)


def tab(pos):
    """Synthetic tab fragment for heading `pos`; item 32 targets dept341 as in the spec example."""
    return "dept%d" % (309 + pos)


KN_ORDER = list(range(1, 41))
KN_ORDER[4], KN_ORDER[5] = 6, 5          # the Kannada menu shows Co-operation and DPAR in the other order
KN_ORDER[19], KN_ORDER[20] = 21, 20      # and Law / Medical Education


def menu_html(lang, targets=None):
    """One language's department menu: numbered anchors pointing at shared tab fragments."""
    targets = targets or {}
    order = list(range(1, 41)) if lang == "en" else KN_ORDER
    items = []
    for shown, pos in enumerate(order, 1):
        label = HEADINGS[pos - 1][0 if lang == "en" else 1]
        number = str(shown) if lang == "en" else kn(shown)
        items.append('<li><a href="#%s">%s. %s</a></li>' % (targets.get(pos, tab(pos)), number, label))
    hidden = '<template><li><a href="#dept999">99. Template</a></li></template>'
    return '<nav><ul class="dept-menu">%s</ul>%s</nav>' % ("".join(items), hidden)


KINDS = [("Directorate", "ನಿರ್ದೇಶನಾಲಯ"), ("Board", "ಮಂಡಳಿ"), ("Society", "ಸೊಸೈಟಿ"), ("Institute", "ಸಂಸ್ಥೆ"),
         ("Corporation", "ನಿಗಮ")]
COUNTS = {COMMERCE: 33, EGOV: 19, EMPTY: 0, UD: 11}
PLACEHOLDER_TABS = [1, 2, 3, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 23, 24]
SERVICE_TABS = {12: "Hospital Online Services", 14: "Police Online Services", 19: "Labour Online Services",
                24: "Student Online Services", 26: "Revenue Online Records", 31: "Tourism Booking Services",
                33: "Transport Online Services"}
EGOV_SERVICES = ["Seva Sindhu Services Portal", "Sakala Service Guarantee", "Online Payment Gateway",
                 "Public Grievance Redressal", "Land Records Online", "Certificate Verification",
                 "Citizen Service Centres", "e-Office Login", "Mobile One Services", "Property Registration Services",
                 "Online Scholarship Services", "Employee Pay Slip Services", "Right to Information Online"]
EGOV_ISSUERS = ["Centre for e-Governance", "e-Governance Directorate", "State Data Centre",
                "State e-Governance Mission Team", "Karnataka Biometric Authority", "Geospatial Data Society"]
NAMED = {
    (COMMERCE, 1): ("Karnataka Industrial Areas Development Board", "ಕರ್ನಾಟಕ ಕೈಗಾರಿಕಾ ಪ್ರದೇಶಾಭಿವೃದ್ಧಿ ಮಂಡಳಿ", "kiadb"),
    (COMMERCE, 2): ("Directorate of Industries and Commerce", "ಕೈಗಾರಿಕೆ ಮತ್ತು ವಾಣಿಜ್ಯ ನಿರ್ದೇಶನಾಲಯ", "dic"),
    (ENERGY, 1): ("Karnataka Power Transmission Corporation Limited", "ಕರ್ನಾಟಕ ವಿದ್ಯುತ್ ಪ್ರಸರಣ ನಿಗಮ ನಿಯಮಿತ", "kptcl"),
    (ENERGY, 2): ("Bangalore Electricity Supply Company Limited", "ಬೆಂಗಳೂರು ವಿದ್ಯುತ್ ಸರಬರಾಜು ಕಂಪನಿ ನಿಯಮಿತ", "bescom"),
    (ENERGY, 3): ("Mangalore Electricity Supply Company Limited", "ಮಂಗಳೂರು ವಿದ್ಯುತ್ ಸರಬರಾಜು ಕಂಪನಿ ನಿಯಮಿತ", "mescom"),
    (ENERGY, 4): ("Hubli Electricity Supply Company Limited", "ಹುಬ್ಬಳ್ಳಿ ವಿದ್ಯುತ್ ಸರಬರಾಜು ಕಂಪನಿ ನಿಯಮಿತ", "hescom"),
    (ENERGY, 5): ("Gulbarga Electricity Supply Company Limited", "ಗುಲ್ಬರ್ಗಾ ವಿದ್ಯುತ್ ಸರಬರಾಜು ಕಂಪನಿ ನಿಯಮಿತ", "gescom"),
    (ENERGY, 6): ("Chamundeshwari Electricity Supply Corporation Limited", "ಚಾಮುಂಡೇಶ್ವರಿ ವಿದ್ಯುತ್ ಸರಬರಾಜು ನಿಗಮ ನಿಯಮಿತ",
                  "cesc"),
    (HIGHER_ED, 1): ("Visvesvaraya Technological University", "ವಿಶ್ವೇಶ್ವರಯ್ಯ ತಾಂತ್ರಿಕ ವಿಶ್ವವಿದ್ಯಾಲಯ", "vtu"),
    (RDPR, 12): ("Rural Drinking Water and Sanitation", "ಗ್ರಾಮೀಣ ಕುಡಿಯುವ ನೀರು ಮತ್ತು ನೈರ್ಮಲ್ಯ", "#"),
    (UD, 1): ("Directorate of Municipal Administration", "ಪೌರಾಡಳಿತ ನಿರ್ದೇಶನಾಲಯ", "dma"),
    (UD, 2): ("Bangalore Water Supply and Sewerage Board", "ಬೆಂಗಳೂರು ನೀರು ಸರಬರಾಜು ಮತ್ತು ಒಳಚರಂಡಿ ಮಂಡಳಿ", "bwssb"),
    (UD, 3): ("Bangalore Development Authority", "ಬೆಂಗಳೂರು ಅಭಿವೃದ್ಧಿ ಪ್ರಾಧಿಕಾರ", "bda"),
    (UD, 4): ("Bangalore Metro Rail Corporation Limited", "ಬೆಂಗಳೂರು ಮೆಟ್ರೋ ರೈಲು ನಿಗಮ ನಿಯಮಿತ", "bmrcl"),
    (UD, 5): ("Karnataka Urban Water Supply and Drainage Board", "ಕರ್ನಾಟಕ ನಗರ ನೀರು ಸರಬರಾಜು ಮತ್ತು ಒಳಚರಂಡಿ ಮಂಡಳಿ",
              "kuwsdb"),
    (UD, 6): ("Greater Bengaluru Authority", "ಗ್ರೇಟರ್ ಬೆಂಗಳೂರು ಪ್ರಾಧಿಕಾರ", "bbmp"),
    (UD, 7): ("Bengaluru Smart City Limited", "ಬೆಂಗಳೂರು ಸ್ಮಾರ್ಟ್ ಸಿಟಿ ನಿಯಮಿತ", "smartcity"),
    (UD, 8): ("Urban Local Bodies", "ನಗರ ಸ್ಥಳೀಯ ಸಂಸ್ಥೆಗಳು", "#"),
}
KN_ONLY_UNIT = {"tab_pos": CULTURE, "slot": 13, "label": "ಕನ್ನಡ ತಂತ್ರಾಂಶ ಘಟಕ",
                "url": "https://kn-unit.ka-synth.invalid/"}
SMART_CITY_URL = "https://smartcity.ka-synth.invalid/"
ULB_KEY, RURAL_WATER_KEY = ("en", tab(UD), 8), ("en", tab(RDPR), 12)


def _url(slug):
    return "#" if slug == "#" else "https://%s.ka-synth.invalid/" % slug


def _generic(pos, slot):
    kind_en, kind_kn = KINDS[(pos + slot) % 5]
    return ("%s %02d-%02d" % (kind_en, pos, slot), "%s %s-%s" % (kind_kn, kn(pos, 2), kn(slot, 2)),
            "d%02ds%02d" % (pos, slot))


def _entry(pos, slot):
    if pos == EGOV:
        if slot <= 13:
            return EGOV_SERVICES[slot - 1], "ಇ-ಸೇವೆ %s" % kn(slot), "egov-svc%02d" % slot
        return EGOV_ISSUERS[slot - 14], "ಇ-ಆಡಳಿತ ಘಟಕ %s" % kn(slot), "egov-unit%02d" % slot
    if (pos, slot) in NAMED:
        return NAMED[(pos, slot)]
    if pos in SERVICE_TABS and slot == 2:
        return SERVICE_TABS[pos], "ಆನ್‌ಲೈನ್ ಸೇವೆ %s" % kn(pos), "svc%02d" % pos
    if pos in PLACEHOLDER_TABS and slot == 12:
        en, kn_label, _ = _generic(pos, slot)
        return en, kn_label, "#"
    if pos == COMMERCE and slot == 32:
        return "KIADB", None, "kiadb"
    if pos == COMMERCE and slot == 33:
        return "Industries and Commerce Directorate (Head Office)", None, "dic"
    if pos == INFRA and slot == 12:
        return NAMED[(COMMERCE, 1)]
    if pos == WATER and slot == 12:
        return NAMED[(UD, 5)]
    if pos == RDPR and slot == 11:
        return _generic(HIGHER_ED, 2)
    return _generic(pos, slot)


def english_links():
    """495 English child links in display order under their parent tab (synthetic)."""
    out = []
    for pos in range(1, 41):
        for slot in range(1, COUNTS.get(pos, 12) + 1):
            en, _, slug = _entry(pos, slot)
            out.append({"lang": "en", "tab": tab(pos), "slot": slot, "label": en, "url": _url(slug)})
    return out


def kannada_links(drop=()):
    """Kannada child links: no repeated Commerce occurrences, no Smart City link, one Kannada-only unit."""
    out = []
    for pos in range(1, 41):
        for slot in range(1, COUNTS.get(pos, 12) + 1):
            if (pos == COMMERCE and slot > 31) or (pos, slot) == (UD, 7) or (pos, slot) in drop:
                continue
            _, kn_label, slug = _entry(pos, slot)
            url = _url(slug)
            if url != "#" and pos % 2 == 0:
                url += "?lang=kn"
            out.append({"lang": "kn", "tab": tab(pos), "slot": slot, "label": kn_label, "url": url})
        if pos == CULTURE:
            out.append({"lang": "kn", "tab": tab(pos), "slot": KN_ONLY_UNIT["slot"], "label": KN_ONLY_UNIT["label"],
                        "url": KN_ONLY_UNIT["url"]})
    return out


def glossary():
    """Reviewed English-to-Kannada label pairs for the matched destinations (synthetic)."""
    out = {}
    for pos in range(1, 41):
        for slot in range(1, COUNTS.get(pos, 12) + 1):
            en, kn_label, _ = _entry(pos, slot)
            if kn_label:
                out.setdefault(en, kn_label)
    return out


def expected_counts():
    return {tab(pos): COUNTS.get(pos, 12) for pos in range(1, 41)}


def move_egov_service(links, slot=3, to_pos=FINANCE):
    """Change for B18.02: move one e-Governance service link under another heading."""
    links = deepcopy(links)
    moved = next(l for l in links if l["tab"] == tab(EGOV) and l["slot"] == slot)
    links.remove(moved)
    moved = dict(moved, tab=tab(to_pos), slot=13)
    at = max(i for i, l in enumerate(links) if l["tab"] == tab(to_pos)) + 1
    links.insert(at, moved)
    return links


OFFICES = [
    {"id": "OFF-DPAR", "name": "Department of Personnel and Administrative Reforms",
     "contact": "Synthetic Secretariat Block A, Room 101"},
    {"id": "OFF-EGOV", "name": "e-Governance Department", "contact": "Synthetic Annex Block C, Floor 2"},
    {"id": "OFF-PRAJASEVA", "name": "Prajaseva", "contact": "Synthetic Service Centre, Floor 3"},
    {"id": "OFF-DI-OLD", "name": "Directorate of Industries (former)", "contact": "Synthetic Industry House, Wing 1"},
    {"id": "OFF-DIC", "name": "Directorate of Industries and Commerce", "contact": "Synthetic Industry House, Wing 2"},
]
ALIASES = [
    {"alias": "DPAR", "office": "OFF-DPAR", "order": "SYN-GO-DPAR-2019-11", "from": "2019-06-01", "to": None,
     "mandate": "short-name"},
    {"alias": "ಸಿಬ್ಬಂದಿ ಮತ್ತು ಆಡಳಿತ ಸುಧಾರಣೆ ಇಲಾಖೆ", "office": "OFF-DPAR", "order": "SYN-GO-DPAR-2019-11",
     "from": "2019-06-01", "to": None, "mandate": "kannada-name"},
    {"alias": "EDCS", "office": "OFF-EGOV", "order": "SYN-GO-EGOV-2021-04", "from": "2021-04-01", "to": None,
     "mandate": "short-name"},
]
ORDERS = [
    {"order": "SYN-GO-EGOV-2026-07", "kind": "transfer", "from_office": "OFF-EGOV", "to_office": "OFF-DPAR",
     "duties": [], "effective": None},
    {"order": "SYN-GO-CI-2024-03", "kind": "transfer", "from_office": "OFF-DI-OLD", "to_office": "OFF-DIC",
     "duties": ["industrial licensing", "district industries centres"], "effective": "2024-04-01"},
]


def offices(shared_contact=False):
    rows = deepcopy(OFFICES)
    if shared_contact:
        rows[2]["contact"] = rows[0]["contact"]
    return rows


ULB_PORTAL = "https://ulb-portal.ka-synth.invalid/"
UNRELATED = "https://tourism-promo.ka-synth.invalid/"
PLACEHOLDER_CANDIDATES = {"en:%s:%d" % ULB_KEY[1:]: ULB_PORTAL}
DESTINATION_ISSUERS = {
    ULB_PORTAL: "Urban Local Bodies Portal, Directorate of Municipal Administration",
    UNRELATED: "State Tourism Promotion Society",
}


def rural_water_to_unrelated(links):
    """Change for B18.05: the rural water placeholder now points at a working but unrelated site."""
    links = deepcopy(links)
    for l in links:
        if (l["lang"], l["tab"], l["slot"]) == RURAL_WATER_KEY:
            l["url"] = UNRELATED
    return links


# ---------------------------------------------------------------- group 2: KPPP and legacy
KPPP = "https://kppp.ka-synth.invalid"
KPPP_ROWS = [
    ("SYN-KPPP-2026-0101", "Resurfacing of ward roads", "Public Works", "10-12-2026 14:30"),
    ("SYN-KPPP-2026-0102", "Security services for hostels", "Social Welfare", "11-12-2026 17:00"),
    ("SYN-KPPP-2026-0103", "Supply of laboratory chemicals", "Medical Education", "12-12-2026 15:00"),
]
RESULT_HEADERS = ["Tender Number", "Title", "Department", "Bid Submission End Date"]


def kppp_page(rows=KPPP_ROWS, query_date="01-12-2026", empty_marker=False):
    head = "".join("<th>%s</th>" % h for h in RESULT_HEADERS)
    body = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in row) for row in rows)
    if empty_marker:
        body = '<tr><td colspan="4" class="empty-result">No records found</td></tr>'
    return ('<html><head><script src="/static/app.js"></script></head><body><div id="app-root">'
            '<p class="query-date">Search date: %s</p><table class="results"><tr>%s</tr>%s</table></div>'
            '</body></html>' % (query_date, head, body))


SHELL = ('<html><head><script src="/static/runtime.js"></script><script src="/static/app.js"></script></head>'
         '<body><div id="app-root"></div><noscript>Enable JavaScript</noscript></body></html>')


def kppp_response(shell=False, **kwargs):
    return {"url": KPPP + "/search?type=all", "status": 200, "html": SHELL if shell else kppp_page(**kwargs)}


EXPORT = {"file": "kppp-export-2026-12-01.csv", "dated": "2026-12-01", "grant": "SYN-GRANT-KPPP-EXPORT-01",
          "sha256": "0" * 64, "rows": 3}

PORTAL_ORGS = [
    {"path": ["Energy", "KPTCL", "Transmission Division East"], "code": "0007"},
    {"path": ["Energy", "KPTCL", "Transmission Division West"], "code": "0008"},
    {"path": ["Energy", "BESCOM", "O&M Division North"], "code": "0101"},
    {"path": ["Urban Development", "BWSSB", "Maintenance Division South"], "code": "0003"},
    {"path": ["Urban Development", "BWSSB", "Project Division II"], "code": "0004"},
    {"path": ["Urban Development", "BDA", "Engineering Division"], "code": "0012"},
    {"path": ["Higher Education", "VTU", "Regional Office Kalaburgi"], "code": "0021"},
    {"path": ["Urban Development", "BMRCL", "Phase III Packages"], "code": "0031"},
]
DIRECTORY_OFFICES = [
    {"department": "Energy", "agency": "KPTCL", "office": "Transmission Division East", "code": "0007"},
    {"department": "Energy", "agency": "KPTCL", "office": "Transmission Division West", "code": "0008"},
    {"department": "Energy", "agency": "BESCOM", "office": "O&M Division North", "code": "0101"},
    {"department": "Urban Development", "agency": "BWSSB", "office": "Maintenance Division South", "code": "0003"},
    {"department": "Urban Development", "agency": "BWSSB", "office": "Project Division II", "code": "0004"},
    {"department": "Urban Development", "agency": "BDA", "office": "Engineering Division", "code": "0012"},
    {"department": "Higher Education", "agency": "VTU", "office": "Regional Office Kalaburgi", "code": "0021"},
    {"department": "Energy", "agency": "MESCOM", "office": "Mangaluru Works Division", "code": None},
]


def reuse_code(rows, agency="BWSSB", office="Maintenance Division South", code="0007"):
    """Change for B18.07: one BWSSB sub-office publishes the same code as a KPTCL sub-office."""
    rows = deepcopy(rows)
    for r in rows:
        where = (r["path"][1], r["path"][2]) if "path" in r else (r["agency"], r["office"])
        if where == (agency, office):
            r["code"] = code
    return rows


def recorded_queries(scrap_under_supplies=False):
    auction = [{"id": "SYN-KPPP-A-01", "title": "E-auction of scrap transformers and conductors",
                "terms": "The highest bidder (H1) shall pay the bid amount before lifting the scrap."},
               {"id": "SYN-KPPP-A-02", "title": "Reverse auction for supply of cement",
                "terms": "Award to the lowest price (L1) after reverse auction."}]
    goods = [{"id": "SYN-KPPP-G-01", "title": "Supply of laboratory chemicals",
              "terms": "Lowest evaluated bidder (L1) will be awarded."}]
    if scrap_under_supplies:
        goods.append(auction.pop(0))
    return [
        {"category": "works", "query_at": "2026-12-01T10:00+05:30", "results": [
            {"id": "SYN-KPPP-W-01", "title": "Resurfacing of ward roads", "terms": "Award to L1 bidder."}]},
        {"category": "services", "query_at": "2026-12-01T10:05+05:30", "results": [
            {"id": "SYN-KPPP-S-01", "title": "Security services for hostels", "terms": "Lowest rate (L1) basis."}]},
        {"category": "supplies", "query_at": "2026-12-01T10:10+05:30", "results": goods},
        {"category": "auction", "query_at": "2026-12-01T10:15+05:30", "results": auction},
    ]


def _refs(a, b):
    return ["SYN-KPPP-2026-%04d" % n for n in range(a, b + 1)]


def windows(repeat_penultimate=False):
    """Two overlapping date windows plus an exact repeat of the second (synthetic references)."""
    w1_pages = [_refs(1, 10), _refs(11, 20), _refs(21, 23)]
    if repeat_penultimate:
        w1_pages[2] = list(w1_pages[1])
    w2_pages = [_refs(15, 24), _refs(25, 34), _refs(35, 35)]
    w1 = {"id": "W1", "from": "2026-12-01", "to": "2026-12-07", "displayed_total": 23, "page_size": 10,
          "pages": [{"index": i + 1, "refs": p} for i, p in enumerate(w1_pages)]}
    w2 = {"id": "W2", "from": "2026-12-05", "to": "2026-12-12", "displayed_total": 21, "page_size": 10,
          "pages": [{"index": i + 1, "refs": p} for i, p in enumerate(w2_pages)]}
    return [w1, w2, dict(deepcopy(w2), id="W2-repeat")]


LEGACY = "https://eproc-legacy.ka-synth.invalid"
UD_TENDER_LINKS = [
    {"id": "UD-L1", "url": LEGACY + "/tender/UDD-2024-044", "ref": "UDD/2024/44"},
    {"id": "UD-L2", "url": LEGACY + "/tender/UDD-2018-012", "ref": "UDD/2018/12"},
    {"id": "UD-L3", "url": LEGACY + "/tender/UDD-2017-003", "ref": "UDD/2017/3"},
    {"id": "UD-L4", "url": KPPP + "/detail/7790", "ref": "UDD/2026/09"},
]
CURRENT_ROWS = [{"detail": "7781", "ref": "UDD / 2024 / 44"}, {"detail": "7790", "ref": "UDD/2026/09"}]


def link_observations(same_landing=False):
    obs = {
        LEGACY + "/tender/UDD-2024-044": {"chain": [[301, KPPP + "/detail/7781"]], "status": 200,
                                          "page_type": "tender-detail", "refs": ["UDD/2024/44"]},
        LEGACY + "/tender/UDD-2018-012": {"chain": [], "status": 200, "page_type": "archive",
                                          "refs": ["UDD/2018/12"]},
        LEGACY + "/tender/UDD-2017-003": {"chain": [], "status": 404, "page_type": "error", "refs": []},
        KPPP + "/detail/7790": {"chain": [], "status": 200, "page_type": "tender-detail", "refs": ["UDD/2026/09"]},
    }
    if same_landing:
        for url in (LEGACY + "/tender/UDD-2024-044", KPPP + "/detail/7790"):
            obs[url] = {"chain": [[302, KPPP + "/home"]], "status": 200, "page_type": "landing", "refs": []}
    return obs


# ---------------------------------------------------------------- group 3: district and campus notices
DISTRICTS = ["Bagalkote", "Ballari", "Belagavi", "Bengaluru Rural", "Bengaluru Urban", "Bidar", "Chamarajanagar",
             "Chikkaballapur", "Chikkamagaluru", "Chitradurga", "Dakshina Kannada", "Davanagere", "Dharwad", "Gadag",
             "Hassan", "Haveri", "Kalaburagi", "Kodagu", "Kolar", "Koppal", "Mandya", "Mysuru", "Raichur",
             "Ramanagara", "Shivamogga", "Tumakuru", "Udupi", "Uttara Kannada", "Vijayanagara", "Vijayapura",
             "Yadgir"]
BRANCH_OFFICE = {"office": "Deputy Commissioner Office, %s", "panchayat": "Zilla Panchayat, %s",
                 "police": "Superintendent of Police, %s"}
BRANCH_HOST = {"office": "%s", "panchayat": "zp-%s", "police": "police-%s"}


def slug(name):
    return name.lower().replace(" ", "-")


def _route_url(district, branch):
    return "https://%s.ka-synth.invalid/notices" % (BRANCH_HOST[branch] % slug(district))


def district_routes(police_to_ballari=False):
    """93 directory routes; the directory sends Vijayanagara's office link to the Ballari host (synthetic)."""
    rows = []
    for d in DISTRICTS:
        for branch in ("office", "panchayat", "police"):
            url = _route_url(d, branch)
            if (d, branch) == ("Vijayanagara", "office"):
                url = _route_url("Ballari", "office")
            if police_to_ballari and (d, branch) == ("Vijayanagara", "police"):
                url = _route_url("Ballari", "police")
            rows.append({"district": d, "branch": branch, "url": url, "source": "district-directory"})
    rows.append({"district": "Vijayanagara", "branch": "office", "source": "own-board",
                 "url": "https://vijayanagara-board.ka-synth.invalid/notices"})
    return rows


def district_notices():
    obs = {}
    for d in DISTRICTS:
        for branch in ("office", "panchayat", "police"):
            obs[_route_url(d, branch)] = {"status": 200, "offices": [BRANCH_OFFICE[branch] % d],
                                          "notice": "SYN-%s-%s-01" % (slug(d).upper(), branch.upper())}
    obs["https://vijayanagara-board.ka-synth.invalid/notices"] = {
        "status": 200, "offices": ["Deputy Commissioner Office, Vijayanagara"], "notice": "SYN-VJN-HEALTH-EOI-07"}
    return obs


URBAN_MENU = [
    {"board": "DMA", "name": "Directorate of Municipal Administration", "url": "https://dma.ka-synth.invalid/tenders"},
    {"board": "BWSSB", "name": "Bangalore Water Supply and Sewerage Board",
     "url": "https://bwssb.ka-synth.invalid/tenders"},
    {"board": "BDA", "name": "Bangalore Development Authority", "url": "https://bda.ka-synth.invalid/tenders"},
    {"board": "BMRCL", "name": "Bangalore Metro Rail Corporation Limited",
     "url": "https://bmrcl.ka-synth.invalid/tenders"},
    {"board": "KUWSDB", "name": "Karnataka Urban Water Supply and Drainage Board",
     "url": "https://kuwsdb.ka-synth.invalid/tenders"},
    {"board": "GBA", "name": "Greater Bengaluru Authority", "url": "https://bbmp.ka-synth.invalid/tenders"},
    {"board": "MCC", "name": "Mysuru City Corporation", "url": "https://mysurucity.ka-synth.invalid/tenders"},
]


def urban_menu(bwssb_to_dma=False):
    rows = deepcopy(URBAN_MENU)
    if bwssb_to_dma:
        rows[1]["url"] = "https://dma.ka-synth.invalid/"
    return rows


URBAN_PAGES = {
    "https://dma.ka-synth.invalid/tenders": ("Directorate of Municipal Administration", "tender-list"),
    "https://dma.ka-synth.invalid/": ("Directorate of Municipal Administration", "homepage"),
    "https://bwssb.ka-synth.invalid/tenders": ("Bangalore Water Supply and Sewerage Board", "tender-list"),
    "https://bda.ka-synth.invalid/tenders": ("Bangalore Development Authority", "tender-list"),
    "https://bmrcl.ka-synth.invalid/tenders": ("Bangalore Metro Rail Corporation Limited", "tender-list"),
    "https://kuwsdb.ka-synth.invalid/tenders": ("Karnataka Urban Water Supply and Drainage Board", "tender-list"),
    "https://bbmp.ka-synth.invalid/tenders": ("Bruhat Bengaluru Mahanagara Palike", "tender-list"),
    "https://mysurucity.ka-synth.invalid/tenders": ("Mysuru City Corporation", "tender-list"),
}
RENAMES = [{"old": "Bruhat Bengaluru Mahanagara Palike", "new": "Greater Bengaluru Authority",
            "order": "SYN-UDD-RENAME-2025-01", "effective": "2025-05-15"}]

KPTCL_NOTICE = ("KPTCL procurement through GeM (synthetic replica). Bids listed: GEM/2024/B/4812345 for relay "
                "panels; GEM/2024/B/4812391 for 220 kV GIS bay modules; GEM/2024/B/4876012 for 110 kV GIS spares; "
                "GEM/2024/B/4901537 for control cables.")
ESCOM_NOTICES = {
    "KPTCL": [KPTCL_NOTICE],
    "BESCOM": ["BESCOM direct tender SYN-BESCOM-T-31 and GeM bid GEM/2024/B/4855550 for meters."],
    "MESCOM": ["MESCOM direct tender SYN-MESCOM-T-08 for line works."],
    "HESCOM": [], "GESCOM": [], "CESC": ["CESC direct tender SYN-CESC-T-02 for transformers."],
}
GEM_REGISTER = {
    "GEM/2024/B/4812345": {"buyer": "Karnataka Power Transmission Corporation Limited", "title": "Relay panels"},
    "GEM/2024/B/4812391": {"buyer": "Karnataka Power Transmission Corporation Limited",
                           "title": "220 kV GIS bay modules"},
    "GEM/2024/B/4876012": {"buyer": "Karnataka Power Transmission Corporation Limited", "title": "110 kV GIS spares"},
    "GEM/2024/B/4901537": {"buyer": "Karnataka Power Transmission Corporation Limited", "title": "Control cables"},
    "GEM/2024/B/4855550": {"buyer": "Bangalore Electricity Supply Company Limited", "title": "Meters"},
}
SUPPLIER_NAMES = {"KPTCL": "Karnataka Power Transmission Corporation Limited",
                  "BESCOM": "Bangalore Electricity Supply Company Limited",
                  "MESCOM": "Mangalore Electricity Supply Company Limited",
                  "HESCOM": "Hubli Electricity Supply Company Limited",
                  "GESCOM": "Gulbarga Electricity Supply Company Limited",
                  "CESC": "Chamundeshwari Electricity Supply Corporation Limited"}


def escom_notices(transpose=False):
    rows = deepcopy(ESCOM_NOTICES)
    if transpose:
        rows["KPTCL"] = [KPTCL_NOTICE.replace("GEM/2024/B/4901537", "GEM/2024/B/4901573")]
    return rows


VTU_LISTING = "https://vtu.ka-synth.invalid/tenders"


def vtu_pdf(campus="Kalaburgi"):
    """Synthetic replica of a VTU third-call notice PDF as page texts."""
    return [
        "VISVESVARAYA TECHNOLOGICAL UNIVERSITY\nJnana Sangama, Belagavi - 590018\n"
        "Ref. No. T-752 Date: 25-11-2026\nTENDER NOTIFICATION (THIRD CALL)\n"
        "In continuation of the second call notice Ref. No. T-698, sealed tenders are invited.",
        "Name of work: Construction of hostel block at the VTU Regional Centre campus, %s.\n"
        "Physical bid forms may be collected from the Registrar office." % campus,
    ]


MEDICAL_PDF = ["SYNTHETIC MEDICAL INSTITUTE\nFort Road, Bengaluru - 560002\nRef. No. T-19 Date: 20-11-2026\n"
               "TENDER NOTIFICATION (FIRST CALL)", "Supply of linen for the teaching hospital campus, Mandya."]
MEDICAL_LISTING = "https://med-institute.ka-synth.invalid/tenders"

VJN_CURRENT = [
    {"id": "VJN-HEALTH-EOI-2026-07", "title": "EOI for mobile health units (District Health Office)", "type": "EOI",
     "published": "20-11-2026", "deadline": "18-12-2026 17:00"},
    {"id": "VJN-ZP-T-2026-41", "title": "Repair of taluk office building", "type": "tender",
     "published": "25-11-2026", "deadline": "15-12-2026 15:00"},
]
VJN_ARCHIVE = [
    {"id": "VJN-NK-Q-2025-03", "title": "Quotation for Nirmithi Kendra materials", "type": "quotation",
     "published": "01-08-2025", "deadline": "14-08-2025 15:00", "archived": "01-09-2025"},
    {"id": "VJN-DC-T-2025-11", "title": "Hiring of vehicles for elections", "type": "tender",
     "published": "02-03-2025", "deadline": "20-03-2025 17:00", "archived": "10-04-2025"},
]


def vjn_lists(nirmithi_current=False):
    current, archive = deepcopy(VJN_CURRENT), deepcopy(VJN_ARCHIVE)
    if nirmithi_current:
        current.append(archive.pop(0))
    return current, archive
