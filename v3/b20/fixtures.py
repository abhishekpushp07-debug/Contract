"""B20 synthetic fixtures modelled on the phase spec's examples; nothing here was observed on a real site."""
import json
from copy import deepcopy
from pathlib import Path

from v3.b20.common import SYNTHETIC, sha  # noqa: F401  (every fixture in this module is synthetic)

ROOT = Path(__file__).resolve().parents[2]

# ---------------------------------------------------------------- group 1: Bihar
BR_WINDOW = {"id": "BR-W1", "start": "2026-12-07", "end": "2026-12-11"}


def _probe(op, item, at, outcome="ok", window="BR-W1"):
    art = {"sha256": sha(f"eproc2-synthetic:{op}:{item}"), "captured_on": at[:10]} if outcome == "ok" else None
    return {"op": op, "item": item, "at": at, "outcome": outcome, "window": window, "artifact": art}


def eproc2_probes(deny_amendment=None):
    """A list, one detail, one file and two amendment probes; no cancellation or archive probe in BR-W1."""
    probes = [
        _probe("list", "department=BSPTCL;page=1", "2026-12-08T10:05"),
        _probe("detail", "2026_BSPTCL_0046_1", "2026-12-08T10:12"),
        _probe("files", "2026_BSPTCL_0046_1/NIT.pdf", "2026-12-08T10:14"),
        _probe("amendments", "AMD-01", "2026-12-08T10:20"),
        _probe("amendments", "AMD-02", "2026-12-08T10:22"),
        _probe("cancellations", "2026_BSPTCL_0035_1", "2026-11-28T09:00", window="BR-W0"),
    ]
    if deny_amendment:
        probes = [_probe(p["op"], p["item"], p["at"], "denied") if p["item"] == deny_amendment else p for p in probes]
    return probes


def list_only_probes():
    return [p for p in eproc2_probes() if p["op"] == "list"]


BSPTCL_INVITATIONS = [
    {"issuer": "BSPTCL", "year": "2026-27", "nit": "46", "deadline": "2026-12-10T15:00"},
    {"issuer": "BSPTCL", "year": "2026-27", "nit": "35", "deadline": "2026-11-20T15:00"},
    {"issuer": "BSPTCL", "year": "2026-27", "nit": "52", "deadline": "2026-12-30T15:00"},
]
GEM_BIDS = ["GEM/2026/B/7987573", "GEM/2026/B/7987574"]


def bsptcl_events(nit46_tag="NIT 46"):
    return [
        {"id": "EV-46-EXT", "kind": "extension", "issuer": "BSPTCL", "cites": {"year": "2026-27", "nit": "46"},
         "listing_tag": nit46_tag, "new_deadline": "2026-12-21T15:00"},
        {"id": "EV-35-CAN", "kind": "cancellation", "issuer": "BSPTCL", "cites": {"year": "2026-27", "nit": "35"},
         "listing_tag": "NIT 35"},
        {"id": "EV-GEM-CAN", "kind": "cancellation", "issuer": "BSPTCL", "cites": {"gem": "GEM / 2026 / B / 7987573"},
         "listing_tag": "GeM bid 7987573"},
    ]


UTILITY_CANDIDATES = [
    {"id": "U-01", "issuer": "BSPTCL", "year": "2026-27", "nit": "46"},
    {"id": "U-02", "issuer": "BSPTCL", "year": "2026-27", "nit": "52"},
    {"id": "U-03", "issuer": "NBPDCL", "year": "2026-27", "nit": "77"},
    {"id": "U-04", "issuer": "SBPDCL", "year": "2026-27", "nit": "9"},
    {"id": "U-05", "gem": "GEM/2026/B/7987573"},
    {"id": "U-06", "gem": "GEM/2026/B/7987574"},
]


def bihar_roster():
    """The 38 Bihar districts from the repository's bundled geography directory."""
    data = json.loads((ROOT / "geo" / "data" / "directory.json").read_text(encoding="utf-8"))
    return sorted(({"key": r["key"], "label": r["label"]} for r in data["regions"]
                   if r.get("kind") == "district" and r.get("parent") == "IN-BR"), key=lambda r: r["key"])


