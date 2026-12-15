"""B05 synthetic fixtures modelled on the phase examples; every host is a reserved .invalid name.

Reference formats quoted in the spec (for example 65/EE/SJHD/2026-27) appear only as labelled synthetic
replicas; nothing here was observed on a real portal.
"""
from copy import deepcopy

SYNTHETIC = True

CPPP_HOST = "eprocure.cppp.invalid"
CPPP = "https://" + CPPP_HOST
EPUB = "https://epublish.cppp.invalid"
GEM_HOST = "gem.market.invalid"
CPWD = "https://etender.cpwd.invalid"
PLATFORMS = {CPPP_HOST: "CPPP", GEM_HOST: "GeM", "epublish.cppp.invalid": "CPPP-ePublishing"}


# ---------------------------------------------------------------- group 1: central directory
def directories(portal_on=()):
    """B05.01 Two dated synthetic directory editions; `portal_on` adds the shared CPPP link to those edition-A entries."""
    a = {"id": "SYN-DIR-A", "edition": "2026-10-01", "entries": [
        {"entry": 1, "name": "Ministry of Housing and Urban Affairs", "ministry_id": "MIN-HUA",
         "links": ["https://mohua.gov.invalid/"]},
        {"entry": 2, "name": "Ministry of Road Transport and Highways", "ministry_id": "MIN-RTH",
         "links": ["https://morth.gov.invalid/"]},
        {"entry": 3, "name": "Ministry of Railways", "ministry_id": "MIN-RLY", "links": ["https://rail.gov.invalid/"]},
        {"entry": 4, "name": "Ministry of Education", "ministry_id": "MIN-EDU", "links": ["https://edu.gov.invalid/"]},
        {"entry": 5, "name": "Ministry of Health and Family Welfare", "ministry_id": "MIN-HFW",
         "links": ["https://health.gov.invalid/", "https://" + GEM_HOST + "/buyers/hfw"]},
        {"entry": 6, "name": "Central Public Procurement Portal", "links": [CPPP + "/"]}]}
    b = {"id": "SYN-DIR-B", "edition": "2026-11-01", "entries": [
        {"entry": 1, "name": "M/o Housing & Urban Affairs", "ministry_id": "MIN-HUA",
         "links": ["https://mohua.gov.invalid/tenders"]},
        {"entry": 2, "name": "Housing and Urban Affairs tenders", "links": ["https://mohua.gov.invalid/tenders/archive"]},
        {"entry": 3, "name": "Department of Sports", "links": ["https://sports.gov.invalid/"]}]}
    for number in portal_on:
        a["entries"][number - 1]["links"].append(CPPP + "/")
    return [a, b]


def annex():
    """B05.02 Synthetic attached-office annex for MIN-HUA; every parent link carries the annex citation."""
    cite = "synthetic MIN-HUA attached-office annex, edition 2026-10-01, p.4"
    offices = [("OFF-CPWD", "Central Public Works Department", "MIN-HUA", "attached", "https://cpwd.gov.invalid/tenders"),
               ("OFF-CPWD-NR", "CPWD Northern Region", "OFF-CPWD", "subordinate", "https://cpwd.gov.invalid/nr"),
               ("OFF-CPWD-SR", "CPWD Southern Region", "OFF-CPWD", "subordinate", "https://cpwd.gov.invalid/sr"),
               ("OFF-DOE", "Directorate of Estates", "MIN-HUA", "attached", None)]
    return {"ministry": "MIN-HUA", "offices": [
        {"office_id": o, "name": n, "parent": p, "kind": k, "board": b, "parent_citation": cite}
        for o, n, p, k, b in offices]}


def search_filter(drop=()):
    """B05.02 The ministry's portal organisation filter; `drop` removes names from the filter only."""
    names = ["Central Public Works Department", "CPWD Northern Region", "CPWD  Southern Region",
             "Directorate of Estates", "Land & Development Office"]
    return [n for n in names if " ".join(n.split()) not in drop]


def bodies():
    """B05.03 One statutory authority and one registered society, each with its constituting basis."""
    return [{"body_id": "SB-CDA", "name": "Capital Development Authority (synthetic)", "kind": "statutory-authority",
             "basis": {"type": "act", "cite": "synthetic Development Act, s.3"},
             "contracting_party": "Capital Development Authority"},
            {"body_id": "SB-NBC", "name": "National Building Council (synthetic)", "kind": "autonomous-society",
             "basis": {"type": "charter", "cite": "synthetic society registration certificate"},
             "contracting_party": "National Building Council"}]


