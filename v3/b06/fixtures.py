"""B06 synthetic fixtures modelled on the spec's examples; no value here was observed on a real portal."""
# GeM numbers quoted by the spec (8292996, 7987573 and the four NPL bids) appear only as synthetic replicas.
# Numbers starting 99 are invented. Hosts use the reserved .invalid domain.
from copy import deepcopy

SYNTHETIC = True

GEM = "https://gem.invalid"
T0 = "2026-01-01T00:00:00Z"
T1 = "2027-04-01T00:00:00Z"


def copy(value):
    return deepcopy(value)


# ---------------------------------------------------------------- group 1: channel decision
BID_ROUTE = {"id": "gem-bid-search", "kind": "bid", "url": GEM + "/bidlists", "public": True}
RA_ROUTE = {"id": "gem-ra-search", "kind": "reverse_auction", "url": GEM + "/ralists", "public": True}
IREL_BID = "GEM/2026/B/8292996"  # synthetic replica of the number the spec quotes


def bid_search(category="SYN-CAT-RARE-EARTH-PROCESSING", page=1, rows=None):
    """B06.01 One saved public search page: parameters plus the result rows shown on it."""
    if rows is None:
        rows = [{"result_id": "SYN-RES-0001", "bid": IREL_BID},
                {"result_id": "SYN-RES-0002", "bid": "GEM/2026/B/9900102"}]
    return {"route": BID_ROUTE, "params": {"category": category, "page": page, "sort": "bid-end-date-asc"},
            "rows": rows, "observed_at": "2026-12-10T09:30:00Z"}


def empty_other_category():
    """B06.01 change: the same query for another product category returns an empty page."""
    out = bid_search(category="SYN-CAT-OFFICE-FURNITURE", page=3, rows=[])
    out["observed_at"] = "2026-12-10T09:35:00Z"
    return out


COPY_BID = "GEM/2026/B/9900201"
SIBLING_BID = "GEM/2026/B/9900202"


def copy_rows(stale=False):
    """B06.02 Feed row, buyer document and CPPP mirror for two bids; `stale` gives feed and CPPP one stale close."""
    close = "2026-12-28T15:00+05:30"
    stale_close = "2026-12-21T15:00+05:30"
    feed_up = "gem-feed@rev1" if stale else "gem-feed@rev2"
    rows = [
        {"channel": "gem-feed", "grant": "SYN-GRANT-FEED-01", "upstream": feed_up, "bid": COPY_BID,
         "fields": {"title": "Supply of vacuum pumps", "closes_at": stale_close if stale else close}},
        {"channel": "buyer-document", "upstream": "buyer-file:SYN-BUYER-NIT-17", "bid": COPY_BID,
         "fields": {"title": "Supply of vacuum pumps", "closes_at": close}},
        {"channel": "cppp-mirror", "upstream": feed_up, "bid": COPY_BID,
         "fields": {"title": "Supply of vacuum pumps", "closes_at": stale_close if stale else close}},
        {"channel": "gem-feed", "grant": "SYN-GRANT-FEED-01", "upstream": "gem-feed@rev2", "bid": SIBLING_BID,
         "fields": {"title": "Annual maintenance of chillers", "closes_at": "2026-12-30T11:00+05:30"}},
        {"channel": "buyer-document", "upstream": "buyer-file:SYN-BUYER-NIT-18", "bid": SIBLING_BID,
         "fields": {"title": "Annual maintenance of chillers", "closes_at": "2026-12-30T11:00+05:30"}},
    ]
    return rows


def route_response(route_id, at, expired=False):
    """B06.03 A saved response from one search route; `expired` returns a session-expired page with HTTP 200."""
    if expired:
        return {"route": route_id, "at": at, "status": 200, "body": "Your session has expired. Please login again."}
    return {"route": route_id, "at": at, "status": 200, "rows": 25, "body": "Showing 1 - 25 of 25 results"}


def _rule(rid, action, path, cls, **extra):
    row = {"id": rid, "action": action, "path": path, "owner": "GeM", "class": cls, "effect": "allow",
           "start": T0, "end": T1}
    row.update(extra)
    return row