def _slug(label):
    return label.lower().replace(" ", "-")


def district_observations(silent_archive=None):
    obs = []
    for d in bihar_roster():
        s = _slug(d["label"])
        cur = f"https://{s}.br-synth.invalid/notice_category/tenders/"
        arc = cur + "archive/"
        obs.append({"district": d["key"], "kind": "current", "requested": cur, "final": cur, "status": 200,
                    "on": "2026-12-09", "sha": sha("current:" + s)})
        if d["label"] == silent_archive:
            obs.append({"district": d["key"], "kind": "archive", "requested": arc, "final": cur, "status": 200,
                        "on": "2026-12-09", "sha": sha("current:" + s)})
        elif d["label"] == "Sheohar":
            obs.append({"district": d["key"], "kind": "archive", "requested": arc, "final": arc, "status": 404,
                        "on": "2026-12-09", "sha": sha("not-found:" + s)})
        else:
            obs.append({"district": d["key"], "kind": "archive", "requested": arc, "final": arc, "status": 200,
                        "on": "2026-12-10", "sha": sha("archive:" + s)})
    return obs


def agency_registers(clone_into_road=False):
    regs = [
        {"buyer": "BSBCCL", "sector": "building", "invitations": [
            {"year": "2026-27", "ref": "NIT-04/2026-27", "work": "District hospital block (synthetic)"}]},
        {"buyer": "BSPTCL", "sector": "power", "invitations": [
            {"year": "2026-27", "ref": "NIT-46/2026-27", "work": "132 kV CT supply (synthetic)"}]},
        {"buyer": "PHED Bihar", "sector": "water", "invitations": [
            {"year": "2026-27", "ref": "NIT-11/2026-27", "work": "Rural piped water (synthetic)"}]},
        {"buyer": "BSRDCL", "sector": "road", "invitations": [
            {"year": "2026-27", "ref": "NIT-09/2026-27", "work": "State highway widening (synthetic)"}]},
        {"buyer": "RWD Bihar", "sector": "rural", "invitations": [
            {"year": "2026-27", "ref": "NIT-02/2026-27", "work": "Village link road (synthetic)"}]},
        {"buyer": "BMSICL", "sector": "health", "invitations": [
            {"year": "2026-27", "ref": "NIT-31/2026-27", "work": "Health sub-centre (synthetic)"}]},
    ]
    if clone_into_road:
        regs[3]["invitations"].append({"year": "2026-27", "ref": "NIT-04/2026-27",
                                       "work": "Bypass culverts (synthetic)"})
    return regs


ORDERS = [
    {"id": "ORD-BSBCCL-17", "issuer": "BSBCCL",
     "text": "Work order issued with reference to NIT No. NIT-04/2026-27 for the hospital block (synthetic)."},
    {"id": "ORD-BSPTCL-03", "issuer": "BSPTCL", "text": "Purchase order against NIT No. NIT-46/2026-27 (synthetic)."},
    {"id": "ORD-PHED-08", "issuer": "PHED Bihar", "text": "Agreement under Notice No. NIT-11/2026-27 (synthetic)."},
    {"id": "ORD-BSRDCL-21", "issuer": "BSRDCL", "text": "LoA referring to NIT No.: NIT-09/2026-27 (synthetic)."},
    {"id": "ORD-RWD-05", "issuer": "RWD Bihar", "text": "Order citing NIT No NIT-02/2026-27 (synthetic)."},
    {"id": "ORD-BMSICL-12", "issuer": "BMSICL", "text": "Supply order, NIT No. NIT-31/2026-27 (synthetic)."},
]