def oversight(moved=False):
    """B05.03 Dated supervising-ministry orders; `moved` transfers SB-CDA to MIN-RTH from 1 October 2026."""
    rows = [{"body_id": "SB-CDA", "ministry": "MIN-HUA", "from": "2020-04-01", "to": None, "order": "SYN-ORD-11"},
            {"body_id": "SB-NBC", "ministry": "MIN-HUA", "from": "2019-01-01", "to": None, "order": "SYN-ORD-07"}]
    if moved:
        rows[0]["to"] = "2026-10-01"
        rows.append({"body_id": "SB-CDA", "ministry": "MIN-RTH", "from": "2026-10-01", "to": None, "order": "SYN-ORD-31"})
    return rows


BODY_NOTICES = [{"ref": "CDA/EE/12/2026-27", "date": "2026-07-01", "contracting_party": "Capital Development Authority"},
                {"ref": "CDA/EE/31/2026-27", "date": "2026-11-15", "contracting_party": "Capital  Development Authority"},
                {"ref": "NBC/T/04/2026", "date": "2026-11-20", "contracting_party": "National Building Council"}]

LEVELS = ("ministry", "department", "zone", "circle", "division")


def office_links(transfer=False, overlap=False):
    """B05.04 Effective-dated office-to-parent links; `transfer` moves DIV-EAST to the southern zone on 1 September."""
    def link(child, parent, level, start="2000-01-01", end=None):
        return {"child": child, "parent": parent, "level": level, "from": start, "to": end}
    rows = [link("OFF-CPWD", "MIN-HUA", "department"), link("ZONE-N", "OFF-CPWD", "zone"),
            link("ZONE-S", "OFF-CPWD", "zone"), link("CIR-3", "ZONE-N", "circle"), link("CIR-7", "ZONE-N", "circle"),
            link("CIR-9", "ZONE-S", "circle"), link("DIV-EAST", "CIR-3", "division", "2020-04-01"),
            link("DIV-WEST", "CIR-7", "division", "2020-04-01"), link("DIV-ANNEX", "ZONE-S", "division", "2025-01-01")]
    if transfer or overlap:
        rows[6]["to"] = "2026-09-01"
        rows.append(link("DIV-EAST", "CIR-9", "division", "2026-08-15" if overlap else "2026-09-01"))
    return rows


CHAIN_NOTICES = [{"ref": "41/EE/DIV-EAST/2026-27", "office": "DIV-EAST", "date": "2026-07-14"},
                 {"ref": "18/EE/DIV-WEST/2026-27", "office": "DIV-WEST", "date": "2026-07-20"},
                 {"ref": "02/EE/DIV-ANNEX/2026-27", "office": "DIV-ANNEX", "date": "2026-07-22"}]
LATER_NOTICE = {"ref": "57/EE/DIV-EAST/2026-27", "office": "DIV-EAST", "date": "2026-09-20"}


def buyer_registry():
    """B05.05 Registered buyer labels and the dated rename and merger orders."""
    labels = [{"id": "BUY-UDA", "label": "Urban Development Agency"}, {"id": "BUY-HB", "label": "Housing Board"},
              {"id": "BUY-SHB", "label": "Slum Housing Board"},
              {"id": "BUY-HDC", "label": "Housing Development Corporation"}]
    orders = [{"order": "SYN-GO-2024-17", "kind": "rename", "id": "BUY-UDA", "old": "Urban Development Agency",
               "new": "Urban Infrastructure Agency", "effective": "2024-04-01"},
              {"order": "SYN-GO-2026-05", "kind": "merger", "from": ["BUY-HB", "BUY-SHB"], "successor": "BUY-HDC",
               "effective": "2026-06-01"}]
    return labels, orders


MERGER_NOTICES = [{"ref": "UDA/T/14/2023-24", "label": "Urban Development Agency", "date": "2023-11-02"},
                  {"ref": "UIA/T/03/2026-27", "label": "Urban Infrastructure Agency", "date": "2026-05-05"},
                  {"ref": "HB/EE/09/2026-27", "label": "Housing Board", "date": "2026-04-20"},
                  {"ref": "HDC/EE/02/2026-27", "label": "Housing Development Corporation", "date": "2026-07-10"}]
OLD_LABEL_NOTICE = {"ref": "HB/EE/15/2026-27", "label": "Housing Board", "date": "2026-08-01"}