def gem_terms(storage=True):
    """B06.04 Synthetic dated GeM terms: link, extract and listing metadata allowed; retention only while `storage`."""
    rules = [_rule("t-link-doc", "link", "/bid-docs/", "bid-document"),
             _rule("t-extract-doc", "extract", "/bid-docs/", "bid-document"),
             _rule("t-link-list", "link", "/bidlists", "listing"),
             _rule("t-meta-list", "metadata", "/bidlists", "listing")]
    if storage:
        rules.append(_rule("t-retain-doc", "retain", "/bid-docs/", "bid-document", days=30))
    return {"snapshots": [{"id": "gem-terms-1", "origin": GEM, "url": GEM + "/terms", "observed_at": T0,
                           "evidence": "synthetic GeM terms page", "robots": {"url": GEM + "/robots.txt",
                                                                             "disallow": []},
                           "rules": rules}]}


GEM_ASSETS = [
    {"id": "bid-pdf", "url": GEM + "/bid-docs/SYN-9900201.pdf", "owner": "GeM", "class": "bid-document",
     "public": True, "captured_at": "2026-12-10T09:00:00Z"},
    {"id": "bid-list", "url": GEM + "/bidlists", "owner": "GeM", "class": "listing", "public": True}]
ACTIONS = {"view": "link", "extraction": "extract", "retention": "retain", "reuse": "mirror", "metadata": "metadata"}
USES = {"bid-pdf": ["view", "extraction", "retention", "reuse"], "bid-list": ["view", "metadata", "reuse"]}
AT = "2026-12-10T10:00:00Z"


def irel_entry(unit="OSCOM", printed_bid=IREL_BID):
    """B06.05 Synthetic replica of the cited IREL buyer entry; the reference string is invented."""
    return {"buyer": "IREL (India) Limited", "unit": unit, "reference": "SYN-IREL-PUR-0042",
            "printed_bid": printed_bid, "citation": {"source": "synthetic IREL tender entry", "page": 1, "line": 4}}


def irel_other_unit():
    """B06.05 change: the same IREL reference presented under another operating unit, with no GeM number."""
    return irel_entry(unit="Chavara", printed_bid=None)


# ---------------------------------------------------------------- group 2: buyer mapping
DIRECTORY = {
    "edition": "SYN-DIR-2026-12",
    "entities": [
        {"id": "SYN-BR-HEALTH", "name": "Health Department, Government of Bihar", "level": "state",
         "jurisdiction": "Bihar", "aliases": ["Health Dept Bihar"], "office_codes": ["BR-HLTH-PAT"],
         "parents": [{"parent": "GOV-BR", "from": "2000-11-15", "to": None}]},
        {"id": "SYN-IN-HEALTH", "name": "Ministry of Health and Family Welfare", "level": "central",
         "jurisdiction": "India", "aliases": ["MoHFW"], "office_codes": ["IN-MOHFW-DEL"],
         "parents": [{"parent": "GOV-IN", "from": "1950-01-26", "to": None}]},
        {"id": "SYN-BR-PHED", "name": "Public Health Engineering Department, Bihar", "level": "state",
         "jurisdiction": "Bihar", "aliases": ["PHED"], "office_codes": ["BR-PHED-PAT"],
         "parents": [{"parent": "GOV-BR", "from": "2000-11-15", "to": None}]},
        {"id": "SYN-JH-PHED", "name": "Drinking Water and Sanitation Department, Jharkhand", "level": "state",
         "jurisdiction": "Jharkhand", "aliases": ["PHED"], "office_codes": ["JH-PHED-RAN"],
         "parents": [{"parent": "GOV-JH", "from": "2000-11-15", "to": None}]},
        {"id": "SYN-BR-POWER", "name": "Synthetic Bihar Power Holding Company", "level": "state",
         "jurisdiction": "Bihar", "aliases": ["SBPHC"], "office_codes": ["BR-PWR-PAT"],
         "parents": [{"parent": "GOV-BR", "from": "2012-11-01", "to": None}]},
    ],
    "operators": {"GeM": {"name": "GeM marketplace", "level": "central"}},
}
STATE_BID = "GEM/2026/B/9900601"
CENTRAL_BID = "GEM/2026/B/9900602"