def pr_adverts(hindi_copy=False):
    ads = [
        {"pr_id": "PR 004512 (BSBCCL) 2026-27", "issuer": "BSBCCL", "lang": "en", "ref": "NIT-04/2026-27"},
        {"pr_id": "PR 004519 (PHED) 2026-27", "issuer": "PHED Bihar", "lang": "en", "ref": "NIT-11/2026-27"},
        {"pr_id": "PR 004519 (PHED) 2026-27", "issuer": "PHED Bihar", "lang": "hi", "ref": "NIT-11/2026-27"},
        {"pr_id": "PR 004530 (RWD) 2026-27", "issuer": "RWD Bihar", "lang": "hi", "ref": "NIT-02/2026-27"},
    ]
    if hindi_copy:
        ads.append(dict(ads[0], lang="hi"))
    return ads


PR_GEM = [{"issuer": "BSPTCL", "id": "GEM/2026/B/7987573"}]
PR_MUNICIPAL = [{"issuer": "Patna Municipal Corporation", "ref": "PMC/ENG/2026/41"}]
PR_SEALED = [{"issuer": "BRLPS", "ref": "BRLPS/PROC/2026/07"}]
EPROC2_LISTED = [
    {"issuer": "BSBCCL", "ref": "NIT-04/2026-27"},
    {"issuer": "RWD Bihar", "ref": "NIT-02/2026-27"},
    {"issuer": "BSPTCL", "ref": "NIT-46/2026-27"},
]


def copy(value):
    return deepcopy(value)


# ---------------------------------------------------------------- group 2: Uttar Pradesh
UP_REGISTER = [
    {"division_id": "UP-PWD-LKO-PD", "name": "Executive Engineer Provincial Division Lucknow"},
    {"division_id": "UP-PWD-LKO-CD2", "name": "Executive Engineer Construction Division 2 Lucknow"},
    {"division_id": "UP-PWD-SPR-PD", "name": "Executive Engineer Provincial Division Sitapur"},
]
_CHAIN = "Public Works Department||Chief Engineer Lucknow Zone||Superintending Engineer 2nd Circle Lucknow||"


def up_tenders(adjacent=False):
    return [
        {"id": "2026_UPPWD_871234_1", "org_chain": _CHAIN + ("Executive Engineer Construction Division 2 Lucknow"
                                                             if adjacent else
                                                             "Executive Engineer Provincial Division Lucknow")},
        {"id": "2026_UPPWD_871240_1", "org_chain": "Public Works Department||Chief Engineer Lucknow Zone||"
                                                   "Executive Engineer Provincial Division Sitapur"},
    ]


UP_NOTICES = [
    {"tender_id": "2026_UPPWD_871234_1", "date": "2026-12-02",
     "signature": "Executive Engineer, Provincial Division, PWD, Lucknow"},
    {"tender_id": "2026_UPPWD_871240_1", "date": "2026-12-03",
     "signature": "Executive Engineer, Provincial Division, P.W.D., Sitapur"},
]

PWD_PAGES = [
    {"page": 1, "lines": [
        "e-Tender Notice No. 1245/12M/2026-27 (synthetic)",
        "Name of work: Strengthening of Lucknow-Sitapur road from km 12.000 to km 18.500",
        "Estimated cost: ₹ 2.45 crore",
        "Earnest money: ₹ 4.90 lakh"]},
    {"page": 2, "lines": ["Terms as per standard bid document.", "(Signed)", "Executive Engineer",
                          "Provincial Division, PWD, Lucknow"]},
]


def pwd_portal(estimate="24500000"):
    return {"division": "Provincial Division, PWD, Lucknow", "from_km": "12.000", "to_km": "18.500",
            "estimate_rupees": estimate}


WATER_BODIES = {
    "UP Jal Nigam (Urban)": ["jal nigam urban", "u p jal nigam", "up jal nigam"],
    "Nagar Nigam Agra": ["nagar nigam agra"],
    "UP Jal Nigam (Rural)": ["jal nigam rural"],
    "Gram Panchayat Babina": ["gram panchayat babina"],
}