HOSTED_NOTICES = [{"ref": "41/EE/DIV-EAST/2026-27", "office": "DIV-EAST", "date": "2026-07-14",
                   "url": CPPP + "/app/tender/41"},
                  {"ref": "CDA/EE/12/2026-27", "contracting_party": "Capital Development Authority",
                   "date": "2026-07-01", "url": CPPP + "/app/tender/12"},
                  {"ref": "PORTAL/NOTICE/7", "date": "2026-07-02", "url": CPPP + "/app/notice/7",
                   "publisher": "Central Public Procurement Portal"}]


def copy(value):
    return deepcopy(value)


# ---------------------------------------------------------------- group 2: CPPP eProcurement
T0 = "2026-01-01T00:00:00Z"
T1 = "2027-04-01T00:00:00Z"
AT = "2026-12-10T10:00:00Z"


def _rule(rid, action, path, cls, **extra):
    row = {"id": rid, "action": action, "path": path, "owner": "CPPP", "class": cls, "effect": "allow",
           "start": T0, "end": T1}
    row.update(extra)
    return row


def cppp_terms(export=True):
    """B05.06 Synthetic dated CPPP terms: views and the organisation filter allowed; export only while `export`."""
    rules = [_rule("t-view", "listing", "/app/", "view", min_minutes=60),
             _rule("t-filter", "listing", "/app/", "filter", min_minutes=60)]
    if export:
        rules.append(_rule("t-export", "mirror", "/export/", "export"))
    return {"snapshots": [{"id": "cppp-terms-1", "origin": CPPP, "url": CPPP + "/terms", "observed_at": T0,
                           "evidence": "synthetic CPPP terms page", "robots": {"url": CPPP + "/robots.txt",
                                                                               "disallow": []},
                           "rules": rules}]}


CPPP_ROUTES = [
    {"id": "view-active", "path": "/app/active-tenders", "method": "GET", "class": "view", "action": "listing",
     "interval_minutes": 60, "accessible": True},
    {"id": "filter-org", "path": "/app/org-filter", "method": "POST", "class": "filter", "action": "listing",
     "interval_minutes": 60, "accessible": True},
    {"id": "export-org", "path": "/export/org-tenders", "method": "GET", "class": "export", "action": "mirror",
     "accessible": True},
    {"id": "feed-org", "path": "/feed/org-tenders", "method": "GET", "class": "feed", "action": "listing",
     "interval_minutes": 15, "accessible": True}]

LISTING_ROWS = [("2026_CPWD_810001_1", "Boundary wall at staff quarters", "05/EE/PD/2026-27", "15-Aug-2026 15:00"),
                ("2026_CPWD_810002_1", "Lift replacement, office block", "06/EE/PD/2026-27", "18-Aug-2026 15:00"),
                ("2026_CPWD_810003_1", "Annual repairs to roads", "07/EE/PD/2026-27", "20-Aug-2026 15:00")]


def cppp_listing(org="Central Public Works Department", prompt=None, heading="Latest Tenders", pager="Page 1 of 2",
                 rows=LISTING_ROWS, status=200):
    """B05.07 A saved CPPP organisation listing page; `prompt` places a banner above the cached rows."""
    parts = ["<html><body>"]
    if prompt:
        parts.append("<div class='alert'>%s</div>" % prompt)
    parts.append("<h3>%s</h3><div class='org'>Organisation: %s</div>" % (heading, org))
    parts.append("<table><tr><th>Tender ID</th><th>Title</th><th>Tender Reference No</th><th>Closing Date</th></tr>")
    for row in rows:
        parts.append("<tr>" + "".join("<td>%s</td>" % c for c in row) + "</tr>")
    parts.append("</table>")
    if pager:
        parts.append("<div class='pager'>%s <a href='/app/active-tenders/2'>Next</a></div>" % pager)
    parts.append("</body></html>")
    return {"url": CPPP + "/app/active-tenders", "status": status, "html": "".join(parts)}


def org_chain_records(same_final_name=False):
    """B05.08 Two CPPP records sharing one reference string under two organisation chains."""
    final = "Project Division" if same_final_name else "Project Division II"
    return [{"tender_id": "2026_CPWD_810001_1", "reference": "05/EE/PD/2026-27",
             "org_path": [["Central Public Works Department", "CPWD"], ["CPWD New Delhi Zone", "Z-ND"],
                          ["Delhi Central Circle 3", "DCC-3"], ["Project Division", "PD-ND3"]]},
            {"tender_id": "2026_CPWD_810417_1", "reference": "05/EE/PD/2026-27",
             "org_path": [["Central Public Works Department", "CPWD"], ["CPWD Southern Zone", "Z-S"],
                          ["Bengaluru Central Circle", "BCC-1"], [final, "PD-BC1"]]},
            {"tender_id": "2026_CPWD_810002_1", "reference": "06/EE/PD/2026-27",
             "org_path": [["Central Public Works Department", "CPWD"], ["CPWD New Delhi Zone", "Z-ND"],
                          ["Delhi Central Circle 3", "DCC-3"], ["Project Division", "PD-ND3"]]}]