def state_bid():
    """B06.06-09 A state health department buys on GeM with two delivery clauses inside Bihar."""
    org = "Health Department, Government of Bihar"
    return {"bid": STATE_BID, "marketplace": "GeM", "buyer_org_id": "SYN-BR-HEALTH", "buying_org": org,
            "signature": {"issuer": org, "role": "purchase-order-issuer"},
            "office": {"name": "Directorate of Health Services", "pin": "800001", "state": "Bihar"},
            "items": [{"line": "I-1", "item": "Pulse oximeter", "qty": 100},
                      {"line": "I-2", "item": "Infusion pump", "qty": 30}],
            "deliveries": [
                {"clause": "D-1", "line": "I-1", "dest": "SYN-CON-PAT", "site": "District Hospital Store",
                 "pin": "800001", "state": "Bihar", "level": "state", "qty": 100,
                 "recipient": "District Hospital Store"},
                {"clause": "D-2", "line": "I-2", "dest": "SYN-CON-PUR", "site": "Regional Drug Warehouse",
                 "pin": "854301", "state": "Bihar", "level": "state", "qty": 30,
                 "recipient": "Regional Drug Warehouse"}]}


def central_bid():
    org = "Ministry of Health and Family Welfare"
    return {"bid": CENTRAL_BID, "marketplace": "GeM", "buyer_org_id": "SYN-IN-HEALTH", "buying_org": org,
            "signature": {"issuer": org, "role": "purchase-order-issuer"},
            "office": {"name": "Medical Stores Organisation", "pin": "110011", "state": "Delhi"},
            "items": [{"line": "I-1", "item": "Syringe pump", "qty": 12}],
            "deliveries": [{"clause": "D-1", "line": "I-1", "dest": "SYN-CON-DEL", "site": "Central Store",
                            "pin": "110011", "state": "Delhi", "level": "central", "qty": 12,
                            "recipient": "Central Store"}]}


def central_delivery(bid):
    """B06.06 change: the state buyer's first delivery goes to a central government store in Delhi."""
    out = deepcopy(bid)
    out["deliveries"][0].update(site="Central Government Health Scheme Store", pin="110011", state="Delhi",
                                level="central", recipient="CGHS Store")
    return out


def new_recipient(bid):
    """B06.07 change: another department receives the first delivery; the purchase order issuer is unchanged."""
    out = deepcopy(bid)
    out["deliveries"][0]["recipient"] = "Medical College Store, Department of Medical Education"
    return out


def across_border(bid):
    """B06.08 change: the second consignee moves across the state border to West Bengal."""
    out = deepcopy(bid)
    out["deliveries"][1].update(site="Siliguri Transit Depot", pin="734001", state="West Bengal")
    return out


def split_delivery(bid):
    """B06.09 change: the 100-unit item is split into deliveries of 40 and 55."""
    out = deepcopy(bid)
    out["deliveries"][0]["qty"] = 40
    out["deliveries"].append({"clause": "D-3", "line": "I-1", "dest": "SYN-CON-GAY", "site": "Sub-divisional Store",
                              "pin": "823001", "state": "Bihar", "level": "state", "qty": 55,
                              "recipient": "Sub-divisional Store"})
    return out


ALIAS_NOTICES = [
    {"id": "N-PHED", "name": "PHED", "on": "2026-12-01", "parent": "GOV-BR"},
    {"id": "N-SBPHC", "name": "SBPHC", "on": "2026-12-01"},
    {"id": "N-OFFICE", "name": "PHED", "on": "2026-12-01", "office_code": "JH-PHED-RAN"},
]


# ---------------------------------------------------------------- group 3: bid capture
PDF_BID = "GEM/2026/B/9900311"


def buyer_pdf(broken=False):
    """B06.11 A permitted buyer PDF as page-by-page text; page 2 is a scanned annex carrying the GeM number."""
    annex = ["ANNEXURE-II (scanned)", "Ref No: SYN/BUYER/STORES/2026/118",
             "Procurement is made through GeM vide bid", PDF_BID + " dated 02.12.2026", "Signed: Stores Officer"]
    if broken:
        annex = annex[:3] + ["GEM/2026/B/99", "00311 dated 02.12.2026"] + annex[4:]
    return {"doc_id": "SYN-BUYER-DOC-118", "permitted": True,
            "pages": [["Office of the Stores Officer (synthetic)", "Subject: Supply of laboratory chemicals",
                       "Ref No: SYN/BUYER/STORES/2026/118", "Details are in the annexure."], annex]}


def second_pdf():
    return {"doc_id": "SYN-BUYER-DOC-119", "permitted": True,
            "pages": [["Tender No: SYN/BUYER/WORKS/2026/07", "Bid number GEM/2026/B/9900312 refers.",
                       "Closing as per GeM."]]}


def bid_notice():
    """B06.12 A notice that explicitly invites bids for a GeM item."""
    return {"id": "SYN-NOTICE-BID-1", "lines": [
        "Buyer: Synthetic Research Institute", "Category: Laboratory Chemicals", "Item: Analytical reagents, 40 lots",
        "Eligible sellers: All registered sellers; MSE preference applies",
        "The institute invites bids on GeM vide " + PDF_BID + "."]}


