"""R28 synthetic fixtures for contractor filters (no record here was observed at a source)."""
SYNTHETIC = True
TZ = "Asia/Kolkata"


def authorities():
    """R28 Synthetic authority register; national entries reuse public body names only as labels."""
    return [
        {"id": "auth-cpwd", "name": "Central Public Works Department", "level": "national",
         "aliases": ["CPWD"], "synthetic": True},
        {"id": "auth-ir", "name": "Indian Railways", "level": "national", "aliases": ["IR", "Railways"],
         "synthetic": True},
        {"id": "auth-ir-zone", "name": "East Central Railway, Danapur Division, Engineering Department",
         "level": "national", "parent": "auth-ir", "aliases": [], "synthetic": True},
        {"id": "auth-br-bcd", "name": "Building Construction Department, Bihar", "level": "state",
         "state": "Bihar", "aliases": [], "synthetic": True},
        {"id": "auth-br-rcd", "name": "Road Construction Department, Bihar", "level": "state",
         "state": "Bihar", "aliases": [], "synthetic": True},
        {"id": "auth-up-pwd", "name": "Public Works Department, Uttar Pradesh", "level": "state",
         "state": "Uttar Pradesh", "aliases": [], "synthetic": True},
        {"id": "auth-br-med", "name": "Synthetic Bihar Medical Supplies Office", "level": "state",
         "state": "Bihar", "default_class": "goods", "aliases": [], "synthetic": True},
    ]


def registry():
    return {a["id"]: a for a in authorities()}


def site(state, district=None, confirmed=True):
    return {"state": state, "district": district, "confirmed": confirmed}


def deposit(state, amount=None, condition=None):
    return {"state": state, "amount": amount, "condition": condition}


def lot(lid, *sites, cls="works", estimate=None, emd=None, closing=None, start=None, start_verified=True,
        revision=1, attachments=()):
    return {"id": lid, "revision": revision, "class": cls, "sites": list(sites) or [site("Bihar", "Patna")],
            "estimate": estimate, "emd": emd or deposit("unknown"), "closing": closing, "start": start,
            "start_verified": start_verified, "attachments": [dict(a) for a in attachments]}


def notice(nid, authority, lots, *, office=("Bihar", "Patna"), method="open", category="Building works",
           published="2026-12-01T10:00", title="Synthetic works notice", corrections=(), amendments=(),
           cancellation=None, attachments=(), listed_status="open", verified=True):
    return {"id": nid, "synthetic": True, "authority": authority, "verified": verified, "tz": TZ,
            "office": {"state": office[0], "district": office[1]}, "method": method, "category": category,
            "published": published, "title": title, "lots": list(lots),
            "corrections": [dict(c) for c in corrections], "amendments": [dict(a) for a in amendments],
            "cancellation": cancellation, "attachments": [dict(a) for a in attachments],
            "listed_status": listed_status}


# ---- Group 1: authority selection ---------------------------------------------------------------

def g1_notices():
    return [
        notice("RLY-BR-01", "auth-ir-zone", [lot("01", site("Bihar", "Patna"))], office=("Bihar", "Patna"),
               title="Synthetic railway platform shelter works"),
        notice("RLY-UP-02", "auth-ir", [lot("01", site("Uttar Pradesh", "Lucknow"))],
               office=("Uttar Pradesh", "Lucknow"), title="Synthetic railway foot overbridge"),
        notice("CPWD-BR-03", "auth-cpwd", [lot("01", site("Bihar", "Gaya"))], office=("Delhi", "New Delhi"),
               title="Synthetic central office repairs"),
        notice("CPWD-DL-04", "auth-cpwd", [lot("01", site("Delhi", "New Delhi"))], office=("Delhi", "New Delhi"),
               title="Synthetic central quarters painting"),
        notice("BCD-BR-05", "auth-br-bcd", [lot("01", site("Bihar", "Patna"))], title="Synthetic school building"),
        notice("CPWD-UNV-06", "auth-cpwd", [lot("01", site("Bihar", "Gaya"))], verified=False,
               title="Synthetic unverified central notice"),
    ]


def portal(label, host):
    return {"kind": "portal", "label": label, "url": f"https://{host}.invalid/", "synthetic": True}


# ---- Group 2: place and category ----------------------------------------------------------------