ORG_CODES = {"CPWD": "OFF-CPWD", "Z-ND": "ZONE-N", "Z-S": "ZONE-S", "DCC-3": "CIR-3", "PD-ND3": "DIV-EAST"}


def detail_page(tender_id="2026_CPWD_810001_1", redirect_to=None):
    """B05.09 A saved CPPP detail page; `redirect_to` serves a previous year's similarly titled job instead."""
    shown = redirect_to or tender_id
    body = ("Tender Details. Organisation Chain: CPWD||New Delhi Zone. Tender ID : %s. "
            "Title: Boundary wall at staff quarters. Work Value: 4,10,000." % shown)
    return {"requested": CPPP + "/app/detail/" + tender_id[10:16], "final": CPPP + "/app/detail/" + shown[10:16],
            "body": body, "fields": {"work_value": "4,10,000", "detail_title": "Boundary wall at staff quarters"}}


def tender_events(add_award=False):
    """B05.10 Enquiry and corrigendum pages for one tender; `add_award` adds a same-title award for another ID."""
    rows = [{"kind": "enquiry", "tender_id": "2026_CPWD_810001_1", "title": "Boundary wall at staff quarters",
             "date": "2026-07-14", "citation": CPPP + "/app/detail/810001"},
            {"kind": "corrigendum", "tender_id": "2026_CPWD_810001_1", "title": "Date extension",
             "date": "2026-07-25", "citation": CPPP + "/app/corrigendum/810001-1"},
            {"kind": "enquiry", "tender_id": "2026_CPWD_810002_1", "title": "Lift replacement, office block",
             "date": "2026-07-15", "citation": CPPP + "/app/detail/810002"},
            {"kind": "award", "tender_id": "2026_CPWD_810002_1", "title": "Lift replacement, office block",
             "date": "2026-09-02", "citation": CPPP + "/app/aoc/810002"}]
    if add_award:
        rows.append({"kind": "award", "tender_id": "2026_CPWD_810417_1", "title": "Boundary wall at staff quarters",
                     "date": "2026-09-30", "citation": CPPP + "/app/aoc/810417"})
    return rows


# ---------------------------------------------------------------- group 3: CPPP ePublishing
WINDOW = {"start": "2026-08-01T00:00", "end": "2026-08-31T23:59", "frozen_at": "2026-09-02T06:00"}


def epub_records():
    """B05.11 ePublishing records inside the frozen August window."""
    return [{"issuer": "DIV-EAST", "ref": "09/EE/DIV-EAST/2026-27", "published": "2026-08-03T11:00"},
            {"issuer": "DIV-WEST", "ref": "21/EE/DIV-WEST/2026-27", "published": "2026-08-30T10:00"},
            {"issuer": "SB-CDA", "ref": "CDA/EE/18/2026-27", "published": "2026-08-07T12:00"}]


def transaction_records(late=False):
    """B05.11 Transaction listings; `late` moves the DIV-WEST match just past the window cutoff."""
    return [{"issuer": "DIV-EAST", "ref": "09/EE/DIV-EAST/2026-27", "published": "2026-08-04T09:00"},
            {"issuer": "DIV-WEST", "ref": "21/EE/DIV-WEST/2026-27",
             "published": "2026-09-01T00:01" if late else "2026-08-31T09:00"},
            {"issuer": "DIV-ANNEX", "ref": "03/EE/DIV-ANNEX/2026-27", "published": "2026-08-12T16:00"},
            {"issuer": "DIV-WEST", "ref": "09/EE/DIV-EAST/2026-27", "published": "2026-08-09T09:00"}]


NIT_TEXT = ("Central Public Works Department. NIT No. 09/EE/DIV-EAST/2026-27. The Executive Engineer, DIV-EAST, "
            "on behalf of the President of India invites sealed item rate bids from eligible contractors for "
            "boundary wall works. Sealed bids shall be delivered by hand or registered post to the Executive "
            "Engineer, DIV-EAST, Room 210, Synthetic Bhawan, New Delhi 110001 by 15:00 on 25.08.2026.")
CIRCULAR_TEXT = ("Office Memorandum No. SYN-PPD/2026/14 dated 01.07.2026. Revised procurement thresholds: works "
                 "above Rs 25 lakh shall be advertised on the central portal and ministries shall invite open "
                 "tenders beyond this limit.")