def water_notices(jal_nigam_in_scheme_only=False):
    agra = {"id": "UPW-AGRA-01",
            "signature": "Executive Engineer, Construction Division, U.P. Jal Nigam (Urban), Agra",
            "bid_recipient": "Bids shall be received by the Executive Engineer, Construction Division, "
                             "U.P. Jal Nigam (Urban), Agra",
            "scheme": "Water supply reorganisation for Nagar Nigam Agra under AMRUT 2.0 (synthetic)"}
    if jal_nigam_in_scheme_only:
        agra = {"id": "UPW-AGRA-01", "signature": "Nagar Ayukt, Nagar Nigam Agra",
                "bid_recipient": "Bids shall be received in the office of Nagar Ayukt, Nagar Nigam Agra",
                "scheme": "Water supply reorganisation for Nagar Nigam Agra designed by U.P. Jal Nigam (synthetic)"}
    jhansi = {"id": "UPW-JHS-02", "signature": "Executive Engineer, Jal Nigam (Rural), Jhansi",
              "bid_recipient": "Bids to Executive Engineer, Jal Nigam (Rural), Jhansi",
              "scheme": "Har Ghar Jal piped supply for Gram Panchayat Babina (synthetic)"}
    return [agra, jhansi]


def up_registers(drop_municipal_copy=False):
    municipal = [{"ref": "LDA/EE-3/2026-27/118", "office": "Executive Engineer Zone 3 LDA"},
                 {"ref": "LMC/ENG/2026/77", "office": "Chief Engineer Nagar Nigam Lucknow"}]
    if drop_municipal_copy:
        municipal = municipal[1:]
    return {
        "authority": {"dated": "2026-12-05", "rows": [
            {"ref": "LDA/EE-3/2026-27/118", "office": "Executive Engineer Zone 3 LDA"},
            {"ref": "LDA/EE-5/2026-27/121", "office": "Executive Engineer Zone 5 LDA"}]},
        "municipal": {"dated": "2026-12-05", "rows": municipal},
    }


UP_STATE_REGISTER = {"dated": "2026-12-05", "rows": [
    {"ref": "LDA/EE-3/2026-27/118", "office": "Executive Engineer Zone 3 LDA"},
    {"ref": "LMC/ENG/2026/77", "office": "Chief Engineer Nagar Nigam Lucknow"}]}

UP_TENDERS_SAME_REF = [
    {"id": "UPC-T1", "division": "D-114", "year": "2026-27", "ref": "07/EE/2026-27",
     "dates": {"submission_end": "2026-12-15T15:00", "opening": "2026-12-16T11:00"}},
    {"id": "UPC-T2", "division": "D-115", "year": "2026-27", "ref": "07/EE/2026-27",
     "dates": {"submission_end": "2026-12-15T15:00", "opening": "2026-12-16T11:00"}},
    {"id": "UPC-T3", "division": "D-114", "year": "2026-27", "ref": "08/EE/2026-27",
     "dates": {"submission_end": "2026-12-18T15:00", "opening": "2026-12-19T11:00"}},
]


def up_correction(division="D-114"):
    return {"id": "CORR-07-1", "division": division, "year": "2026-27", "original_ref": "07 / EE / 2026-27",
            "field": "submission_end", "new": "2026-12-22T15:00"}


# ---------------------------------------------------------------- group 3: Madhya Pradesh
MP_WINDOW = {"id": "MP-W1", "start": "2026-12-07", "end": "2026-12-11"}
MP_SAMPLE = ["MP-MPRDC", "MP-PHED", "MP-PWD", "MP-RES", "MP-UADD", "MP-WRD"]


def mp_queries(drop=None):
    rows = [
        {"dept": "MP-MPRDC", "window": "MP-W1", "at": "2026-12-08T10:00", "outcome": "listing", "rows": 6},
        {"dept": "MP-PHED", "window": "MP-W1", "at": "2026-12-08T10:10", "outcome": "listing", "rows": 14},
        {"dept": "MP-PWD", "window": "MP-W1", "at": "2026-12-08T10:20", "outcome": "listing", "rows": 31},
        {"dept": "MP-RES", "window": "MP-W1", "at": "2026-12-08T10:30", "outcome": "access-failure",
         "error": "HTTP 503"},
        {"dept": "MP-UADD", "window": "MP-W1", "at": "2026-12-09T09:40", "outcome": "empty", "rows": 0},
        {"dept": "MP-WRD", "window": "MP-W1", "at": "2026-12-09T09:50", "outcome": "listing", "rows": 9},
        {"dept": "MP-PWD", "window": "MP-W0", "at": "2026-11-20T10:00", "outcome": "listing", "rows": 40},
    ]
    return [r for r in rows if r["dept"] != drop]


