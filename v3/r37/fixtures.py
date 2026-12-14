"""R37 synthetic fixtures: replica references are labelled synthetic and URLs use .invalid hosts."""
from decimal import Decimal as D

from v3.r37.core import sha
from v3.r37.files import file_bytes

SYNTHETIC = True
BASE = "https://issuer.invalid/"
BSPTCL = "https://bsptcl.invalid/"


def cite(order, locator, issuer="AUTH-PW"):
    return {"issuer": issuer, "order": order, "locator": locator}


def founded_calendar(cal, tender="TND-1", lot="P1"):
    """R37 Original NIT schedule for one lot (synthetic)."""
    rows = [("submission", "21 December 2026 15:00", "NIT p2 item 4"),
            ("pre_bid", "10 December 2026 11:00", "NIT p2 item 2"),
            ("technical_opening", "21 December 2026 16:00", "NIT p2 item 5"),
            ("emd_intimation", "19 December 2026 17:00", "NIT p2 item 3")]
    for kind, raw, loc in rows:
        cal.found(tender, lot, kind, raw, "NIT", cite("NIT", loc))
    return cal


def signed(seq, value, rid=None, source="issuer_order"):
    return {"id": rid or f"COR-{seq}", "seq": seq, "value": value, "signed": True, "source": source}


def bsptcl_rows():
    """R37.05 Synthetic replica of a BSPTCL late-change order schedule (not an observed document)."""
    return [{"label": "Last date & time of online bid submission", "value": "21 December 2026 15:00",
             "locator": "Order p1 item 3", "source": "order"},
            {"label": "Last date of EMD intimation", "value": "22 December 2026 15:00",
             "locator": "Order p1 item 4", "source": "order"},
            {"label": "Technical bid opening", "value": "23 December 2026 15:30",
             "locator": "Order p1 item 5", "source": "order"},
            {"label": "Listed on", "value": "12 December 2026 12:00", "locator": "listing", "source": "listing"}]


def bsptcl_listing():
    return {"listed_at": "2026-12-12T06:30:00Z", "url": BSPTCL + "tenders/list"}


def tender(tid="TND-7", wide="2026-12-10T09:30:00Z", lots=("L1", "L2", "L3"), cancelled=("L4",)):
    """R37 Synthetic multi-lot tender with one tender-wide cutoff that applies to every active lot."""
    info = {lot: {"status": "active"} for lot in lots} | {lot: {"status": "cancelled"} for lot in cancelled}
    return {"id": tid, "lots": info, "cutoff": {"value": wide, "lots": list(lots)}}


def gem_claims(listing="2026-12-21T09:30:00Z"):
    """R37.10 Two cited GeM time claims for one synthetic bid (replica-style number, not observed)."""
    return [{"value": "2026-12-21T09:30:00Z", "source": "gem_bid_document", "locator": "Bid document p1 'Bid End Date/Time'"},
            {"value": listing, "source": "gem_listing", "locator": "Bid listing row 'Bid End Date'"}]


def boq(rate2="410.00", qty1="120", rate1="250.00"):
    """R37 Synthetic BOQ stand-in: two rate sheets, a summary sheet and one cover page."""
    return {"filename": "BOQ_Package3.xlsx",
            "pages": ["Package 3 bill of quantities (synthetic)"],
            "sheets": {"Rates-1": {"B2": "Earthwork", "C2": qty1, "D2": rate1},
                       "Rates-2": {"B2": "PCC M15", "C2": "45", "D2": rate2, "E2": "5"},
                       "Summary": {"A1": "Totals carried from rate sheets"}}}


def upload(doc, digest_override=None):
    data = file_bytes(doc)
    return {"filename": doc["filename"], "bytes": data, "sha256": digest_override or sha(data)}


def dependencies():
    """R37.13 Derived amounts and the locators they read (freight is a percentage of the PCC rate)."""
    return {"item_1_amount": ["Rates-1!C2", "Rates-1!D2"], "item_2_amount": ["Rates-2!C2", "Rates-2!D2"],
            "item_2_freight": ["Rates-2!D2", "Rates-2!E2"],
            "total": ["item_1_amount", "item_2_amount", "item_2_freight"], "work_name": ["page:1"]}


def _cell(doc, sheet, c):
    return D(doc["sheets"][sheet][c])


def formulas():
    """R37.13 Derived-field formulas over the synthetic BOQ cells."""
    cell = _cell
    return {"item_1_amount": lambda d, v: str(cell(d, "Rates-1", "C2") * cell(d, "Rates-1", "D2")),
            "item_2_amount": lambda d, v: str(cell(d, "Rates-2", "C2") * cell(d, "Rates-2", "D2")),
            "item_2_freight": lambda d, v: str(cell(d, "Rates-2", "D2") * cell(d, "Rates-2", "E2") / 100),
            "total": lambda d, v: str(D(v["item_1_amount"]) + D(v["item_2_amount"]) + D(v["item_2_freight"])),
            "work_name": lambda d, v: d["pages"][0]}


def experience():
    """R37.16 Synthetic OR group of three experience alternatives under clause 4.2."""
    return {"clause": "4.2", "op": "OR", "branches": {
        "a": {"works": 1, "min_share_pct": 80, "citation": "ITB 4.2(a)"},
        "b": {"works": 2, "min_share_pct": 50, "citation": "ITB 4.2(b)"},
        "c": {"works": 3, "min_share_pct": 40, "citation": "ITB 4.2(c)"}}}


TURNOVER = "Average annual turnover of last 3 FY >= INR 2.5 crore"
NET_WORTH = "Net worth at end of last FY >= INR 1 crore"


def terms():
    return {"terms": {"bid_validity_days": {"value": 90, "source": "ITB 18.1"},
                      "completion_months": {"value": 12, "source": "ITB 1.2"}}, "notes": []}


def grants():
    return {"G-ITB-8": {"issuer": "AUTH-PW", "terms": ["bid_validity_days", "completion_months", "turnover"],
                        "citation": "ITB 8.2 power to amend by addendum (synthetic)"}}


def answer(**change):
    base = {"id": "PBQ-7", "issuer": "AUTH-PW", "term": "bid_validity_days", "value": 120, "claims_binding": True,
            "text": "Bid validity is revised to 120 days.",
            "authority": {"grant": "G-ITB-8", "citation": "Addendum 2 clause 1 under ITB 8.2"}}
    base.update(change)
    return base


CLAUSES = {"4.2": "Two similar works each at least 50% of the estimate", "4.3": TURNOVER, "5.1": "EMD INR 4,64,000"}
DEPENDS = {"experience": ["4.2"], "turnover": ["4.3"], "emd": ["5.1"]}
RENDER = {"experience": lambda t: t, "turnover": lambda t: t, "emd": lambda t: t}


def rev(rid, seq, deadline, tender="TND-1", lot="P2"):
    """R37 One synthetic issuer revision (issuer-local minute deadline, .invalid citation)."""
    return {"id": rid, "tender": tender, "lot": lot, "seq": seq, "deadline": deadline,
            "citation": f"{BASE}{tender.lower()}/{rid}.pdf#page=1"}