def published_row(circular_first=False):
    """B05.12 One ePublishing register row; `circular_first` inserts a policy attachment ahead of the NIT."""
    docs = [{"name": "NIT_09_EE_DIV-EAST.pdf", "text": NIT_TEXT}]
    if circular_first:
        docs.insert(0, {"name": "OM_thresholds_2026.pdf", "text": CIRCULAR_TEXT})
    return {"row_id": "EPUB-0091", "issuer": "DIV-EAST", "issuer_name": "Executive Engineer, DIV-EAST",
            "documents": docs}


SIBLING_ROW = {"row_id": "EPUB-0094", "issuer": "SB-CDA", "issuer_name": "Capital Development Authority",
               "documents": [{"name": "CDA_NIT_18.pdf", "text": (
                   "Capital Development Authority. NIT No. CDA/EE/18/2026-27. The Capital Development Authority "
                   "invites percentage rate bids from registered contractors for drain desilting. Bids shall be "
                   "submitted online at https://etender.cda.invalid/ by 15:00 on 28.08.2026.")}]}


def physical_notice(download=False):
    """B05.13 A sealed-bid notice advertised on ePublishing; `download` adds a digital document link."""
    text = NIT_TEXT
    if download:
        text += " Tender documents may be downloaded from " + EPUB + "/docs/EPUB-0091.pdf free of cost."
    return {"ref": "09/EE/DIV-EAST/2026-27", "text": text, "publication_url": EPUB + "/notice/EPUB-0091"}


ONLINE_NOTICE = {"ref": "CDA/EE/18/2026-27", "text": SIBLING_ROW["documents"][0]["text"],
                 "publication_url": EPUB + "/notice/EPUB-0094"}


def date_fields(drop_close=False):
    """B05.14 CPPP date labels for one notice; `drop_close` leaves the bid submission field empty."""
    return [["Published Date", "03-Aug-2026 11:00 AM"],
            ["Document Download / Sale Start Date", "03-Aug-2026 11:00 AM"],
            ["Document Download / Sale End Date", "25-Aug-2026 02:00 PM"],
            ["Bid Submission Start Date", "04-Aug-2026 10:00 AM"],
            ["Bid Submission End Date", "" if drop_close else "25-Aug-2026 03:00 PM"],
            ["Bid Opening Date", "26-Aug-2026 03:30 PM"],
            ["Closing Date", "25-Aug-2026"]]


SIBLING_DATES = [["Published Date", "07-Aug-2026 12:00 PM"], ["Bid Submission End Date", "28-Aug-2026 03:00 PM"]]

BID_PAGES = {CPWD + "/tender/811009": {"office": "DIV-EAST", "reference": "09/EE/DIV-EAST/2026-27",
                                       "tender_id": "2026_CPWD_811009_1"},
             CPWD + "/tender/811777": {"office": "DIV-WEST", "reference": "09/EE/DIV-WEST/2026-27",
                                       "tender_id": "2026_CPWD_811777_1"}}


def linked_nit(wrong_division=False):
    """B05.15 An NIT citing its external bidding page; `wrong_division` routes it to another division's serial 09."""
    return {"issuer": "DIV-EAST", "reference": "09/EE/DIV-EAST/2026-27",
            "external": CPWD + ("/tender/811777" if wrong_division else "/tender/811009")}


SIBLING_NIT = {"issuer": "DIV-WEST", "reference": "09/EE/DIV-WEST/2026-27", "external": CPWD + "/tender/811777"}
INFO_NOTICE = {"ref": "21/EE/DIV-WEST/2026-27", "issuer": "DIV-WEST", "publication_url": EPUB + "/notice/EPUB-0097",
               "text": ("Central Public Works Department. NIT No. 21/EE/DIV-WEST/2026-27. The Executive Engineer, "
                        "DIV-WEST invites sealed percentage rate bids from enlisted contractors for roof repairs. "
                        "Sealed bids shall be delivered to the Executive Engineer, DIV-WEST, Block 4, Synthetic "
                        "Nagar, Kolkata 700001 by 15:00 on 14.09.2026. This notice is published for information.")}


