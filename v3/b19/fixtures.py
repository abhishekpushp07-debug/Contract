"""B19 synthetic fixtures: every name, host, reference, date and count is a synthetic replica, never an observation."""
from html import escape

from v3.b19.common import sha

SYNTHETIC = True
OBSERVED_ON = "2026-12-01"
AT = "2026-12-01T10:00:00Z"
START, END = "2026-11-01T00:00:00Z", "2027-11-01T00:00:00Z"
REVIEWER = "role:wb-route-reviewer"  # a role placeholder, never a person
COVERAGE_OWNER = "role:wb-coverage-owner"

# ---------------------------------------------------------------- group 1: department keys
DEPARTMENT_LABELS = [
    "Agriculture", "Agricultural Marketing", "Animal Resources Development", "Backward Classes Welfare",
    "Consumer Affairs", "Co-operation", "Correctional Administration", "Disaster Management & Civil Defence",
    "Environment", "Finance", "Fire & Emergency Services", "Fisheries", "Food & Supplies",
    "Food Processing Industries & Horticulture", "Forest", "Health & Family Welfare", "Higher Education",
    "Home & Hill Affairs", "Housing", "Industry, Commerce & Enterprises", "Information & Cultural Affairs",
    "Information Technology & Electronics", "Irrigation & Waterways", "Judicial", "Labour",
    "Land & Land Reforms and Refugee Relief & Rehabilitation", "Law",
    "Mass Education Extension & Library Services", "Micro, Small & Medium Enterprises & Textiles",
    "Minority Affairs & Madrasah Education", "North Bengal Development", "Panchayats & Rural Development",
    "Parliamentary Affairs", "Paschimanchal Unnayan Affairs",
    "Personnel & Administrative Reforms and e-Governance", "Planning & Statistics", "Power",
    "Programme Monitoring", "Public Enterprises & Industrial Reconstruction", "Public Health Engineering",
    "Public Works", "School Education", "Science & Technology and Biotechnology",
    "Self Help Group & Self Employment", "Sports & Youth Services", "Sundarban Affairs",
    "Technical Education, Training & Skill Development", "Tourism", "Transport", "Tribal Development",
    "Urban Development & Municipal Affairs", "Water Resources Investigation & Development",
    "Women & Child Development and Social Welfare", "Non-Conventional & Renewable Energy Sources"]
DEPARTMENTS = {str(101 + i): label for i, label in enumerate(DEPARTMENT_LABELS)}  # synthetic native option values
ID = {label: did for did, label in DEPARTMENTS.items()}
AGRI, AGRI_MKT = ID["Agriculture"], ID["Agricultural Marketing"]
PLANNING, PROGRAMME = ID["Planning & Statistics"], ID["Programme Monitoring"]
HOME, POWER, TOURISM, TRANSPORT = ID["Home & Hill Affairs"], ID["Power"], ID["Tourism"], ID["Transport"]
IRRIGATION, HEALTH, UDMA, PANCHAYAT = (ID["Irrigation & Waterways"], ID["Health & Family Welfare"],
                                       ID["Urban Development & Municipal Affairs"], ID["Panchayats & Rural Development"])
DIRECTORY_URL = "https://wbfinance.invalid/departments"
FILTER_URL = "https://wbtenders.invalid/nicgep/app/advanced-search"


def directory_html(map_agri_marketing_to_agri=False):
    """B19.01 The department directory select; the change gives Agricultural Marketing the Agriculture value."""
    opts = ['<option value="">-- Select Department --</option>']
    for did, label in DEPARTMENTS.items():
        value = AGRI if (map_agri_marketing_to_agri and did == AGRI_MKT) else did
        opts.append('<option value="%s">%s</option>' % (value, escape(label)))
    return '<html><body><form><select name="department">%s</select></form></body></html>' % "".join(opts)


def filter_html(duplicate=None, rename=None, extra=None):
    """B19.02 The state tender filter, alphabetical; the change overwrites one option with a copy of another."""
    rows = sorted(DEPARTMENTS.items(), key=lambda kv: kv[1])
    out = []
    for did, label in rows:
        if duplicate and did == duplicate[0]:
            did, label = duplicate[1], DEPARTMENTS[duplicate[1]]
        if rename and did == rename[0]:
            label = rename[1]
        out.append('<option value="%s">%s</option>' % (did, escape(label)))
    if extra:
        out.append('<option value="%s">%s</option>' % extra)
    return '<select name="dept"><option value="0">All</option>%s</select>' % "".join(out)


PORTAL = "https://wbportal.invalid"
UNLISTED_ENTRY = "West Bengal State Election Commission"


def alternate_directory(shared_planning_link=False):
    """B19.03 Another government directory; the change gives both planning offices one link and page title."""
    entries = []
    for did, label in DEPARTMENTS.items():
        slug = "d" + did
        entries.append({"label": "Department of " + label.replace("&", "and"), "url": PORTAL + "/dept/" + slug,
                        "title": label + " Department"})
    if shared_planning_link:
        for e in entries:
            if e["label"] in ("Department of Planning and Statistics", "Department of Programme Monitoring"):
                e["url"] = PORTAL + "/dept/planning-statistics-programme-monitoring"
                e["title"] = "Planning, Statistics and Programme Monitoring Department"
    entries.append({"label": UNLISTED_ENTRY, "url": PORTAL + "/body/sec", "title": UNLISTED_ENTRY})
    return entries


