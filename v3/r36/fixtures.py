"""R36 synthetic fixtures: replica tenders, routes, captures, corrections and orders (not observations)."""
import copy

from v3.r36.core import sha

SYNTHETIC = True
BASE = "https://portal.invalid/synthetic/"
BUYER = "https://buyer.invalid/synthetic/"
# Publisher calendar rules: day-first numerals, Indian Standard Time, cited from a synthetic help page.
RULES = {"day_first": True, "synthetic": True,
         "zone": {"name": "Asia/Kolkata", "evidence": {"kind": "official", "observed_at": "2026-12-01T10:00:00Z",
                                                       "source": "synthetic publisher calendar note"}}}


def tenders():
    """R36 Four synthetic tenders: two departments share short reference NIT-46 in 2026-27."""
    lots = {f"P{n}": {"closing": "2026-12-15T11:30:00Z", "security": 250000} for n in (1, 2, 3, 4)}
    return [
        {"id": "TND-1", "authority": "AUTH-RD", "tender_no": "RD/NIT-46/2026-27", "short": "NIT-46",
         "year": "2026-27", "division": "North", "lots": copy.deepcopy(lots), "corrections": []},
        {"id": "TND-2", "authority": "AUTH-WR", "tender_no": "WR/NIT-11/2026-27", "short": "NIT-11",
         "year": "2026-27", "division": "Central", "lots": {"P1": dict(lots["P1"])}, "corrections": []},
        {"id": "TND-3", "authority": "AUTH-BD", "tender_no": "BD/NIT-46/2026-27", "short": "NIT-46",
         "year": "2026-27", "division": "East", "lots": {"P1": dict(lots["P1"]), "P3": dict(lots["P3"])},
         "corrections": []},
        {"id": "TND-4", "authority": "AUTH-RD", "tender_no": "RD/NIT-46/2025-26", "short": "NIT-46",
         "year": "2025-26", "division": "North", "lots": {"P1": dict(lots["P1"])}, "corrections": []},
    ]


# ---- group 1: change channels -------------------------------------------------------------------
def rfp():
    """R36.01 Synthetic RFP clauses naming the issuer and route for each change type."""
    return {"tender": "TND-1", "clauses": [
        {"clause": "4.1", "change_type": "corrigendum", "issuer": "AUTH-RD", "route": "R-EPROC"},
        {"clause": "4.2", "change_type": "extension", "issuer": "AUTH-RD", "route": "R-EPROC"},
        {"clause": "4.3", "change_type": "cancellation", "issuer": "AUTH-RD", "route": "R-BOARD"}]}


def routes():
    return {"R-EPROC": {"kind": "portal", "url": BASE + "corrigenda"},
            "R-BOARD": {"kind": "notice_board", "url": BASE + "board"},
            "R-BUYER": {"kind": "buyer_copy", "copy_of": "R-EPROC", "url": BUYER + "tenders"},
            "R-NEWS": {"kind": "buyer_copy", "copy_of": "R-BOARD", "url": BUYER + "news"}}


def detail(tender="TND-1", closing="21 December 2026 15:00", permitted=True):
    return {"tender": tender, "url": BASE + f"detail/{tender}", "closing": closing, "permitted": permitted}


def verified_closing():
    return {"TND-1": {"value": "2026-12-21T09:30:00Z", "precision": "minute"},
            "TND-2": {"value": "2026-12-18T11:30:00Z", "precision": "minute"}}


def channel_events(minutes_condition=False):
    """R36.04 One event per channel; only the minutes event varies."""
    rows = [{"kind": "attendance", "text": "Six bidders present"},
            {"kind": "question", "tender": "TND-1", "clause": "7.2", "text": "Is the bank guarantee format fixed?"}]
    if minutes_condition:
        rows.append({"kind": "revised_condition", "tender": "TND-1", "clause": "7.2",
                     "text": "Bank guarantee validity revised to 120 days"})
    return [
        {"id": "EV-MIN-1", "channel": "minutes", "meeting": "PB-1", "rows": rows},
        {"id": "EV-BUL-1", "channel": "bulletin", "entries": [
            {"tenders": ["TND-2"], "clause": "3.1", "text": "Site visit date revised"}]},
        {"id": "EV-CLR-1", "channel": "clarification", "replies": [
            {"tender": "TND-1", "clause": "5", "changes_terms": False, "text": "Refer to clause 5 as issued"}]},
        {"id": "EV-ALR-1", "channel": "portal_alert", "tender": "TND-3", "clause": "2.4", "text": "Corrigendum 1 posted"},
        {"id": "EV-REP-1", "channel": "replacement_file", "tender": "TND-2", "file": "BOQ-2", "replaces": "BOQ-1"},
    ]