def mp_directory(extra=None):
    rows = [{"dept": "MP-PWD", "listed_on": "2019-04-01"}, {"dept": "MP-PHED", "listed_on": "2019-04-01"}]
    if extra:
        rows.append({"dept": extra, "listed_on": "2018-07-15"})
    return rows


def mp_packages(title_end=True):
    return [
        {"package": "MP-RD-PKG-07", "schedule_chainage": "Ch. 12+400 to Ch. 18+050",
         "title": "Improvement of Bhopal-Raisen road from Ch. 12+400 " + ("to Ch. 18+050" if title_end else "onward")},
        {"package": "MP-RD-PKG-08", "schedule_chainage": "0+000 to 7+250",
         "title": "Widening of Sehore bypass Ch. 0+000 to 7+250"},
    ]


MP_BODIES = {"PHED Division Sehore": ["phed division sehore"], "RES Division Vidisha": ["res division vidisha"],
             "Gram Jal evam Swachhata Samiti Khajuri": ["gram jal evam swachhata samiti khajuri"]}


def mp_rural(committee_first=False):
    heading = "Piped water supply scheme, village Khajuri - Gram Jal evam Swachhata Samiti Khajuri"
    if committee_first:
        heading = "Gram Jal evam Swachhata Samiti Khajuri - piped water supply scheme, village Khajuri"
    return [
        {"id": "MPW-01", "heading": heading,
         "signing_clause": "Sd/- Executive Engineer, PHED Division Sehore, for and on behalf of the Governor of MP"},
        {"id": "MPW-02", "heading": "Village pond works - Village Water and Sanitation Committee Basoda",
         "signing_clause": "Executive Engineer, RES Division Vidisha"},
    ]


def mp_notices(raisen_serial="09/2026-27"):
    return [
        {"district": "MP-SEHORE", "body": "MP-PWD", "department": "Public Works Department (B&R)",
         "serial": "05/2026-27", "title": "Repair of tehsil office building (synthetic)", "host": "mp-state"},
        {"district": "MP-SEHORE", "body": "MP-PWD", "department": "Public Works Department (B&R)",
         "serial": "05/2026-27", "title": "Repair of tehsil office building (synthetic)", "host": "district-site"},
        {"district": "MP-RAISEN", "body": "MP-PWD", "department": "Public Works Department (B&R)",
         "serial": raisen_serial, "title": "Boundary wall of rest house (synthetic)", "host": "mp-state"},
    ]


MP_SCHEDULE = {"Bid submission end": "18-12-2026 17:30", "Technical bid opening": "19-12-2026 11:00",
               "Document download end": "18-12-2026 17:00"}


def mp_amendment(opening="19-12-2026 11:00"):
    return {"id": "MP-AMD-1", "cells": {"technical bid opening": opening}}


# ---------------------------------------------------------------- group 4: Chhattisgarh
LOGIN_HTML = ('<html><body><form action="/login" method="post"><input name="user" type="text">'
              '<input name="pass" type="password"><button>Login</button></form></body></html>')
LISTING_HTML = ('<html><body><table><tr><th>Tender ID</th><th>Title</th><th>Closing</th></tr>'
                '<tr><td>CG-T-311</td><td>Road repair (synthetic)</td><td>2026-12-20</td></tr></table></body></html>')


def _xlsx_bytes():
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in (("[Content_Types].xml", "<Types/>"), ("xl/workbook.xml", "<workbook/>")):
            z.writestr(zipfile.ZipInfo(name, date_time=(2026, 12, 8, 10, 0, 0)), text)
    return buf.getvalue()