NO_PUBLICATION = (ID["Judicial"], ID["Law"], ID["Parliamentary Affairs"])
NO_SUBMISSION = NO_PUBLICATION + (ID["Finance"], PLANNING, PROGRAMME)


def route_evidence(drop_notice_for=None):
    """B19.04 Publication and submission evidence per department; the change drops one department's only notice."""
    rows = []
    for did in DEPARTMENTS:
        if did not in NO_PUBLICATION and did != drop_notice_for:
            rows.append({"department": did, "role": "publication", "kind": "notice-link",
                         "url": "https://wbtenders.invalid/notice/%s-01" % did, "observed_on": OBSERVED_ON})
        if did not in NO_SUBMISSION:
            rows.append({"department": did, "role": "submission", "kind": "submission-page",
                         "url": "https://wbtenders.invalid/nicgep/app/bid/%s" % did, "observed_on": OBSERVED_ON})
    return rows


def authorities(utility_city_only=False):
    """B19.05 Additional authorities with dated affiliation documents; the change leaves a utility only its city."""
    def doc(ref, dated, kind="notification"):
        return {"kind": kind, "doc": ref, "dated": dated}
    nodes = [
        {"id": "AUTH-WBSEDCL", "label": "West Bengal State Electricity Distribution Company Limited",
         "type": "utility", "parent": POWER, "evidence": doc("SYN-PWR-NOTIF-01", "2007-04-01")},
        {"id": "AUTH-WBSETCL", "label": "West Bengal State Electricity Transmission Company Limited",
         "type": "utility", "parent": POWER, "evidence": doc("SYN-PWR-NOTIF-02", "2007-04-01")},
        {"id": "AUTH-SYN-PCB", "label": "State Pollution Control Board (synthetic)", "type": "board",
         "parent": ID["Environment"], "evidence": doc("SYN-ENV-ORDER-07", "2019-06-12", "office-order")},
        {"id": "AUTH-SYN-UNIV", "label": "State University (synthetic) North", "type": "university",
         "parent": ID["Higher Education"], "evidence": doc("SYN-HED-ACT-1985", "1985-02-01", "act")},
        {"id": "AUTH-SYN-DHS", "label": "Directorate of Health Services (synthetic)", "type": "directorate",
         "parent": HEALTH, "evidence": doc("SYN-HFW-AOB-2025", "2025-04-01", "allocation-of-business")},
        {"id": "AUTH-GORSHA-GP", "label": "Gorsha Gram Panchayat (synthetic replica)", "type": "local_body",
         "parent": PANCHAYAT, "evidence": doc("SYN-PRD-GP-LIST-2026", "2026-01-15")},
        {"id": "AUTH-SYN-DPL", "label": "Projects Utility (synthetic) East", "type": "utility",
         "parent": POWER, "evidence": {"kind": "website-footer", "value": "Power"}},
    ]
    if utility_city_only:
        nodes[1]["evidence"] = {"kind": "city", "value": "Kolkata"}
    return nodes


# ---------------------------------------------------------------- group 2: procurement instances
WBTENDERS = "https://wbtenders.invalid"
WBSDC = "https://wbsdc-eproc.invalid"
BULLETIN = "https://wbbulletin.invalid"
NSTIAM_ID, TRAINING_B_ID = "2026_WBSMB_1033580_1", "2026_WBSMB_1034792_1"
KAKDWIP_ID = "2026_WBSED_1029014_1"


def _listing(ids):
    rows = "".join("<tr><td>%d</td><td>Work %d</td><td>%s</td></tr>" % (i + 1, i + 1, t) for i, t in enumerate(ids))
    return "<table><tr><th>S.No</th><th>Title</th><th>Tender ID</th></tr>%s</table>" % rows


def responses(session_expired=False):
    """B19.06 Saved responses per probe; the change turns the active list into a 200 session-expired page."""
    listing = "<html><body><h2>Active Tenders</h2>%s</body></html>" % _listing([NSTIAM_ID, TRAINING_B_ID, KAKDWIP_ID])
    if session_expired:
        listing = ("<html><body><div class='alert'>Your session has expired. Please start again.</div>%s"
                   "</body></html>" % _listing([NSTIAM_ID, TRAINING_B_ID, KAKDWIP_ID]))
    return [
        {"probe": "wbtenders-active", "url": WBTENDERS + "/nicgep/app/active", "status": 200, "body": listing},
        {"probe": "wbtenders-closed-search", "url": WBTENDERS + "/nicgep/app/search", "status": 200,
         "body": "<html><body><table><tr><th>S.No</th><th>Tender ID</th></tr>"
                 "<tr><td colspan='2'>No Records Found</td></tr></table></body></html>"},
        {"probe": "wbsdc-active", "url": WBSDC + "/app/tenders", "status": 200,
         "body": "<html><body><div id='root'></div><noscript>Please enable JavaScript to view this page."
                 "</noscript><script src='/static/app.js'></script></body></html>"},
    ]


def _rule(rid, action, path, effect="allow", **limit):
    return dict({"id": rid, "action": action, "path": path, "owner": "WB-EPROC-SYN", "class": "notice",
                 "effect": effect, "start": START, "end": END}, **limit)