# ---------------------------------------------------------------- group 4: CPWD field offices
def cpwd_tree(move=False):
    """B05.16 Dated synthetic CPWD office tree with aliases; `move` shifts DIV-SJHD from DCC-3 to DCC-7 on 1 September."""
    nodes = [{"id": "Z-ND", "level": "zone", "name": "New Delhi Zone", "state": "Delhi", "aliases": []},
             {"id": "Z-S", "level": "zone", "name": "Southern Zone", "state": "Karnataka", "aliases": []},
             {"id": "DCC-3", "level": "circle", "name": "Delhi Central Circle 3", "state": "Delhi", "aliases": []},
             {"id": "DCC-7", "level": "circle", "name": "Delhi Central Circle 7", "state": "Delhi", "aliases": []},
             {"id": "BCC-1", "level": "circle", "name": "Bengaluru Central Circle 1", "state": "Karnataka",
              "aliases": []},
             {"id": "DIV-SJHD", "level": "division", "name": "Hospital Works Division (synthetic)", "state": "Delhi",
              "aliases": ["SJHD", "S.J.H.D."]},
             {"id": "DIV-NDD4", "level": "division", "name": "New Delhi Division IV (synthetic)", "state": "Delhi",
              "aliases": ["NDD-IV"]},
             {"id": "DIV-BCD2", "level": "division", "name": "Bengaluru Central Division II (synthetic)",
              "state": "Karnataka", "aliases": ["BCD-II", "BCD2"]}]
    edges = [{"child": "DCC-3", "parent": "Z-ND", "from": "2015-04-01", "to": None},
             {"child": "DCC-7", "parent": "Z-ND", "from": "2015-04-01", "to": None},
             {"child": "BCC-1", "parent": "Z-S", "from": "2015-04-01", "to": None},
             {"child": "DIV-SJHD", "parent": "DCC-3", "from": "2018-04-01", "to": "2026-09-01" if move else None},
             {"child": "DIV-NDD4", "parent": "DCC-7", "from": "2018-04-01", "to": None},
             {"child": "DIV-BCD2", "parent": "BCC-1", "from": "2018-04-01", "to": None}]
    if move:
        edges.append({"child": "DIV-SJHD", "parent": "DCC-7", "from": "2026-09-01", "to": None})
    return {"edition": "2026-12-01", "nodes": nodes, "edges": edges}


TREE_REFS = [("65/EE/SJHD/2026-27", "2026-07-14"), ("65/EE/BCD-II/2026-27", "2026-07-20"),
             ("71/EE/S.J.H.D./2026-27", "2026-09-15")]


def route_observations(corrigendum_shell=False, home_only=False):
    """B05.17 Independent evidence rows for the CPWD home, register, NIT file and correction list."""
    rows = [{"route": "home", "url": CPWD + "/", "checked_at": "2026-12-10T09:00Z", "status": 200,
             "facts": {"title": "eTender home"}},
            {"route": "register", "url": CPWD + "/register/active", "checked_at": "2026-12-10T09:05Z", "status": 200,
             "facts": {"heading": "Active Tenders", "rows": 42}},
            {"route": "nit", "url": CPWD + "/nit/65-EE-SJHD-2026-27.pdf", "checked_at": "2026-12-10T09:07Z",
             "status": 200, "facts": {"content_type": "application/pdf", "reference": "65/EE/SJHD/2026-27",
                                      "sha256": "5" * 64}},
            {"route": "corrigendum", "url": CPWD + "/corrigendum/list", "checked_at": "2026-12-10T09:09Z",
             "status": 200, "facts": {"heading": "Corrigendum / Recall List", "rows": 3}}]
    if corrigendum_shell:
        rows[3]["facts"] = {"heading": None, "rows": 0}
    return rows[:1] if home_only else rows


def official_nits():
    """B05.18 Official NIT facts as read from the verified NIT route (synthetic replicas)."""
    return [{"reference": "65/EE/SJHD/2026-27", "nit_date": "2026-07-14", "work": "Repairs to ward block B",
             "lots": ["Package 1", "Package 2"], "url": CPWD + "/nit/65-EE-SJHD-2026-27.pdf"},
            {"reference": "65/EE/BCD-II/2026-27", "nit_date": "2026-07-20", "work": "Resurfacing of campus roads",
             "lots": ["Package 1"], "url": CPWD + "/nit/65-EE-BCD-II-2026-27.pdf"}]


def lead(package="Package 2"):
    """B05.18 An independently discovered third-party lead; `package` may differ from the official NIT."""
    return {"reference": "65/EE/SJHD/2026-27", "division": "SJHD", "date": "2026-07-14", "package": package,
            "source": "third-party bulletin (synthetic)"}


SIBLING_LEAD = {"reference": "65/EE/BCD-II/2026-27", "division": "BCD-II", "date": "2026-07-20",
                "package": "Package 1", "source": "third-party bulletin (synthetic)"}