def seller_notice(products=False):
    """B06.12 A seller onboarding announcement; the change adds a product list resembling a procured item."""
    lines = ["Buyer: Synthetic Research Institute", "Eligible sellers: Startups and MSEs",
             "Sellers are invited to register on GeM and complete vendor assessment."]
    if products:
        lines[1:1] = ["Category: Laboratory Chemicals", "Item: Analytical reagents, glassware, solvents"]
    return {"id": "SYN-NOTICE-SELLER-1", "lines": lines}


CLOCK_BID = "GEM/2026/B/9900313"
PUBLISHED = "2026-12-05T10:30:00+05:30"
FIRST_CLOSE = "2026-12-26T15:00:00+05:30"


def same_day_reissues():
    """B06.13 change: the closing field is reissued twice on 20 Dec 2026."""
    return [{"rev_id": "SYN-REV-1", "field": "closes_at", "value": "2026-12-28T15:00:00+05:30",
             "effective_at": "2026-12-20T10:00:00+05:30"},
            {"rev_id": "SYN-REV-2", "field": "closes_at", "value": "2026-12-29T13:00:00+05:30",
             "effective_at": "2026-12-20T16:00:00+05:30"}]


def service_bid(custom=False):
    """B06.14 One services bid; the change swaps the standard form for a custom form with the same scope."""
    heading = ("Custom Bid for Services - Housekeeping and facility management" if custom
               else "Bid for Services")
    return {"bid": "GEM/2026/B/9900314", "heading": heading,
            "scope": ["Scope of work: Housekeeping and facility management services at the institute campus",
                      "Duration: 12 months"]}


def other_service_bid():
    return {"bid": "GEM/2026/B/9900315", "heading": "Bid for Services",
            "scope": ["Scope of work: Security services for two hostels", "Duration: 24 months"]}


def bid_document(revised=False, bid=CLOCK_BID):
    """B06.15 The issued bid document; the change serves revised bytes under the original filename."""
    body = "SYNTHETIC bid document for %s; closing 26 Dec 2026 15:00" % bid
    if revised:
        body = "SYNTHETIC bid document for %s; closing 28 Dec 2026 15:00 (revised)" % bid
    return {"bid": bid, "filename": "GeM-Bidding-%s.pdf" % bid.rsplit("/", 1)[1],
            "issued_on": "2026-12-20" if revised else "2026-12-05", "bytes": body.encode("utf-8"),
            "digest_permitted": True}


# ---------------------------------------------------------------- group 4: lifecycle sources
LC_BID = "GEM/2026/B/9900411"
LC_RA = "GEM/2026/R/9900588"
LC_OTHER = "GEM/2026/B/9900500"
SAME_SUFFIX_RA = "GEM/2026/R/9900411"
TEXT = {"buyer": "Synthetic Port Trust", "product": "Mooring ropes, polyamide, 64 mm"}


def lifecycle_records(link=True, unrelated=False):
    """B06.16-17 A bid with its reverse auction and a second bid; options drop the link or add a same-suffix RA."""
    rows = [dict(TEXT, number=LC_BID, published_at="2026-11-02T11:00:00+05:30"),
            dict(TEXT, number=LC_RA, published_at="2026-11-20T11:00:00+05:30"),
            {"number": LC_OTHER, "buyer": "Synthetic Water Board", "product": "Chlorine dosing pumps",
             "published_at": "2026-11-03T11:00:00+05:30"}]
    if link:
        rows[1]["parent_bid"] = LC_BID
        rows[1]["link_evidence"] = "RA page names its parent bid (synthetic)"
    if unrelated:
        rows.append({"number": SAME_SUFFIX_RA, "buyer": "Synthetic Water Board", "product": "Chlorine dosing pumps",
                     "parent_bid": LC_OTHER, "link_evidence": "RA page names its parent bid (synthetic)",
                     "published_at": "2026-11-25T11:00:00+05:30"})
    return rows


EXT_BID = "GEM/2026/B/9900431"
EXT_CLOSE = "2026-12-22T15:00:00+05:30"
EXT_CLAUSE = {"kind": "auto-extension", "metric": "bids_received", "below": 3, "extend_days": 7,
              "text": "Bid end date may be auto-extended if fewer than 3 bids are received (synthetic)."}