TERMS = {"snapshots": [{"id": "wbtenders-terms-2026-11", "origin": WBTENDERS, "url": WBTENDERS + "/terms",
                        "observed_at": "2026-11-02T09:00:00Z", "evidence": "synthetic portal terms page para 2",
                        "robots": {"url": WBTENDERS + "/robots.txt", "disallow": ["/nicgep/app/files/"]},
                        "rules": [_rule("r-list", "listing", "/nicgep/app/", min_minutes=60),
                                  _rule("r-detail", "detail", "/nicgep/app/"),
                                  _rule("r-files", "retrieve", "/nicgep/app/files/", effect="deny")]}]}
METHOD_RESOURCES = [{"id": "active-list", "url": WBTENDERS + "/nicgep/app/active", "owner": "WB-EPROC-SYN",
                     "class": "notice"},
                    {"id": "tender-detail", "url": WBTENDERS + "/nicgep/app/detail", "owner": "WB-EPROC-SYN",
                     "class": "notice"},
                    {"id": "tender-files", "url": WBTENDERS + "/nicgep/app/files/nit.pdf",
                     "owner": "WB-EPROC-SYN", "class": "notice"}]
METHOD_REQUESTS = [("listing", "active-list"), ("detail", "tender-detail"), ("retrieve", "tender-files")]


def _offices(prefix, n):
    return ["%s||Office %02d" % (prefix, i) for i in range(1, n + 1)]


WBSEDCL_OFFICES = _offices("WBSEDCL||Distribution", 27)
IRRIGATION_OFFICES = _offices("Irrigation & Waterways||Circles", 12)


def org_exports(omit_page=None):
    """B19.07 Dated organisation exports, ten rows per page; the change drops one WBSEDCL page."""
    def pages(org, rows):
        total, out = len(rows), []
        count = (total + 9) // 10
        for p in range(count):
            chunk = rows[p * 10:(p + 1) * 10]
            out.append({"page": p + 1, "control": "Page %d of %d" % (p + 1, count),
                        "range": "Showing %d to %d of %d entries" % (p * 10 + 1, p * 10 + len(chunk), total),
                        "rows": chunk})
        return out
    wbsedcl = [p for p in pages("WBSEDCL", WBSEDCL_OFFICES) if p["page"] != omit_page]
    return [{"org": "WBSEDCL", "dated": OBSERVED_ON, "view": "public-organisation-list", "pages": wbsedcl},
            {"org": "IRRIGATION", "dated": OBSERVED_ON, "view": "public-organisation-list",
             "pages": pages("IRRIGATION", IRRIGATION_OFFICES)}]


PRIOR_SNAPSHOTS = {"WBSEDCL": {"dated": "2026-11-01", "offices": WBSEDCL_OFFICES[:26]},
                   "IRRIGATION": {"dated": "2026-11-01", "offices": IRRIGATION_OFFICES}}

KAKDWIP_CHAIN = "West Bengal State Electricity Distribution Company Limited||Distribution||Kakdwip Division"
RAMPURHAT_CHAIN = "West Bengal State Electricity Distribution Company Limited||Distribution||Rampurhat Division"
NSTIAM_CHAIN = "WBSMB||NSTIAM"
TRAINING_B_CHAIN = "WBSMB||Training Institute (synthetic) B"


def buyer_chains():
    """B19.08 Portal buyer chains with their organisation short codes."""
    return [{"chain": KAKDWIP_CHAIN, "code": "WBSED"}, {"chain": RAMPURHAT_CHAIN, "code": "WBSED"},
            {"chain": NSTIAM_CHAIN, "code": "WBSMB"}, {"chain": TRAINING_B_CHAIN, "code": "WBSMB"},
            {"chain": "Irrigation & Waterways||Kangsabati Circle", "code": "WBIW"}]


def office_records(rampurhat_code_only=False):
    """B19.08 Cited office records; the change replaces Rampurhat's record with the short code WBSED alone."""
    cite = {"doc": "SYN-WBSEDCL-OFFICE-LIST-2026", "dated": "2026-10-01"}
    recs = {KAKDWIP_CHAIN: {"authority": "AUTH-WBSEDCL", "unit": "Kakdwip Division", "citation": cite},
            RAMPURHAT_CHAIN: {"authority": "AUTH-WBSEDCL", "unit": "Rampurhat Division", "citation": cite},
            "Irrigation & Waterways||Kangsabati Circle": {
                "authority": IRRIGATION, "unit": "Kangsabati Circle",
                "citation": {"doc": "SYN-IW-CIRCLES-2026", "dated": "2026-09-01"}}}
    if rampurhat_code_only:
        recs[RAMPURHAT_CHAIN] = {"authority": "AUTH-WBSEDCL", "unit": "Rampurhat Division", "citation": "WBSED"}
    return recs


KAKDWIP_PDF_URL = "https://wbsedcl.invalid/tenders/kakdwip/nit-14.pdf"
KAKDWIP_PDF = b"%PDF-1.7\n% synthetic replica of a division NIT for an offline test\n%%EOF\n"
KAKDWIP_MEMO, KAKDWIP_NIT = "WBSEDCL/KKD/DM/2026-27/1780", "WBSEDCL/KKD/NIT/2026-27/14"


def kakdwip_text(exchange=False):
    """B19.09 The Kakdwip NIT transcript; the change exchanges the memo and NIT values."""
    memo, nit = (KAKDWIP_NIT, KAKDWIP_MEMO) if exchange else (KAKDWIP_MEMO, KAKDWIP_NIT)
    return ("West Bengal State Electricity Distribution Company Limited\n"
            "Office of the Divisional Manager, Kakdwip Division (synthetic replica)\n"
            "Memo No.: %s Date: 02.12.2026\n"
            "NOTICE INVITING e-TENDER\n"
            "NIT No.: %s\n"
            "Bids are to be submitted online through the GePNIC system at wbtenders.invalid.\n" % (memo, nit))