def cg_pages():
    host = "https://eproc.cg-synth.invalid"
    return [
        {"requested": "https://cg-synth.invalid/", "final": host + "/login", "body": LOGIN_HTML.encode()},
        {"requested": host + "/tenders/active", "final": host + "/login?next=/tenders/active",
         "body": LOGIN_HTML.encode()},
    ]


def cg_files(xlsx_login=False):
    host = "https://eproc.cg-synth.invalid"
    return [
        {"url": host + "/docs/NIT-311.pdf", "status": 200, "body": b"%PDF-1.7\n% synthetic\n"},
        {"url": host + "/docs/BOQ-311.xlsx", "status": 200,
         "body": LOGIN_HTML.encode() if xlsx_login else _xlsx_bytes()},
    ]


def cg_packages(portal_value="₹ 3,45,67,890"):
    return [
        {"schedule": {"division": "Executive Engineer, PWD (B/R) Division No. 1, Raipur",
                      "package": "CG-PWD-RPR-2026-14", "value": "₹ 3,45,67,890", "page": 3},
         "summary": {"division": "PWD Division No. 1 Raipur", "package": "CG-PWD-RPR-2026-14",
                     "value": portal_value}},
        {"schedule": {"division": "Executive Engineer, PWD (B/R) Division, Durg", "package": "CG-PWD-DRG-2026-03",
                      "value": "₹ 1,20,00,000", "page": 2},
         "summary": {"division": "PWD Division Durg", "package": "CG-PWD-DRG-2026-03", "value": "₹ 1.20 crore"}},
    ]


def cg_bodies(central_mine=False):
    bodies = [
        {"id": "CG-MINERAL-CORP", "sector": "mineral", "controller": "state:CG", "site_state": "CG",
         "ownership_evidence": {"doc": "state-order-synthetic-01", "dated": "2025-04-01"}},
        {"id": "CG-POWER-GEN", "sector": "electricity", "controller": "state:CG", "site_state": "CG",
         "ownership_evidence": {"doc": "state-order-synthetic-02", "dated": "2025-04-01"}},
        {"id": "CG-POWER-DIST", "sector": "electricity", "controller": "state:CG", "site_state": "CG",
         "ownership_evidence": {"doc": "state-order-synthetic-03", "dated": "2025-04-01"}},
        {"id": "CG-STONE-COOP", "sector": "mineral", "controller": "state:CG", "site_state": "CG",
         "ownership_evidence": None},
    ]
    if central_mine:
        bodies.append({"id": "CENTRAL-COAL-OP", "sector": "mineral", "controller": "central", "site_state": "CG",
                       "site": "Korba coalfield mine office (synthetic)",
                       "ownership_evidence": {"doc": "central-gazette-synthetic-07", "dated": "2024-10-01"}})
    return bodies


CG_OFFICES = {"commissioner municipal corporation bilaspur": "Municipal Corporation Bilaspur",
              "collector bilaspur": "Collector Bilaspur"}


def cg_notices(district_posted="2026-12-01"):
    muni = {"ref": "NPNB/PWD/2026/112", "signing_office": "Commissioner, Municipal Corporation Bilaspur"}
    return [
        dict(muni, host="municipal-site", posted="2026-12-01"),
        dict(muni, host="municipal-site", posted="2026-12-01"),
        dict(muni, host="district-site", posted=district_posted),
        {"ref": "COL/BSP/2026/45", "signing_office": "Collector, Bilaspur", "host": "district-site",
         "posted": "2026-12-02"},
    ]


CG_BUYER_BOARD = [
    {"id": "CGBUYER/AMD/2026/01", "invitation": "CG-T-311", "date": "2026-12-04"},
    {"id": "CGBUYER/AMD/2026/02", "invitation": "CG-T-317", "date": "2026-12-06"},
    {"id": "CGBUYER/AMD/2026/00", "invitation": "CG-T-290", "date": "2026-11-12"},
]