def g2_notices():
    return [
        notice("BRG-01", "auth-cpwd", [lot("01", site("Bihar", "Patna"))], office=("Bihar", "Patna"),
               category="Bridge works", title="Synthetic river bridge"),
        notice("DLR-02", "auth-cpwd", [lot("01", site("Delhi", "New Delhi"))], office=("Delhi", "New Delhi"),
               category="Road works", title="Synthetic ring road resurfacing"),
        notice("GSS-03", "auth-up-pwd", [lot("01", site("Bihar", "Patna", confirmed=False))],
               office=("Uttar Pradesh", "Lucknow"), title="Synthetic Bihar-named works with unconfirmed site"),
        notice("MULTI-04", "auth-br-bcd", [lot("01", site("Bihar", "Patna"), site("Bihar", "Gaya"))],
               title="Synthetic two-site hostel works"),
        notice("GAYA-05", "auth-br-bcd", [lot("01", site("Bihar", "Gaya"))], office=("Bihar", "Gaya"),
               title="Synthetic Gaya library"),
        notice("PAT-06", "auth-br-bcd", [lot("01", site("Bihar", "Patna")), lot("02", site("Bihar", "Patna"))],
               title="Synthetic Patna twin blocks"),
    ]


def g2_goods():
    return notice("GDS-07", "auth-br-med", [lot("01", site("Bihar", "Patna"), cls="goods")],
                  category="Medical equipment", title="Synthetic supply of hospital beds")


def g2_service():
    return notice("SRV-08", "auth-br-med", [lot("01", site("Bihar", "Patna"), cls="services")],
                  category="Medical equipment", title="Synthetic annual maintenance of hospital beds")


def g2_roads():
    title = "Open tender: synthetic strengthening of district road"
    return [notice("RD-09", "auth-br-rcd", [lot("01", site("Bihar", "Gaya"))], method="open", title=title,
                   category="Road works"),
            notice("RD-10", "auth-br-rcd", [lot("01", site("Bihar", "Gaya"))], method="open", title=title,
                   category="Road works")]


def g2_facets():
    return [
        notice("F1", "auth-br-bcd", [lot("01", site("Bihar", "Patna"))], category="Building works"),
        notice("F2", "auth-br-bcd", [lot("01", site("Bihar", "Gaya"))], category="Building works"),
        notice("F3", "auth-br-rcd", [lot("01", site("Bihar", "Gaya"))], category="Bridge works"),
        notice("F4", "auth-br-bcd", [lot("01", site("Bihar", "Patna"), site("Bihar", "Gaya"))],
               category="Building works"),
        notice("F5", "auth-br-rcd", [lot("01", site("Bihar", "Patna")), lot("02", site("Bihar", "Patna"))],
               category="Road works"),
    ]


# ---- Group 3: calendar ranges -------------------------------------------------------------------

def g3_publications():
    return [notice("P-FROM", "auth-br-bcd", [lot("01")], published="2026-12-01T00:00:00"),
            notice("P-LAST", "auth-br-bcd", [lot("01")], published="2026-12-07T23:59:59"),
            notice("P-BEFORE", "auth-br-bcd", [lot("01")], published="2026-11-30T23:59:59")]


def g3_starts():
    return [notice("S-1", "auth-br-bcd", [lot("01", start="2026-12-05T10:00")], published="2026-12-03T10:00"),
            notice("S-2", "auth-br-bcd", [lot("01", start="2026-12-06T09:00")], published="2026-12-02T10:00"),
            notice("S-3", "auth-br-bcd", [lot("01", start="2026-12-04T10:00", start_verified=False)],
                   published="2026-12-03T10:00")]


def g3_closings():
    unverified = {"lot": "01", "seq": 2, "closing": "2026-12-29T15:00", "verified": False}
    return [notice("C-1", "auth-br-bcd", [lot("01", closing="2026-12-20T15:00"),
                                          lot("02", closing="2027-01-15T15:00")], corrections=[unverified]),
            notice("C-2", "auth-br-bcd", [lot("01", closing="2026-12-18T11:00")])]


def g3_extension():
    return {"lot": "01", "seq": 3, "closing": "2026-12-22T15:00", "verified": True}


def g3_today():
    return [notice("T-1", "auth-br-bcd", [lot("01", closing="2026-12-14T23:55")]),
            notice("T-2", "auth-br-bcd", [lot("01", closing="2026-12-15T10:00")]),
            notice("T-3", "auth-br-bcd", [lot("01", closing="2026-12-14T09:00")])]


def g3_precision():
    return [notice("D-1", "auth-br-bcd", [lot("01", closing="2026-12-20T17:00")]),
            notice("D-2", "auth-br-bcd", [lot("01", closing="2026-12-18T11:00")]),
            notice("D-3", "auth-br-bcd", [lot("01", closing="2026-12-21")])]


# ---- Group 4: financial ranges (amounts in integer paise) ---------------------------------------