DESTINATION = [{"tender_id": KAKDWIP_ID, "reference": KAKDWIP_NIT, "chain": KAKDWIP_CHAIN},
               {"tender_id": "2026_WBSED_1029015_1", "reference": "WBSEDCL/KKD/NIT/2026-27/15",
                "chain": KAKDWIP_CHAIN},
               {"tender_id": "2026_WBSED_1029020_1", "reference": "WBSEDCL/RPH/NIT/2026-27/9",
                "chain": RAMPURHAT_CHAIN}]
RAMPURHAT_TEXT = ("West Bengal State Electricity Distribution Company Limited\n"
                  "Office of the Divisional Manager, Rampurhat Division (synthetic replica)\n"
                  "Memo No.: WBSEDCL/RPH/DM/2026-27/402 Date: 03.12.2026\n"
                  "NIT No.: WBSEDCL/RPH/NIT/2026-27/9\n"
                  "Bids are to be submitted online through the GePNIC system at wbtenders.invalid.\n")
GEM_NO = "GEM/2026/B/7000001"  # synthetic GeM bid number


def channel_docs(gem_link_on_manual=False):
    """B19.10 Bid instructions, quotation pages and award documents; the change adds a GeM homepage link."""
    manual = ("<p>Sealed quotations are invited for supply of linen. Quotations shall be dropped in the tender box "
              "at the office of the Superintendent (synthetic hospital) on or before 09.12.2026.</p>")
    if gem_link_on_manual:
        manual += '<p>Useful links: <a href="https://gem.invalid/">Government e-Marketplace</a></p>'
    return {
        "AUTH-WBSEDCL": [
            {"id": "wbsedcl-nit", "kind": "bid-instructions",
             "html": "<p>Bids shall be submitted online through the GePNIC system at "
                     "<a href='https://wbtenders.invalid/nicgep/app'>wbtenders</a>.</p>"},
            {"id": "wbsedcl-gem-bid", "kind": "bid-instructions",
             "html": "<p>Bid Number: %s. Bids shall be submitted on GeM only.</p>" % GEM_NO},
            {"id": "wbsedcl-award", "kind": "award",
             "html": "<p>Contract awarded on GeM against bid %s; contract order SYN-CO-88.</p>" % GEM_NO}],
        "AUTH-SYN-HOSP": [{"id": "hospital-quotation", "kind": "quotation-page", "html": manual},
                          {"id": "hospital-site", "kind": "own-site",
                           "html": "<p>Tender notices are published and bids received on this website at "
                                   "<a href='https://hospital-syn.invalid/tenders'>tenders</a>.</p>"}],
        "AUTH-SYN-CPSU": [{"id": "cpsu-nit", "kind": "bid-instructions",
                           "html": "<p>Bids shall be submitted online through the Central Public Procurement "
                                   "Portal at <a href='https://eprocure.invalid/cppp'>CPPP</a>.</p>"}],
    }


MIGRATION_NOTICES = [{"id": "SYN-IT-TRANSITION-2026-03", "dated": "2026-11-15", "effective": "2026-12-01",
                      "authority": "AUTH-WBSEDCL", "from": "wbtenders.invalid", "to": "wbsdc-eproc.invalid"}]


def host_sightings(extra_mover=False):
    """B19-2 Where each buyer's notices were seen per host; a sighting alone is not a move."""
    rows = [{"authority": "AUTH-WBSEDCL", "host": "wbtenders.invalid", "last_seen": "2026-11-28"},
            {"authority": "AUTH-WBSEDCL", "host": "wbsdc-eproc.invalid", "first_seen": "2026-12-02"},
            {"authority": IRRIGATION, "host": "wbtenders.invalid", "last_seen": "2026-12-01"}]
    if extra_mover:
        rows.append({"authority": IRRIGATION, "host": "wbsdc-eproc.invalid", "first_seen": "2026-12-03"})
    return rows


# ---------------------------------------------------------------- group 3: bulletins and issuers
STALE_FOOTER = "Last updated on: 14/03/2019"
SVC_MEMO = "SVC/Q/2026/112"


def _bulletin_rows(n, start=1, page=1):
    rows = []
    for i in range(start, start + n):
        if page == 1 and i == 7:
            memo, dept, issued, receipt = SVC_MEMO, "Home & Hill Affairs", "30/11/2026", "04/12/2026"
        else:
            memo, dept = "SB/%d/2026/%03d" % (page, i), DEPARTMENT_LABELS[(i * 7) % 54]
            issued, receipt = "%02d/11/2026" % (i % 28 + 1), "%02d/12/2026" % (i % 28 + 1)
        rows.append('<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>'
                    '<td><a href="/files/p%d-%02d.pdf">View</a></td></tr>' % (i, memo, escape(dept), issued,
                                                                               receipt, page, i))
    return rows