SITE = "Ward Block B, Synthetic Hospital Campus, New Delhi 110029"


def site_records(goods=False):
    """B05.19 CPWD works, its CPPP copy and another division's work; `goods` adds a GeM order at the same site."""
    rows = [{"source": "cpwd", "kind": "works", "office": "DIV-SJHD", "reference": "65/EE/SJHD/2026-27",
             "package": "Package 2", "site": SITE, "scope": "civil and plumbing works"},
            {"source": "cppp", "kind": "works", "office": "DIV-SJHD", "reference": "65/EE/SJHD/2026-27",
             "package": "Package 2", "site": SITE, "scope": "civil and plumbing works",
             "tender_id": "2026_CPWD_812065_1"},
            {"source": "cpwd", "kind": "works", "office": "DIV-BCD2", "reference": "65/EE/BCD-II/2026-27",
             "package": "Package 1", "site": "Campus roads, Synthetic Institute, Bengaluru 560001",
             "scope": "road resurfacing"}]
    if goods:
        rows.append({"source": "gem", "kind": "goods", "office": "DIV-SJHD", "reference": "GEM/2026/B/SYN-0065",
                     "package": None, "site": SITE, "scope": "supply of LED light fittings"})
    return rows


def round_history():
    """B05.20 The original CPWD round for work W-SJHD-0065 with its notice digest."""
    return {"work": "W-SJHD-0065", "title": "Repairs to ward block B",
            "rounds": [{"round": 1, "nit": "65/EE/SJHD/2026-27", "call_date": "2026-07-14",
                        "notice_sha256": "a" * 64, "events": []}]}


RECALL = {"order": "SYN-RECALL-65", "kind": "recall", "cites": "65/EE/SJHD/2026-27", "date": "2026-08-05",
          "source": CPWD + "/corrigendum/list"}


def reissue(cited=True, call_date="2026-08-20"):
    """B05.20 A fresh call with the same title and serial after the recall."""
    row = {"nit": "65/EE/SJHD/2026-27", "title": "Repairs to ward block B", "call_date": call_date,
           "notice_sha256": "b" * 64}
    if cited:
        row["cites_earlier"] = {"reference": "65/EE/SJHD/2026-27", "call_date": "2026-07-14"}
    return row


def sibling_history():
    return {"work": "W-BCD2-0065", "title": "Resurfacing of campus roads",
            "rounds": [{"round": 1, "nit": "65/EE/BCD-II/2026-27", "call_date": "2026-07-20",
                        "notice_sha256": "c" * 64, "events": []}]}


# ---------------------------------------------------------------- group 5: central completeness
PERIOD = ("2026-08-01", "2026-08-31")
BOARD = "https://cpwd.gov.invalid/sjhd/notices"


def department_board():
    """B05.21 The DIV-SJHD department board for August, frozen with its observation time."""
    items = [("61/EE/SJHD/2026-27", "2026-08-02"), ("62/EE/SJHD/2026-27", "2026-08-09"),
             ("63/EE/SJHD/2026-27", "2026-08-21"), ("58/EE/SJHD/2026-27", "2026-07-28")]
    return {"office": "DIV-SJHD", "url": BOARD, "observed_at": "2026-09-01T10:00Z",
            "items": [{"ref": r, "date": d, "url": "%s/nit-%s.pdf" % (BOARD, r.split("/")[0])} for r, d in items]}


def cppp_results(drop=()):
    """B05.21 CPPP organisation results for the same period; `drop` removes entries from CPPP only."""
    items = [("61/EE/SJHD/2026-27", "2026-08-02", "2026_CPWD_812061_1"),
             ("62/EE/SJHD/2026-27", "2026-08-10", "2026_CPWD_812062_1"),
             ("63/EE/SJHD/2026-27", "2026-08-21", "2026_CPWD_812063_1"),
             ("64/EE/SJHD/2026-27", "2026-08-25", "2026_CPWD_812064_1")]
    return {"observed_at": "2026-09-01T11:00Z", "items": [
        {"ref": r, "date": d, "office": "DIV-SJHD", "tender_id": t} for r, d, t in items if r not in drop]}