def participation(count=2):
    """B06.18 change: a participation signal that meets the stated threshold, with no posted extension."""
    return {"bid": EXT_BID, "bids_received": count, "observed_at": "2026-12-22T15:05:00+05:30"}


def extension_revision(bid=EXT_BID):
    return {"bid": bid, "rev_id": "SYN-GEM-REV-AX1", "source": "marketplace", "kind": "auto-extension",
            "posted_at": "2026-12-22T15:10:00+05:30", "closes_at": "2026-12-29T15:00:00+05:30"}


BSPTCL_BID = "GEM/2026/B/7987573"  # synthetic replica of the number the spec quotes


def bsptcl_board():
    """B06.19 Synthetic replica of BSPTCL issuer-board rows: the cancellation plus two unrelated rows."""
    return [{"issuer": "BSPTCL", "notice_id": "SYN-BSPTCL-CAN-01", "printed_ref": BSPTCL_BID, "action": "cancelled",
             "published_at": "2026-11-18T17:00:00+05:30"},
            {"issuer": "BSPTCL", "notice_id": "SYN-BSPTCL-EXT-02", "printed_ref": "GEM/2026/B/9900441",
             "action": "extended", "published_at": "2026-11-19T12:00:00+05:30"},
            {"issuer": "BSPTCL", "notice_id": "SYN-BSPTCL-CAN-03", "printed_ref": "7987573", "action": "cancelled",
             "published_at": "2026-11-21T12:00:00+05:30"}]


def older_active_snapshot():
    """B06.19 change: a marketplace snapshot read after the cancellation but dated before it, still active."""
    return {"bid": BSPTCL_BID, "status": "active", "as_of": "2026-11-15T09:00:00+05:30",
            "observed_at": "2026-11-25T10:00:00+05:30"}


CORR_BIDS = {"GEM/2026/B/9900421": {"closes_at": "2026-12-18T15:00:00+05:30", "emd": 50000},
             "GEM/2026/B/9900422": {"closes_at": "2026-12-19T15:00:00+05:30", "emd": 80000},
             "GEM/2026/B/9900423": {"closes_at": "2026-12-20T15:00:00+05:30", "emd": 20000}}


def corrigendum_rows(swap=False):
    """B06.20 Listing rows with corrigendum PDFs; `swap` exchanges the first two PDFs and keeps filenames."""
    pdfs = [["Corrigendum 1", "Bid No: GEM/2026/B/9900421", "Clause 4.2: closes_at = 2026-12-24T15:00:00+05:30"],
            ["Corrigendum 1", "Bid No: GEM/2026/B/9900422", "Clause 7.1: emd = 60000"],
            ["Corrigendum 1", "Bid No: GEM/2026/B/9900423", "Clause 4.2: closes_at = 2026-12-27T15:00:00+05:30"]]
    if swap:
        pdfs[0], pdfs[1] = pdfs[1], pdfs[0]
    names = ["corrigendum-9900421.pdf", "corrigendum-9900422.pdf", "corrigendum-9900423.pdf"]
    bids = sorted(CORR_BIDS)
    return [{"listed_under": b, "filename": n, "lines": p} for b, n, p in zip(bids, names, pdfs)]


# ---------------------------------------------------------------- group 5: GeM field audit
NPL_DISPUTED = ("GEM/2026/B/8360694", "GEM/2026/B/8362372")  # synthetic replicas; the GEM/2026/B/ prefix is assumed
NPL_CONTROLS = ("GEM/2026/B/8267508", "GEM/2026/B/8106306")  # synthetic replicas; the GEM/2026/B/ prefix is assumed


def npl_readings(pdf_first=False, twelve_hour=False):
    """B06.21/24 List and PDF readings per NPL bid; disputed times follow the spec, control times are placeholders."""
    # Which disputed time sits in the list and which in the PDF follows the spec's word order (unconfirmed).
    # The control bids' dates and times are invented: the spec says only that each pair matches.
    rows = [
        {"bid": NPL_DISPUTED[0], "source": "npl-list", "raw": "28-12-2026 13:00", "zone": "IST"},
        {"bid": NPL_DISPUTED[0], "source": "npl-pdf", "raw": "28/12/2026 16:00:00", "zone": "IST"},
        {"bid": NPL_DISPUTED[1], "source": "npl-list", "raw": "28-12-2026 16:00", "zone": "IST"},
        {"bid": NPL_DISPUTED[1], "source": "npl-pdf", "raw": "28/12/2026 18:00:00", "zone": "IST"},
        {"bid": NPL_CONTROLS[0], "source": "npl-list", "raw": "22-12-2026 15:00", "zone": "IST"},
        {"bid": NPL_CONTROLS[0], "source": "npl-pdf", "raw": "22/12/2026 15:00:00", "zone": "IST"},
        {"bid": NPL_CONTROLS[1], "source": "npl-list", "raw": "15-12-2026 11:00", "zone": "IST"},
        {"bid": NPL_CONTROLS[1], "source": "npl-pdf", "raw": "2026-12-15T11:00:00+05:30", "zone": None},
    ]
    if twelve_hour:
        rows[5] = dict(rows[5], raw="22-12-2026 03:00 PM")
    if pdf_first:
        rows = [r for r in rows if r["source"] == "npl-pdf"] + [r for r in rows if r["source"] == "npl-list"]
    return rows