def bulletin_pages(footer_below_row20=False):
    """B19.11 The paged state bulletin; the change moves the stale footer date directly below row 20."""
    head = ("<tr><th>Sl. No.</th><th>Memo No.</th><th>Department</th><th>Issue Date</th>"
            "<th>Last Date of Receipt</th><th>File</th></tr>")
    rows1 = _bulletin_rows(20)
    footer = '<div class="footer">%s</div>' % STALE_FOOTER
    if footer_below_row20:
        rows1.append('<tr><td colspan="6">%s</td></tr>' % STALE_FOOTER)
        footer = ""
    page1 = "<html><body><p>Page 1 of 2</p><table>%s%s</table>%s</body></html>" % (head, "".join(rows1), footer)
    page2 = ("<html><body><p>Page 2 of 2</p><table>%s%s</table><div class=\"footer\">%s</div></body></html>"
             % (head, "".join(_bulletin_rows(5, start=21, page=2)), STALE_FOOTER))
    return [{"page": 1, "url": BULLETIN + "/bulletin?page=1", "html": page1},
            {"page": 2, "url": BULLETIN + "/bulletin?page=2", "html": page2}]


def svc_quotation(receipt="04.12.2026"):
    """B19.12 A sealed quotation from the vigilance commission; the change prints the issue date as receipt."""
    return ("Government of West Bengal\n"
            "West Bengal State Vigilance Commission (synthetic replica)\n"
            "Memo No. %s Dated: 30.11.2026\n"
            "NOTICE INVITING SEALED QUOTATION\n"
            "Sealed quotations are invited for annual maintenance of office equipment.\n"
            "Quotations shall be addressed to: The Secretary, West Bengal State Vigilance Commission.\n"
            "Sealed quotations will be received up to %s till 15:00 hrs.\n" % (SVC_MEMO, receipt))


ISSUERS = {"ISS-SVC": {"label": "West Bengal State Vigilance Commission", "parent": HOME},
           "ISS-SYN-ARCHIVES": {"label": "State Archives Office (synthetic)", "parent": ID["Higher Education"]}}
OTHER_QUOTATION = ("Government of West Bengal\nState Archives Office (synthetic)\n"
                   "Memo No. SAO/Q/2026/31 Dated: 28.11.2026\nNOTICE INVITING SEALED QUOTATION\n"
                   "Quotations shall be addressed to: The Director, State Archives Office.\n"
                   "Sealed quotations will be received up to 06.12.2026 till 13:00 hrs.\n")
DISTRICTS = ["Alipurduar", "Bankura", "Birbhum", "Cooch Behar", "Dakshin Dinajpur", "Darjeeling", "Hooghly", "Howrah",
             "Jalpaiguri", "Jhargram", "Kalimpong", "Kolkata", "Malda", "Murshidabad", "Nadia", "North 24 Parganas",
             "Paschim Bardhaman", "Paschim Medinipur", "Purba Bardhaman", "Purba Medinipur", "Purulia",
             "South 24 Parganas", "Uttar Dinajpur"]
BENGALI = ("Birbhum", "Kolkata", "Nadia", "Purulia", "Hooghly")
NO_TENDER_ROUTE = ("Jhargram",)
SAME_AUTHORITY_REDIRECT = ("Kalimpong",)


def _slug(name):
    return name.lower().replace(" ", "")


def district_links(kolkata_to_municipal=False):
    """B19.13 Requested and final URLs with the destination page per district and language."""
    out = []
    for name in DISTRICTS:
        for lang in ("en", "bn") if name in BENGALI else ("en",):
            base = "https://%s.district.invalid/" % _slug(name)
            requested = base + ("bn/" if lang == "bn" else "")
            final, chain = requested, [requested]
            title = ("জেলা %s" if lang == "bn" else "District %s | Government of West Bengal") % name
            nav = ('<a href="/bn/tenders/">দরপত্র</a>' if lang == "bn" else '<a href="/tenders/">Tenders</a>')
            if name in NO_TENDER_ROUTE:
                nav = '<a href="/notices/">Notices</a>'
            if name in SAME_AUTHORITY_REDIRECT:
                final = "https://www.%s.district.invalid/" % _slug(name)
                chain = [requested, final]
            if kolkata_to_municipal and name == "Kolkata":
                final = "https://municipal-corp.invalid/" + ("bn/" if lang == "bn" else "")
                chain = [requested, final]
                title = "Kolkata Municipal Corporation"
                nav = '<a href="/services/">Citizen Services</a>'
            html = ("<html><head><title>%s</title></head><body><nav><a href='/'>Home</a>%s</nav></body></html>"
                    % (title, nav))
            out.append({"district": name, "lang": lang, "requested": requested, "final": final, "chain": chain,
                        "html": html})
    return out


def birbhum_archive(gorsha_same_subject=False):
    """B19.14 Birbhum archive rows; the change gives both Gorsha memos one subject and date."""
    second = ("Construction of drain at ward 5", "05/12/2026")
    if gorsha_same_subject:
        second = ("Construction of concrete road at ward 3", "02/12/2026")
    return [
        {"page": 1, "issuer": "Gorsha Gram Panchayat", "memo": "211/GGP/2026", "type": "NIT",
         "subject": "Construction of concrete road at ward 3", "date": "02/12/2026", "call": "1st Call"},
        {"page": 1, "issuer": "Gorsha Gram Panchayat", "memo": "214/GGP/2026", "type": "NIT",
         "subject": second[0], "date": second[1], "call": "1st Call"},
        {"page": 2, "issuer": "Rampurhat Health District", "memo": "RPHD/NIT/38/2026", "type": "NIT",
         "subject": "Supply of linen (third call)", "date": "12/11/2026", "call": "3rd Call"},
        {"page": 2, "issuer": "Rampurhat Health District", "memo": "RPHD/NIT/38/2026", "type": "NIT",
         "subject": "Supply of linen", "date": "01/12/2026", "call": "4th Call"},
        {"page": 3, "issuer": "Patharchapuri Gram Panchayat", "memo": "457/PDA", "type": "Quotation",
         "subject": "Tender for supply of tube well parts", "date": "03/12/2026", "call": ""},
    ]