def cg_state_changes(suppress=None):
    rows = [{"id": "CGBUYER/AMD/2026/01", "invitation": "CG-T-311", "date": "2026-12-04"},
            {"id": "CGBUYER/AMD/2026/02", "invitation": "CG-T-317", "date": "2026-12-06"}]
    return [r for r in rows if r["id"] != suppress]


CG_STATE_INVITATIONS = ["CG-T-311", "CG-T-317", "CG-T-290"]

CG_TENDERS = [
    {"id": "CG-TN-01", "issuer": "CG-POWER-GEN", "worksite_state": "CG"},
    {"id": "CG-TN-02", "issuer": "CENTRAL-COAL-OP", "worksite_state": "CG"},
]


# ---------------------------------------------------------------- group 5: regional checks
def hindi_records(changed=False):
    first = {"id": "HI-01", "hindi": {"ref": "निविदा सं. १२/२०२६-२७", "amount": "₹ २ लाख"},
             "official": {"ref": "NIT No. 12/2026-27", "amount": "₹ 2,00,000"}}
    if changed:
        first = {"id": "HI-01", "hindi": {"ref": "निविदा सं. ००७/२०२६-२७", "amount": "₹ १.२५ लाख"},
                 "official": {"ref": "NIT No. 007/2026-27", "amount": "₹ 1,25,000"}}
    return [first, {"id": "HI-02", "hindi": {"ref": "निविदा सं. ०३१/२०२६-२७", "amount": "₹ ४,५०,०००"},
                    "official": {"ref": "NIT No. 031/2026-27", "amount": "₹ 4.50 lakh"}}]


def coverage_sample():
    rows = []
    plan = {("BR", "works"): 4, ("BR", "supply"): 3, ("UP", "works"): 4, ("UP", "supply"): 4,
            ("MP", "works"): 3, ("MP", "supply"): 2, ("CG", "works"): 3, ("CG", "supply"): 2}
    for (state, kind), n in plan.items():
        for i in range(1, n + 1):
            rows.append({"id": f"{state}-{kind[0].upper()}{i}", "state": state, "type": kind,
                         "weight": "1.5" if i == 1 else "1"})
    return rows


def coverage_matches(drop_up_supply=False):
    ids = {"BR-W1", "BR-W2", "BR-W3", "BR-S1", "BR-S2", "UP-W1", "UP-W2", "UP-W3", "UP-S1", "UP-S2", "UP-S3",
           "MP-W1", "MP-W2", "MP-S1", "CG-W1", "CG-W2", "CG-W3", "CG-S2"}
    return {i for i in ids if not (drop_up_supply and i.startswith("UP-S"))}


LOCAL_SAMPLE = {"selected_at": "2026-12-07T09:00", "keys": [
    {"district": "Muzaffarpur", "issuer": "DRDA Muzaffarpur", "ref": "12/2026-27", "dated": "2026-12-03",
     "title": "Construction of community hall (synthetic)"},
    {"district": "Samastipur", "issuer": "Collectorate Samastipur", "ref": "NZT/45/2026", "dated": "2026-12-04",
     "title": "Hiring of vehicles (synthetic)"},
    {"district": "Madhubani", "issuer": "DRDA Madhubani", "ref": "08/2026-27", "dated": "2026-12-05",
     "title": "Pond renovation (synthetic)"},
]}


def local_feed(hide=None):
    rows = [
        {"issuer": "DRDA Muzaffarpur", "ref": "12/2026-27", "title": "Construction of community hall (synthetic)"},
        {"issuer": "Collectorate Samastipur", "ref": "NZT/45/2026", "title": "Hiring of vehicles (synthetic)"},
        {"issuer": "DRDA Madhubani", "ref": "08/2026-27", "title": "Pond renovation (synthetic)"},
        {"issuer": "DRDA Muzaffarpur", "ref": "19/2026-27", "title": "Construction of community hall (synthetic)"},
    ]
    return {"read_at": "2026-12-09T10:00", "rows": [r for r in rows if (r["issuer"], r["ref"]) != hide]}