def expected_routes():
    return [{"tender": "TND-1", "route": "R-LIST", "purpose": "invitation"},
            {"tender": "TND-1", "route": "R-EPROC", "purpose": "correction"},
            {"tender": "TND-2", "route": "R-LIST", "purpose": "invitation"},
            {"tender": "TND-2", "route": "R-WRCORR", "purpose": "correction"}]


def access(**overrides):
    return {"R-LIST": "allow", "R-EPROC": "allow", "R-WRCORR": "allow", **overrides}


def observations():
    return [{"tender": t, "route": r, "result": "ok"} for t, r in
            [("TND-1", "R-LIST"), ("TND-1", "R-EPROC"), ("TND-2", "R-LIST"), ("TND-2", "R-WRCORR")]]


# ---- group 2: change detection -------------------------------------------------------------------
def capture(tender="TND-1", banner="banner-monsoon.jpg", closing="21 December 2026", emd="250000",
            rendered_at="2026-12-14T10:00:00Z"):
    """R36.06 A parsed detail capture: decoration under 'page', business fields under 'fields'."""
    return {"tender": tender, "url": BASE + f"detail/{tender}",
            "page": {"banner": banner, "nav": ["Home", "Tenders", "Archive"], "rendered_at": rendered_at,
                     "visitor_count": 10432},
            "fields": {"tender": tender, "authority": "AUTH-RD", "title": "Feeder bay extension",
                       "closing": closing, "emd": emd, "lots": ["P1", "P2", "P3", "P4"]}}


def notice(closing="21 December 2026 15:00", opening="22 December 2026 11:00"):
    return {"tender": "TND-1", "title": "Feeder  bay extension", "closing": closing, "opening": opening,
            "issued": "10 December 2026"}


def schedule(quantity="120"):
    return ("item,description,unit,quantity\n1,Earthing strip,m," + quantity + "\n2,Bus post insulator,no,36\n").encode()


DRAWING = b"%DRAWING synthetic single line diagram rev A\n"


# ---- group 4: revision order ---------------------------------------------------------------------
def amendments():
    """R36.20 Issuer-numbered amendments of TND-1 with supersession links and clause patches."""
    return [
        {"id": "AM-1", "tender": "TND-1", "seq": 1, "issued": "10 December 2026", "supersedes": None,
         "verified": True, "patch": {"closing": "15 December 2026 15:00", "security": "250000"}},
        {"id": "AM-2", "tender": "TND-1", "seq": 2, "issued": "12 December 2026", "supersedes": "AM-1",
         "verified": True, "patch": {"closing": "21 December 2026 15:00"}},
        {"id": "AM-3", "tender": "TND-1", "seq": 3, "issued": "13 December 2026", "supersedes": "AM-2",
         "verified": True, "patch": {"security": "300000"}},
        {"id": "AM-X", "tender": "TND-1", "seq": 4, "issued": "13 December 2026", "supersedes": "AM-3",
         "verified": False, "patch": {"closing": "01 January 2027 15:00"}},
    ]


# ---- group 5: change evidence ---------------------------------------------------------------------
def orders():
    return [{"id": "ORD-RD-118", "authority": "AUTH-RD", "tender": "TND-1", "ref": "ORD/2026/118",
             "locator": BASE + "orders/rd-118.pdf#page=1"},
            {"id": "ORD-RD-131", "authority": "AUTH-RD", "tender": "TND-4", "ref": "ORD/2026/131",
             "locator": BASE + "orders/rd-131.pdf#page=1"},
            {"id": "ORD-WR-022", "authority": "AUTH-WR", "tender": "TND-2", "ref": "ORD/2026/022",
             "locator": BASE + "orders/wr-022.pdf#page=2"}]


# Synthetic replica of the shape of a signed extension order; NOT the BSPTCL notice 46 order itself.
BSPTCL_46_REPLICA = (
    "SYNTHETIC REPLICA - not an official document and not an observation\n"
    "Issuer: BSPTCL (replica label)\n"
    "Reference: Notice No. 46 (replica)\n"
    "Corrigendum: the last date of online bid submission is extended up to 21.12.2026.\n"
    "Other terms remain unchanged.\n").encode()
BSPTCL_46_PIN = sha(BSPTCL_46_REPLICA)