UTILITY_URL = "https://wbsedcl.invalid/tenders/kakdwip/"
UTILITY_FILES = {
    UTILITY_URL + "nit-643.pdf": "Notice Inviting Tender NIT No. WBSEDCL/KKD/643 for repair of 11 kV lines.",
    UTILITY_URL + "ext-690.pdf": "Memo No. WBSEDCL/KKD/690. Extension of date: the last date of submission "
                                 "against NIT No. WBSEDCL/KKD/643 is extended to 17.12.2026.",
    UTILITY_URL + "can-705.pdf": "Memo No. WBSEDCL/KKD/705. NIT No. WBSEDCL/KKD/643 is hereby cancelled "
                                 "for administrative reasons.",
    UTILITY_URL + "nit-644.pdf": "Notice Inviting Tender NIT No. WBSEDCL/KKD/644 for supply of meters.",
    UTILITY_URL + "ext-691.pdf": "Memo No. WBSEDCL/KKD/691. Extension of date: the last date of submission "
                                 "against NIT No. WBSEDCL/KKD/644 is extended to 18.12.2026.",
    UTILITY_URL + "can-706.pdf": "Memo No. WBSEDCL/KKD/706. NIT No. WBSEDCL/KKD/644 is hereby cancelled "
                                 "for administrative reasons.",
}