def g4_estimates():
    return [notice("E-MIN", "auth-br-bcd", [lot("01", estimate=100000000)]),
            notice("E-MAX", "auth-br-bcd", [lot("01", estimate=250000000)]),
            notice("E-MID", "auth-br-bcd", [lot("01", estimate=175000050)]),
            notice("E-HIGH", "auth-br-bcd", [lot("01", estimate=250000001)])]


def g4_emds():
    return [notice("M-MAX", "auth-br-bcd", [lot("01", emd=deposit("required", 5000000))]),
            notice("M-MIN", "auth-br-bcd", [lot("01", emd=deposit("required", 2000000))]),
            notice("M-LOW", "auth-br-bcd", [lot("01", emd=deposit("required", 1999900))])]


def g4_cells():
    return {"Z": ("0", None), "X": ("", "Exempt for registered micro and small enterprises"), "R": ("25,000", None)}


def g4_unknowns():
    return [notice("K-IN", "auth-br-bcd", [lot("01", site("Bihar", "Patna"), estimate=150000000)]),
            notice("K-OVER", "auth-br-bcd", [lot("01", site("Bihar", "Patna"), estimate=400000000)]),
            notice("K-UNK", "auth-br-bcd", [lot("01", site("Bihar", "Gaya"))]),
            notice("K-UNK-UP", "auth-up-pwd", [lot("01", site("Uttar Pradesh", "Lucknow"))])]


def g4_split(split=False):
    """R28.20 Notice S: both qualifying facts on lot A, or (split) estimate on A and EMD on B."""
    a_emd, b_emd = (9000000, 3000000) if split else (3000000, 9000000)
    return notice("S", "auth-br-bcd", [lot("A", estimate=150000000, emd=deposit("required", a_emd)),
                                       lot("B", estimate=600000000, emd=deposit("required", b_emd))])


def g4_together():
    return notice("T", "auth-br-bcd", [lot("01", estimate=200000000, emd=deposit("required", 4000000))])


def g4_revised():
    """R28.20 Lot 01 revision 2 raised the EMD; revision 1's lower EMD must not be borrowed."""
    return notice("U", "auth-br-bcd", [lot("01", estimate=150000000, emd=deposit("required", 3000000)),
                                       lot("01", revision=2, estimate=150000000, emd=deposit("required", 9000000))])


# ---- Group 5: decision filters ------------------------------------------------------------------

NOW = "2026-12-14T06:00:00Z"


def g5_status():
    cancel = {"at": "2026-12-12T10:00", "verified": True}
    return [notice("ACT-1", "auth-br-rcd", [lot("01", closing="2026-12-30T15:00")], title="Synthetic road widening"),
            notice("CAN-2", "auth-up-pwd", [lot("01", closing="2027-01-10T15:00")], cancellation=cancel,
                   title="Synthetic road resurfacing"),
            notice("EXP-3", "auth-up-pwd", [lot("01", closing="2026-12-10T15:00")], title="Synthetic road drains"),
            notice("ACT-4", "auth-up-pwd", [lot("01", closing="2026-12-28T15:00")], title="Synthetic bridge bearing")]


def g5_amendments():
    return [notice("OLD-1", "auth-br-bcd", [lot("01")], published="2026-11-10T10:00"),
            notice("NEW-2", "auth-br-bcd", [lot("01")], published="2026-12-10T10:00"),
            notice("UNV-3", "auth-br-bcd", [lot("01")], published="2026-11-01T10:00",
                   amendments=[{"at": "2026-12-13T10:00", "verified": False}]),
            notice("OLDAM-4", "auth-br-bcd", [lot("01")], published="2026-10-01T10:00",
                   amendments=[{"at": "2026-11-20T10:00", "verified": True}]),
            notice("REC-5", "auth-br-bcd", [lot("01")], published="2026-11-15T10:00",
                   amendments=[{"at": "2026-11-25T10:00", "verified": True},
                               {"at": "2026-12-08T09:00", "verified": True}])]


def g5_corrigendum():
    return {"at": "2026-12-12T16:00", "verified": True}


def attachment(aid, access="downloadable", available=True):
    return {"id": aid, "access": access, "available": available, "url": f"https://files.invalid/{aid}.pdf"}


def g5_documents():
    return [notice("DOC-1", "auth-br-bcd", [lot("01")],
                   attachments=[attachment("nit"), attachment("map", access="link_only")]),
            notice("DOC-2", "auth-br-bcd", [lot("01", attachments=[attachment("boq")])]),
            notice("DOC-3", "auth-br-bcd", [lot("01")], attachments=[attachment("old", available=False)])]