def ministry_documents(illustrative_deadline=False):
    """B05.22 Ministry publications: two invitations and one threshold circular."""
    circular = ("Office Memorandum No. SYN-PPD/2026/19 dated 12.08.2026. Revised procurement thresholds for works: "
                "estimates above Rs 25 lakh require open tendering on the central portal.")
    if illustrative_deadline:
        circular += (" Illustration: where the threshold applies, bids shall be submitted by 15:00 on 31.12.2026 "
                     "under the open procedure.")
    return [{"name": "NIT_61_EE_SJHD.pdf", "issuer_name": "Executive Engineer, DIV-SJHD",
             "text": ("NIT No. 61/EE/SJHD/2026-27. The Executive Engineer, DIV-SJHD invites item rate bids from "
                      "enlisted contractors for ward repairs. Bids shall be submitted online by 15:00 on 20.08.2026.")},
            {"name": "OM_SYN-PPD-2026-19.pdf", "issuer_name": "Procurement Policy Division", "text": circular},
            {"name": "NIT_63_EE_SJHD.pdf", "issuer_name": "Executive Engineer, DIV-SJHD",
             "text": ("NIT No. 63/EE/SJHD/2026-27. The Executive Engineer, DIV-SJHD invites percentage rate bids from "
                      "enlisted contractors for lift works. Bids shall be submitted online by 15:00 on 04.09.2026.")}]


def division_lists(swap=False):
    """B05.23 Dated official office lists for two divisions in different states; `swap` exchanges their ID lists."""
    sjhd = ["61/EE/SJHD/2026-27", "62/EE/SJHD/2026-27", "63/EE/SJHD/2026-27", "64/EE/SJHD/2026-27"]
    bcd = ["11/EE/BCD-II/2026-27", "12/EE/BCD-II/2026-27", "13/EE/BCD-II/2026-27", "14/EE/BCD-II/2026-27"]
    if swap:
        sjhd, bcd = bcd, sjhd
    return [{"list_id": "SYN-LIST-SJHD-2026-08", "division": "DIV-SJHD", "state": "Delhi", "dated": "2026-09-01",
             "ids": sjhd},
            {"list_id": "SYN-LIST-BCD2-2026-08", "division": "DIV-BCD2", "state": "Karnataka", "dated": "2026-09-02",
             "ids": bcd}]


DIVISION_OBSERVED = {"DIV-SJHD": ["61/EE/SJHD/2026-27", "63/EE/SJHD/2026-27", "64/EE/SJHD/2026-27"],
                     "DIV-BCD2": ["11/EE/BCD-II/2026-27", "12/EE/BCD-II/2026-27", "14/EE/BCD-II/2026-27",
                                  "13/EE/BCD-II/2026-27"]}
ISSUE_DATES = {"DIV-SJHD": "2026-08-15", "DIV-BCD2": "2026-08-15"}


def mirror_records(republish=False):
    """B05.24 Office originals and a ministry mirror; `republish` adds the mirror again a day later, title abbreviated."""
    rows = [{"source": "office", "url": BOARD + "/nit-61.pdf", "issuer": "DIV-SJHD", "nit": "61/EE/SJHD/2026-27",
             "package": "Package 1", "title": "Repairs to hostel block, Package 1", "date": "2026-08-02"},
            {"source": "ministry", "url": "https://mohua.gov.invalid/tenders/cpwd-61", "issuer": "DIV-SJHD",
             "nit": "61/EE/SJHD/2026-27", "package": "Package 1", "title": "Repairs to hostel block, Package 1",
             "date": "2026-08-02"},
            {"source": "office", "url": BOARD + "/nit-63.pdf", "issuer": "DIV-SJHD", "nit": "63/EE/SJHD/2026-27",
             "package": "Package 1", "title": "Lift works, Package 1", "date": "2026-08-21"}]
    if republish:
        rows.append({"source": "ministry", "url": "https://mohua.gov.invalid/tenders/cpwd-61-republished",
                     "issuer": "DIV-SJHD", "nit": "61 / EE / SJHD / 2026-27", "package": "Package 1",
                     "title": "Repairs hostel blk", "date": "2026-08-03"})
    return rows


GAP_MONTHS = ["2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09"]
GAP_FIELDS = ["reference", "work_title", "nit_date", "bid_close", "package"]


def office_observations(close=None):
    """B05.25 Months with a verified observation per CPWD office; `close` adds one (office, month)."""
    seen = {"DIV-SJHD": list(GAP_MONTHS), "DIV-BCD2": ["2026-04", "2026-05", "2026-08", "2026-09"],
            "DIV-NDD4": ["2026-04", "2026-07"], "DIV-ANNEX": []}
    if close:
        seen[close[0]] = sorted(seen[close[0]] + [close[1]])
    return seen


DEPARTMENTS = [{"id": "OFF-CPWD", "name": "Central Public Works Department"},
               {"id": "OFF-DOE", "name": "Directorate of Estates"},
               {"id": "OFF-LDO", "name": "Land and Development Office"}]