def utility_html(cancel_644_in_documents_cell=False):
    """B19.15 The division tender table with nested anchors; the change moves the /644 cancellation into one cell."""
    head = ("<tr><th>Sl</th><th>NIT No.</th><th>Name of Work</th><th>Sale of Tender Paper (Manual)</th>"
            "<th>Download</th><th>Last Date of Submission</th><th>Date of Opening</th><th>Documents</th>"
            "<th>Remarks</th></tr>")

    def row(sl, nit, work, sale, dl, sub, opening, docs, remarks):
        a = "".join('<a href="%s">%s</a> ' % (href, text) for href, text in docs)
        r = "".join('<a href="%s">%s</a> ' % (href, text) for href, text in remarks)
        return ("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                "<td>%s</td></tr>" % (sl, nit, work, sale, dl, sub, opening, a, r))
    docs644 = [("nit-644.pdf", "NIT"), ("ext-691.pdf", "Corrigendum")]
    rem644 = [("can-706.pdf", "Notice")]
    if cancel_644_in_documents_cell:
        docs644, rem644 = docs644 + rem644, []
    rows = [row(1, "WBSEDCL/KKD/643", "Repair of 11 kV lines", "01.12.2026 to 08.12.2026",
                "01.12.2026 to 09.12.2026", "10.12.2026 14:00", "12.12.2026 11:00",
                [("nit-643.pdf", "NIT"), ("ext-690.pdf", "Corrigendum")], [("can-705.pdf", "Notice")]),
            row(2, "WBSEDCL/KKD/644", "Supply of meters", "02.12.2026 to 09.12.2026", "02.12.2026 to 10.12.2026",
                "11.12.2026 14:00", "13.12.2026 11:00", docs644, rem644)]
    return "<html><body><table>%s%s</table></body></html>" % (head, "".join(rows))


def district_archive_pages(drop_page=None):
    """B19-3 The Birbhum archive as three pages with visible page controls."""
    rows = birbhum_archive()
    pages = []
    for n in (1, 2, 3):
        if n != drop_page:
            pages.append({"page": n, "control": "Page %d of 3" % n, "rows": [r for r in rows if r["page"] == n]})
    return pages


# ---------------------------------------------------------------- group 4: event attribution
def training_nit(tender_id=NSTIAM_ID, office="NSTIAM (synthetic replica office)", nit="NSTIAM/TRG/2026/07"):
    """B19.16 A signed training NIT with its own issue date, deadline and technical opening."""
    return ("%s\nNIT No. %s Dated: 21.07.2026\nTender ID: %s\n"
            "Last date and time of online bid submission: 13.08.2026 at 18:00 hrs\n"
            "Technical bid opening: 16.08.2026 at 11:00 hrs\nSigned/- Head of Office (synthetic)\n"
            % (office, nit, tender_id))


def bulletin_listing(tender_id=NSTIAM_ID, posted="24.07.2026 10:15"):
    """B19.16 The bulletin row that listed the NIT; the change moves its posting into August."""
    return {"tender_id": tender_id, "posted": posted, "url": BULLETIN + "/bulletin?page=1#" + tender_id}


TRAINING_B_NIT = training_nit(TRAINING_B_ID, "Training Institute (synthetic) B", "TIB/TRG/2026/03")


def corrigendum(tender_id=NSTIAM_ID, opening_row_first=False, with_id=True):
    """B19.17 Date corrigendum with an annexure; the change puts the opening row above the closing row."""
    closing = "<tr><td>Bid submission closing date</td><td>13.08.2026 18:00</td><td>31.08.2026 18:00</td></tr>"
    opening = "<tr><td>Technical bid opening date</td><td>16.08.2026 11:00</td><td>02.09.2026 12:00</td></tr>"
    rows = opening + closing if opening_row_first else closing + opening
    target = ("to Tender ID %s" % tender_id) if with_id else "to the training tender"
    return ("<p>Corrigendum No. 1 dated 10.08.2026 %s. Description: Training of officers (synthetic).</p>"
            "<table><tr><th>Milestone</th><th>Existing</th><th>Revised</th></tr>%s</table>" % (target, rows))


KAKDWIP_DATES = {"tender_id": KAKDWIP_ID, "submission": "2026-12-16T14:00", "technical_opening": "2026-12-18T11:00"}


def kakdwip_corrigendum():
    """B19-exit A dated change to the Kakdwip tender, attached by its full ID."""
    return ("<p>Corrigendum No. 1 dated 09.12.2026 to Tender ID %s (synthetic replica).</p>"
            "<table><tr><th>Milestone</th><th>Existing</th><th>Revised</th></tr>"
            "<tr><td>Bid submission closing date</td><td>16.12.2026 14:00</td><td>23.12.2026 14:00</td></tr>"
            "<tr><td>Technical bid opening date</td><td>18.12.2026 11:00</td><td>26.12.2026 11:00</td></tr>"
            "</table>" % KAKDWIP_ID)


def utility_events(reverse_cancellations=False):
    """B19.19 Listing order of the WBSEDCL files; the change reverses the /705 and /706 files."""
    order = ["nit-643.pdf", "nit-644.pdf", "ext-690.pdf", "ext-691.pdf", "can-705.pdf", "can-706.pdf"]
    if reverse_cancellations:
        order[4], order[5] = order[5], order[4]
    return [{"url": UTILITY_URL + name, "text": UTILITY_FILES[UTILITY_URL + name]} for name in order]


UTILITY_TENDERS = [
    {"tender_id": "2026_WBSED_1029643_1", "buyer": "AUTH-WBSEDCL", "reference": "WBSEDCL/KKD/643"},
    {"tender_id": "2026_WBSED_1029644_1", "buyer": "AUTH-WBSEDCL", "reference": "WBSEDCL/KKD/644"},
    {"tender_id": "2026_WBHFW_1031138_1", "buyer": "ISS-RPHD", "reference": "RPHD/NIT/38/2026"},
    {"tender_id": "2026_WBHFW_1032238_1", "buyer": "ISS-RPHD", "reference": "RPHD/NIT/38/2026"},
]


def publications(truncate_repeat=False):
    """B19.20 Copies of notices across publications; the change truncates one repeated reference."""
    second = "644" if truncate_repeat else "WBSEDCL/KKD/644"
    return [
        {"pub": "UTIL-644", "buyer": "AUTH-WBSEDCL", "reference": "WBSEDCL/KKD/644", "url": UTILITY_URL + "nit-644.pdf"},
        {"pub": "BULL-644", "buyer": "AUTH-WBSEDCL", "reference": second, "url": BULLETIN + "/bulletin?page=1#644"},
        {"pub": "PORTAL-644", "buyer": "AUTH-WBSEDCL", "reference": "2026_WBSED_1029644_1",
         "url": WBTENDERS + "/nicgep/app/detail/1029644"},
        {"pub": "UTIL-643", "buyer": "AUTH-WBSEDCL", "reference": "WBSEDCL/KKD/643", "url": UTILITY_URL + "nit-643.pdf"},
        {"pub": "DIST-RPHD-38", "buyer": "ISS-RPHD", "reference": "RPHD/NIT/38/2026",
         "url": "https://birbhum.district.invalid/tenders/rphd-38"},
    ]


# ---------------------------------------------------------------- group 5: omissions
BUYERS_PER_DEPARTMENT = {IRRIGATION: 3, POWER: 2, HEALTH: 2}
NO_BUYER = NO_PUBLICATION
FAILED_CHECK = (UDMA,)


def portal_buyers():
    out = []
    for did in DEPARTMENTS:
        if did in NO_BUYER:
            continue
        for n in range(BUYERS_PER_DEPARTMENT.get(did, 1)):
            out.append({"buyer": "PB-%s-%d" % (did, n + 1), "department": did})
    return out


def route_checks(drop_department=None):
    """B19.21 One route check per tested department; the change removes the sole check of a three-buyer department."""
    out = []
    for did in DEPARTMENTS:
        if did in NO_BUYER or did == drop_department:
            continue
        out.append({"check": "CHK-%s" % did, "department": did, "route": "RT-%s" % did,
                    "result": "failed" if did in FAILED_CHECK else "verified", "dated": OBSERVED_ON})
    return out


def district_link_rows():
    return [{"district": d, "url": "https://%s.district.invalid/" % _slug(d)} for d in DISTRICTS]


PDF_OK = b"%PDF-1.7\n% synthetic attachment\n%%EOF\n"
HTML_ERROR = b"<html><body><h1>500 Internal Server Error</h1></body></html>"


def capture(html_as_pdf=False, repeat_page=False):
    """B19.22 One collected run: pages with row and footer dates, and attachments; the change serves HTML as .pdf."""
    p1 = {"page": 1, "row_dates": ["2026-11-30", "2026-12-01"], "footer": "2019-03-14",
          "rows": ["SB/1/2026/001", "SB/1/2026/002"]}
    p2 = {"page": 2, "row_dates": ["2026-11-28"], "footer": "2019-03-14", "rows": ["SB/2/2026/021"]}
    if repeat_page:
        p2 = dict(p1, page=2)
    return {"run": "RUN-2026-12-01", "pages": [p1, p2],
            "attachments": [{"name": "p1-01.pdf", "body": PDF_OK},
                            {"name": "p1-02.pdf", "body": HTML_ERROR if html_as_pdf else PDF_OK}]}


HISTORY = [{"notice": "SB/1/2026/001", "first_seen": "2026-11-30"},
           {"notice": "SB/0/2026/990", "first_seen": "2026-11-10"}]

SAMPLE = {"state": [["SB/1/2026/001", "v1"], ["SB/1/2026/007", "v1"], ["SB/2/2026/021", "v1"]],
          "utility": [["WBSEDCL/KKD/643", "v1"], ["WBSEDCL/KKD/644", "v1"], ["WBSEDCL/KKD/644", "v2"]],
          "district": [["211/GGP/2026", "v1"], ["214/GGP/2026", "v1"], ["457/PDA", "v1"]]}


def collected(duplicate_utility_amendment=False):
    """B19.23 Our collected records; the change copies the /644 amendment under a second publication URL."""
    rows = [{"type": "state", "source_id": "SB/1/2026/001", "version": "v1", "url": BULLETIN + "/n/001"},
            {"type": "state", "source_id": "SB/1/2026/007", "version": "v1", "url": BULLETIN + "/n/007"},
            {"type": "state", "source_id": "SB/2/2026/021", "version": "v1", "url": BULLETIN + "/n/021"},
            {"type": "utility", "source_id": "WBSEDCL/KKD/643", "version": "v1", "url": UTILITY_URL + "nit-643.pdf"},
            {"type": "utility", "source_id": "WBSEDCL/KKD/644", "version": "v1", "url": UTILITY_URL + "nit-644.pdf"},
            {"type": "utility", "source_id": "WBSEDCL/KKD/644", "version": "v2", "url": UTILITY_URL + "ext-691.pdf"},
            {"type": "district", "source_id": "211/GGP/2026", "version": "v1",
             "url": "https://birbhum.district.invalid/a/211"},
            {"type": "district", "source_id": "457/PDA", "version": "v1",
             "url": "https://birbhum.district.invalid/a/457"}]
    if duplicate_utility_amendment:
        rows.append({"type": "utility", "source_id": "WBSEDCL/KKD/644", "version": "v2",
                     "url": BULLETIN + "/n/kkd-644-corrigendum"})
    return rows


UDMA_AUTHORITY = {"id": "AUTH-UDMA", "department": UDMA, "labels": [
    {"label": "Urban Development Department (synthetic former name)", "to": "2018-06-30"},
    {"label": "Urban Development & Municipal Affairs Department", "from": "2018-07-01"}]}
OFFICES = [UDMA_AUTHORITY,
           {"id": "AUTH-TOURISM", "department": TOURISM, "labels": [{"label": "Tourism Department", "from": "2000-01-01"}]},
           {"id": "AUTH-TRANSPORT", "department": TRANSPORT,
            "labels": [{"label": "Transport Department", "from": "2000-01-01"}]}]


def office_links(second_udma_link=False):
    """B19.24 Links to offices; Tourism and Transport share one domain; the change adds an old-name UD link."""
    links = [{"url": "https://udma.invalid/", "label": "Urban Development & Municipal Affairs Department"},
             {"url": PORTAL + "/dept/tourism", "label": "Tourism Department"},
             {"url": PORTAL + "/dept/transport", "label": "Transport Department"}]
    if second_udma_link:
        links.append({"url": "https://udma.invalid/index.php", "label": "Urban Development Department (synthetic former name)"})
    return links


EXCEPTION_ROUTES = [
    {"route": "RT-WBSEDCL-FILES", "scope": "WBSEDCL division NIT and corrigendum files", "operation": "file",
     "owner": COVERAGE_OWNER, "opened": "2026-12-01"},
    {"route": "RT-BIRBHUM-ARCHIVE", "scope": "Birbhum archive pages 2-3", "operation": "archive-page",
     "owner": COVERAGE_OWNER, "opened": "2026-12-02"}]


def attempts(homepage_instead_of_file=False):
    """B19.25 Dated attempts per route and operation; the change swaps the blocked file check for a homepage success."""
    rows = [{"route": "RT-WBSEDCL-FILES", "operation": "file", "at": "2026-11-20", "ok": True},
            {"route": "RT-WBSEDCL-FILES", "operation": "file", "at": "2026-12-01", "ok": False, "error": "HTTP 403"},
            {"route": "RT-WBSEDCL-FILES", "operation": "file", "at": "2026-12-08", "ok": False, "error": "HTTP 403"},
            {"route": "RT-BIRBHUM-ARCHIVE", "operation": "archive-page", "at": "2026-11-25", "ok": True},
            {"route": "RT-BIRBHUM-ARCHIVE", "operation": "archive-page", "at": "2026-12-02", "ok": False,
             "error": "timeout"},
            {"route": "RT-BIRBHUM-ARCHIVE", "operation": "archive-page", "at": "2026-12-09", "ok": True}]
    if homepage_instead_of_file:
        rows[2] = {"route": "RT-WBSEDCL-FILES", "operation": "homepage", "at": "2026-12-08", "ok": True}
    return rows


def pdf_sha():
    return sha(KAKDWIP_PDF)