LOCAL_BID = "GEM/2026/B/9900521"


def local_registers(neighbour=False):
    """B06.22 Synthetic local authorities' own registers; the change adds a neighbour with the same short name."""
    regs = [{"authority": "SYN-ULB-0412", "name": "Rampur Municipal Council (synthetic)", "short": "RMC",
             "codes": [{"code": "ULB-0412", "from": "2021-04-01", "to": None}],
             "office": "Executive Officer, Rampur Municipal Council",
             "entries": [{"bid": LOCAL_BID, "date": "2026-12-03"}, {"bid": "GEM/2026/B/9900520", "date": "2026-11-20"}]},
            {"authority": "SYN-DB-0090", "name": "Synthetic District Board", "short": "SDB",
             "codes": [{"code": "DB-0090", "from": "2019-04-01", "to": None}], "office": "Secretary, District Board",
             "entries": [{"bid": "GEM/2026/B/9900530", "date": "2026-12-01"}]}]
    if neighbour:
        regs.append({"authority": "SYN-ULB-0413", "name": "Ramgarh Municipal Council (synthetic)", "short": "RMC",
                     "codes": [{"code": "ULB-0413", "from": "2021-04-01", "to": None}],
                     "office": "Executive Officer, Ramgarh Municipal Council",
                     "entries": [{"bid": "GEM/2026/B/9900522", "date": "2026-12-02"}]})
    return regs


LOCAL_NOTICES = [{"id": "N-RMC", "bid": LOCAL_BID, "short": "RMC", "on": "2026-12-03",
                  "office": "Executive Officer, Rampur Municipal Council"},
                 {"id": "N-SDB", "bid": "GEM/2026/B/9900530", "short": "SDB", "on": "2026-12-01",
                  "office": "Secretary, District Board"}]
PINS = {"edition": "SYN-PIN-2026", "map": {"800001": "Patna", "854301": "Purnia", "823001": "Gaya"}}


def geo_bid(split=False):
    """B06.23 The state bid with both lines delivered in the office district; the change sends line I-2 elsewhere."""
    bid = state_bid()
    bid["deliveries"][1]["pin"] = "854301" if split else "800001"
    return bid


GEM_CATEGORIES = ["Laboratory Chemicals", "Office Furniture", "Manpower Outsourcing Services"]
SCOPE_ROUTES = ["gem-bid-search", "gem-ra-search"]
SCOPE_CHECKS = [
    {"category": "Laboratory Chemicals", "route": "gem-bid-search", "at": "2026-12-08", "result": "ok"},
    {"category": "Laboratory Chemicals", "route": "gem-ra-search", "at": "2026-12-08", "result": "ok"},
    {"category": "Office Furniture", "route": "gem-bid-search", "at": "2026-12-08", "result": "ok"},
    {"category": "Manpower Outsourcing Services", "route": "gem-bid-search", "at": "2026-12-08", "result": "blocked",
     "reason": "login-required"},
    {"category": "Manpower Outsourcing Services", "route": "gem-ra-search", "at": "2026-12-08", "result": "absent",
     "reason": "route-lists-no-such-category"},
]
BUYER_EXAMPLES = [{"category": "Office Furniture", "doc": "SYN-BUYER-DOC-201"},
                  {"category": "Manpower Outsourcing Services", "doc": "SYN-BUYER-DOC-202"}]


def filter_disabled():
    """B06.25 change: the Office Furniture filter is disabled on the bid search at the next check."""
    return {"category": "Office Furniture", "route": "gem-bid-search", "at": "2026-12-12", "result": "blocked",
            "reason": "category-filter-disabled"}