def cross_state_notices(up_serial="87"):
    return [
        {"state": "BR", "buyer": "Building Construction Department", "fy": "2026-27", "serial": "112",
         "title": "Block office building (synthetic)", "host": "br-state"},
        {"state": "BR", "buyer": "Building Construction Department", "fy": "2026-27", "serial": "112",
         "title": "Block office building (synthetic)", "host": "br-district"},
        {"state": "UP", "buyer": "Building Construction Department", "fy": "2026-27", "serial": up_serial,
         "title": "Tehsil record room (synthetic)", "host": "up-state"},
    ]


GAP_DENOMINATORS = {"BR": "40", "CG": "20", "MP": "25", "UP": "50"}


def gap_misses(double_label=False):
    return [
        {"id": "M-BR-1", "state": "BR", "weight": "2", "primary_channels": ["sealed"]},
        {"id": "M-BR-2", "state": "BR", "weight": "1", "primary_channels": ["gem"]},
        {"id": "M-BR-3", "state": "BR", "weight": "1.5", "primary_channels": ["sealed", "pr"] if double_label
         else ["sealed"]},
        {"id": "M-UP-1", "state": "UP", "weight": "3", "primary_channels": ["authority-board"]},
        {"id": "M-UP-2", "state": "UP", "weight": "1", "primary_channels": ["municipal"]},
        {"id": "M-MP-1", "state": "MP", "weight": "2", "primary_channels": ["district-board"]},
        {"id": "M-CG-1", "state": "CG", "weight": "1", "primary_channels": ["buyer-amendment"]},
    ]


GROUP5_EXTRA = {"id": "HI-03", "hindi": {"ref": "निविदा सं. ०४५/२०२६-२७", "amount": "₹ १२.३४५६७ लाख"},
                "official": {"ref": "NIT No. 045/2026-27", "amount": "₹ 12,34,567"}}


def hindi_serial_notices():
    return [
        {"state": "BR", "buyer": "Building Construction Department", "fy": "2026-27", "serial": "००७",
         "title": "Block office building (synthetic)", "host": "br-hindi"},
        {"state": "BR", "buyer": "Building Construction Department", "fy": "2026-27", "serial": "007",
         "title": "Block office building (synthetic)", "host": "br-english"},
        {"state": "BR", "buyer": "Building Construction Department", "fy": "2026-27", "serial": "७",
         "title": "Panchayat bhawan (synthetic)", "host": "br-hindi"},
    ]


# ---------------------------------------------------------------- exit
EPROC2_CHAIN = {"notice": {"id": "2026_BSPTCL_0046_1", "issuer": "BSPTCL", "nit": "46", "year": "2026-27"},
                "change": {"id": "AMD-01", "tender": "2026_BSPTCL_0046_1", "new_deadline": "2026-12-21T15:00"}}


def exit_parts(deny_amendment=None, silent_archive=None):
    regs = up_registers()
    regs["state"] = UP_STATE_REGISTER
    return {
        "bihar": {"roster": bihar_roster(), "observations": district_observations(silent_archive),
                  "window": BR_WINDOW, "probes": eproc2_probes(deny_amendment), "invitations": BSPTCL_INVITATIONS,
                  "gem_bids": GEM_BIDS, "events": bsptcl_events(), "candidates": UTILITY_CANDIDATES,
                  "local_sample": LOCAL_SAMPLE, "local_feed": local_feed(), "chain": EPROC2_CHAIN},
        "up": {"registers": regs},
        "mp": {"inventory": {"sample": MP_SAMPLE, "queries": mp_queries(), "directory": mp_directory(),
                             "window": MP_WINDOW},
               "notices": mp_notices("05/2026-27"), "expected_records": 2},
        "cg": {"route": {"buyer_board": CG_BUYER_BOARD, "state_changes": cg_state_changes(),
                         "state_invitations": CG_STATE_INVITATIONS, "start": "2026-12-01", "end": "2026-12-10"},
               "copies": {"notices": cg_notices("2026-12-03"), "offices": CG_OFFICES}},
    }
