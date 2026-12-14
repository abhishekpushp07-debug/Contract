"""B22 synthetic fixtures: an invented organisation registry and notices shaped like the spec's examples.

Every ID, date, address, domain and reference below is a synthetic replica for offline tests. Public reference
formats (for example 2026_DJB_298986_1 or 2026_NDMC_301903_1) are reused as labels only, never as observations.
"""
from copy import deepcopy

SYNTHETIC = True
WINDOW = {"id": "B22-W1", "start": "2026-12-01", "end": "2026-12-14", "synthetic": True}


def _gov(name, level, area, **extra):
    return dict({"name": name, "kind": "government", "level": level, "area": area, "parent_id": None}, **extra)


def _unit(name, parent, kind="office", **extra):
    return dict({"name": name, "kind": kind, "parent_id": parent}, **extra)


REGISTRY = {
    # Roots: controlling governments, local bodies and councils (levels are synthetic classifications).
    "gov:IN": _gov("Government of India", "national", "IN"),
    "gov:DL": _gov("Government of NCT of Delhi", "ut", "DL"),
    "gov:CH": _gov("Chandigarh Administration", "ut", "CH"),
    "gov:PB": _gov("Government of Punjab", "state", "PB"),
    "gov:JK": _gov("Government of Jammu and Kashmir", "ut", "JK"),
    "gov:LA": _gov("Union Territory of Ladakh Administration", "ut", "LA"),
    "gov:MCD": _gov("Municipal Corporation of Delhi", "local", "DL"),
    "gov:NDMC-N": _gov("North Delhi Municipal Corporation", "local", "DL"),
    "gov:MCC": _gov("Municipal Corporation Chandigarh", "local", "CH"),
    "gov:MC-ANT": _gov("Municipal Council Anantnag", "local", "JK"),
    "gov:MC-BJB": _gov("Municipal Committee Bijbehara", "local", "JK"),
    "gov:LAHDC-L": _gov("Ladakh Autonomous Hill Development Council Leh", "council", "LA"),
    "gov:LAHDC-K": _gov("Ladakh Autonomous Hill Development Council Kargil", "council", "LA"),
    "hist:JK-STATE": _gov("erstwhile State of Jammu and Kashmir", "historical", "JK"),
    # National offices, several of them in UT cities.
    "in:mohua": _unit("Ministry of Housing and Urban Affairs", "gov:IN", "ministry"),
    "in:moc": _unit("Ministry of Culture", "gov:IN", "ministry"),
    "in:mha": _unit("Ministry of Home Affairs", "gov:IN", "ministry"),
    "in:moe": _unit("Ministry of Education", "gov:IN", "ministry"),
    "in:cpwd": _unit("Central Public Works Department", "in:mohua", "department"),
    "in:cpwd-nd3": _unit("CPWD New Delhi Central Division 3", "in:cpwd", city="New Delhi"),
    "in:cpwd-chd": _unit("CPWD Chandigarh Central Division", "in:cpwd", city="Chandigarh"),
    "in:cpwd-sxr": _unit("CPWD Srinagar Central Division", "in:cpwd", city="Srinagar"),
    "in:cpwd-leh": _unit("CPWD Leh Central Sub Division", "in:cpwd", city="Leh"),
    "in:dda": _unit("Delhi Development Authority", "in:mohua", "body", city="New Delhi"),
    "in:ndmc": _unit("New Delhi Municipal Council", "in:mha", "body", city="New Delhi"),
    "in:univ": _unit("Public University North", "in:moe", "institution", city="New Delhi"),
    # Delhi (GNCTD) departments, bodies and branches.
    "dl:djb": _unit("Delhi Jal Board", "gov:DL", "body", city="New Delhi"),
    "dl:pwd": _unit("Public Works Department GNCTD", "gov:DL", "department"),
    "dl:pwd-m11": _unit("PWD Division M-11", "dl:pwd", "division"),
    "dl:pwd-m11-b1": _unit("Branch EE-1 Division M-11", "dl:pwd-m11", "branch"),
    "dl:pwd-m11-b2": _unit("Branch EE-2 Division M-11", "dl:pwd-m11", "branch"),
    "dl:doe": _unit("Directorate of Education GNCTD", "gov:DL", "department"),
    "dl:transit": _unit("Delhi transit operator", "gov:DL", "body", domains=["transit.invalid"]),
    "dl:power": _unit("Delhi power utility", "gov:DL", "body", domains=["utility.invalid"]),
    "dl:eproc": _unit("GNCTD eProcurement board", "gov:DL", "platform", domains=["eproc-dl.invalid"]),
    # Chandigarh Administration and the Punjab offices hosted in Chandigarh.
    "ch:eng": _unit("Engineering Department Chandigarh Administration", "gov:CH", "department"),
    "ch:eng-cd1": _unit("Construction Division No. 1 Chandigarh Administration", "ch:eng", "division",
                        city="Chandigarh"),
    "ch:eng-ph": _unit("Public Health Division Chandigarh Administration", "ch:eng", "division", city="Chandigarh"),
    "ch:health": _unit("Department of Health Chandigarh Administration", "gov:CH", "department"),
    "ch:gmsh": _unit("Government Multi Specialty Hospital Sector 16", "ch:health", "facility", city="Chandigarh"),
    "ch:edu": _unit("Department of School Education Chandigarh Administration", "gov:CH", "department"),
    "pb:pwd": _unit("Public Works Department B&R Punjab", "gov:PB", "department"),
    "pb:pwd-chd": _unit("Construction Circle Chandigarh Punjab PWD", "pb:pwd", "division", city="Chandigarh"),
    "pb:health": _unit("Department of Health and Family Welfare Punjab", "gov:PB", "department"),
    # Jammu and Kashmir UT.
    "jk:pwd": _unit("Public Works R&B Department Jammu and Kashmir", "gov:JK", "department"),
    "jk:pwd-samba": _unit("R&B Division Samba", "jk:pwd", "division", city="Samba"),
    "jk:pwd-kathua": _unit("R&B Division Kathua", "jk:pwd", "division", city="Kathua"),
    "jk:pwd-jammu": _unit("R&B Division Jammu", "jk:pwd", "division", city="Jammu"),
    "jk:jsd": _unit("Jal Shakti Department Jammu and Kashmir", "gov:JK", "department"),
    "jk:jsd-wd04": _unit("Water Supply Division 04", "jk:jsd", "division", code="JSD-WD-04"),
    "jk:pdd": _unit("Power Development Department Jammu and Kashmir", "gov:JK", "department"),
    "jk:pdd-ed2": _unit("Electric Division II", "jk:pdd", "division", code="PDD-ED-02"),
    "hist:jk-pwd": _unit("PWD R&B erstwhile State", "hist:JK-STATE", "department"),
    # Ladakh UT, its district offices and the two autonomous councils.
    "la:pwd": _unit("Public Works Department Ladakh", "gov:LA", "department"),
    "la:pwd-leh": _unit("PWD Division Leh", "la:pwd", "division", city="Leh"),
    "la:pwd-kargil": _unit("PWD Division Kargil", "la:pwd", "division", city="Kargil"),
    "la:ped": _unit("Power Development Department Ladakh", "gov:LA", "department"),
    "la:dc-leh": _unit("Office of the Deputy Commissioner Leh", "gov:LA", "district", city="Leh"),
    "la:dc-kargil": _unit("Office of the Deputy Commissioner Kargil", "gov:LA", "district", city="Kargil"),
    "lahdc-l:works": _unit("Executive Councillor Works LAHDC Leh", "gov:LAHDC-L", city="Leh"),
    "lahdc-k:works": _unit("Executive Councillor Works LAHDC Kargil", "gov:LAHDC-K", city="Kargil"),
}


def registry():
    return deepcopy(REGISTRY)


# ---------------------------------------------------------------- group 1: Delhi
def delhi_notices(add_ministry=False):
    """B22.01 In-window Delhi notices; the change adds a central ministry notice carrying a Delhi pin code."""
    rows = [
        {"id": "DL-N1", "ref": "2026_DJB_298986_1", "office": "dl:djb", "pin": "110005", "published": "2026-12-02"},
        {"id": "DL-N2", "ref": "2026_DJB_299010_1", "office": "dl:djb", "pin": "110005", "published": "2026-12-03"},
        {"id": "DL-N3", "ref": "2026_PWD_299120_1", "office": "dl:pwd-m11-b1", "pin": "110002",
         "published": "2026-12-04"},
        {"id": "DL-N4", "ref": "2026_DOE_299200_1", "office": "dl:doe", "pin": "110054", "published": "2026-12-05"},
        {"id": "DL-N5", "ref": "2026_DJB_297001_1", "office": "dl:djb", "pin": "110005", "published": "2026-11-20"},
    ]
    if add_ministry:
        rows.append({"id": "DL-N6", "ref": "2026_MOC_299333_1", "office": "in:moc", "pin": "110001",
                     "published": "2026-12-06"})
    return rows


AUTHORITIES = {  # dated legal names; the from/to dates are assumptions for the synthetic tests
    "gov:MCD": {"names": ["Municipal Corporation of Delhi"], "acronym": "MCD", "from": "2022-05-22", "to": None},
    "gov:NDMC-N": {"names": ["North Delhi Municipal Corporation"], "acronym": "NDMC", "from": "2012-01-01",
                   "to": "2022-05-21"},
    "in:ndmc": {"names": ["New Delhi Municipal Council"], "acronym": "NDMC", "from": "2000-01-01", "to": None},
    "in:dda": {"names": ["Delhi Development Authority"], "acronym": "DDA", "from": "2000-01-01", "to": None},
}


def civic_notices(same_title=False):
    """B22.02 Three Delhi civic bodies plus one earlier MCD purchase; the change gives all three one title."""
    rows = [
        {"id": "CIV-0", "issuer": "Municipal Corporation of Delhi", "ref": "2026_MCD_288001_1", "date": "2026-10-02",
         "title": "Drain desilting, Ward 012 (synthetic)"},
        {"id": "CIV-1", "issuer": "Municipal Corporation of Delhi", "ref": "2026_MCD_300112_1", "date": "2026-12-03",
         "title": "Lane resurfacing, Ward 012 (synthetic)"},
        {"id": "CIV-2", "issuer": "New Delhi Municipal Council", "ref": "2026_NDMC_301903_1", "date": "2026-12-04",
         "title": "Footpath relaying, Circle 3 (synthetic)"},
        {"id": "CIV-3", "issuer": "Delhi Development Authority", "ref": "2026_DDA_300457_1", "date": "2026-12-05",
         "title": "Park boundary wall, Sector 7 (synthetic)"},
    ]
    if same_title:
        for row in rows[1:]:
            row["title"] = "Road repair, Ring Road segment (synthetic)"
    return rows


WARDS = {
    "W-012": {"body": "gov:MCD", "name": "Ward 012 (synthetic)", "localities": ["Lane Block A (synthetic)"]},
    "W-041": {"body": "gov:MCD", "name": "Ward 041 (synthetic)", "localities": ["Zone Office Block C (synthetic)"]},
    "N-03": {"body": "in:ndmc", "name": "Circle 3 (synthetic)", "localities": ["Market Lane (synthetic)"]},
}


def civic_invitations(move_filing=False):
    """B22.03 Signed civic invitations; the change moves the MCD filing office into another ward."""
    filing = "Zone Office Block C (synthetic)" if move_filing else "Lane Block A (synthetic)"
    return [
        {"id": "CIV-1", "date": "2026-12-03",
         "signature": {"officer": "Executive Engineer M-I (synthetic)", "body": "Municipal Corporation of Delhi"},
         "schedule": {"work_ward": "Ward 012 (synthetic)"},
         "delivery": {"filing_address": f"Office of the Executive Engineer, {filing}, Delhi 110005"}},
        {"id": "CIV-2", "date": "2026-12-04",
         "signature": {"officer": "Assistant Engineer Civil (synthetic)", "body": "New Delhi Municipal Council"},
         "schedule": {"work_ward": "Circle 3 (synthetic)"},
         "delivery": {"filing_address": "Palika office, Market Lane (synthetic), New Delhi 110001"}},
    ]


def hosted_notices(on_utility=False):
    """B22.04 A transit operator's electricity purchase and a utility's own notice; the change rehosts the first."""
    host = "utility.invalid" if on_utility else "transit.invalid"
    return [
        {"id": "PWR-1", "ref": "TR/PP/2026-27/04", "url": f"https://{host}/tenders/pwr-1",
         "attachment": {"inviting_party": "Delhi transit operator",
                        "subject": "Purchase of electricity for traction 2027-28 (synthetic)"}},
        {"id": "PWR-2", "ref": "UT/ST/2026-27/19", "url": "https://utility.invalid/tenders/pwr-2",
         "attachment": {"inviting_party": "Delhi power utility",
                        "subject": "Supply of transformer oil (synthetic)"}},
    ]


def pwd_tenders():
    return [{"id": "2026_PWD_299120_1", "office": "dl:pwd-m11-b1", "closing": "2026-12-18T15:00"},
            {"id": "2026_PWD_299121_1", "office": "dl:pwd-m11-b2", "closing": "2026-12-19T15:00"}]


def pwd_correction(sibling=False):
    """B22.05 A corrected closing date; the change moves the correction to the sibling branch of Division M-11."""
    return {"id": "CORR-1", "office": "dl:pwd-m11-b2" if sibling else "dl:pwd-m11-b1",
            "tender_id": "2026_PWD_299120_1", "closing": "2026-12-22T15:00"}


def group1_parts():
    """B22-1 A central ministry notice with a Delhi pin, hosted on the GNCTD board, filed at a Delhi ward office."""
    notice = {"id": "DL-N6", "ref": "2026_MOC_299333_1", "office": "in:moc", "pin": "110001",
              "published": "2026-12-06", "url": "https://eproc-dl.invalid/tenders/dl-n6",
              "attachment": {"inviting_party": "Ministry of Culture",
                             "subject": "Road repair near a Delhi heritage site (synthetic)"}}
    correction = {"id": "CORR-9", "office": "dl:pwd-m11-b1", "tender_id": "2026_MOC_299333_1",
                  "closing": "2026-12-24T15:00"}
    tenders = pwd_tenders() + [{"id": "2026_MOC_299333_1", "office": "in:moc", "closing": "2026-12-20T15:00"}]
    return {"notices": delhi_notices() + [notice], "hosted": notice, "tenders": tenders, "correction": correction}


# ---------------------------------------------------------------- group 2: Chandigarh
UT_REGISTER = ["ch:eng-cd1", "ch:eng-ph", "ch:edu", "ch:health"]  # synthetic UT office register for route coverage


def ut_search(add_punjab=False):
    """B22.06 UT search results and dated office matches; the change inserts a Punjab department result."""
    results = [
        {"id": "CH-R1", "office": "ch:eng-cd1", "address": "Sector 9, Chandigarh 160009"},
        {"id": "CH-R2", "office": "ch:edu", "address": "Sector 9, Chandigarh 160009"},
        {"id": "CH-R3", "office": "ch:eng-ph", "address": "Sector 17, Chandigarh 160017"},
        {"id": "CH-R4", "office": "in:cpwd-chd", "address": "Sector 7, Chandigarh 160019"},
    ]
    matches = [
        {"result": "CH-R1", "office": "ch:eng-cd1", "observed_on": "2026-12-03"},
        {"result": "CH-R2", "office": "ch:edu", "observed_on": "2026-12-04"},
        {"result": "CH-R3", "office": "ch:eng-ph", "observed_on": None},
    ]
    if add_punjab:
        results.append({"id": "CH-R5", "office": "pb:pwd-chd", "address": "Sector 9, Chandigarh 160009"})
        matches.append({"result": "CH-R5", "office": "pb:pwd-chd", "observed_on": "2026-12-05"})
    return results, matches


UT_OFFICES = [
    {"office": "ch:eng-cd1", "officer": "Executive Engineer",
     "department": "Engineering Department Chandigarh Administration"},
    {"office": "ch:edu", "officer": "Director School Education",
     "department": "Department of School Education Chandigarh Administration"},
]


def ut_invitations(drop_department=False):
    """B22.07 Signed UT invitations; the change keeps the Chandigarh address but removes the signing department."""
    rows = [
        {"id": "CH-T1", "address": "Construction Division No. 1, Sector 9, Chandigarh 160009",
         "signature": {"officer": "Executive Engineer",
                       "department": "Engineering Department Chandigarh Administration"}},
        {"id": "CH-T2", "address": "Sector 9, Chandigarh 160009",
         "signature": {"officer": "Director School Education",
                       "department": "Department of School Education Chandigarh Administration"}},
    ]
    if drop_department:
        del rows[0]["signature"]["department"]
    return rows


def municipal_items(move=False):
    """B22.08 Corporation invitations and their UT-portal link copies; the change files one copy under UT works."""
    return [
        {"id": "MC-1", "source": "mc-portal", "category": "Municipal works", "issuer": "gov:MCC",
         "original_ref": "MCC/ENG/2026-27/44"},
        {"id": "UT-C1", "source": "ut-portal", "category": "UT works" if move else "Municipal Corporation",
         "issuer": "gov:MCC", "original_ref": "MCC / ENG / 2026-27 / 44"},
        {"id": "MC-2", "source": "mc-portal", "category": "Municipal works", "issuer": "gov:MCC",
         "original_ref": "MCC/ENG/2026-27/51"},
        {"id": "UT-W1", "source": "ut-portal", "category": "UT works", "issuer": "ch:eng-cd1",
         "original_ref": "CD1/2026-27/88"},
        {"id": "UT-W2", "source": "ut-portal", "category": "UT works", "issuer": "ch:eng-ph",
         "original_ref": "PHD/2026-27/12"},
    ]


def hospital_invitations(headline_only=False):
    """B22.09 An engineering-signed hospital project and a school project; the change shows only the hospital name."""
    hospital = "Government Multi Specialty Hospital Sector 16"
    return [
        {"id": "CH-H1", "headline": hospital if headline_only else f"Renovation of OPD block, {hospital} (synthetic)",
         "signature": "Executive Engineer, Construction Division No. 1 Chandigarh Administration",
         "pages": [{"page": 1, "text": "Notice inviting e-tender (synthetic)"},
                   {"page": 2, "text": f"Name of work: Renovation of OPD block at {hospital} (synthetic)"}]},
        {"id": "CH-H2", "headline": "Boundary wall for a school, Sector 21 (synthetic)",
         "signature": "Executive Engineer, Construction Division No. 1 Chandigarh Administration",
         "pages": [{"page": 1, "text": "Name of work: Boundary wall for a school, Sector 21 (synthetic)"}]},
    ]


def issuer_tenders():
    return [
        {"id": "CH-27", "office": "ch:eng-cd1", "year": "2026-27", "serial": "27", "closing": "2026-12-16T15:00"},
        {"id": "PB-14", "office": "pb:pwd-chd", "year": "2026-27", "serial": "14", "closing": "2026-12-17T15:00"},
        {"id": "CH-31", "office": "ch:eng-ph", "year": "2026-27", "serial": "31", "closing": "2026-12-18T15:00"},
    ]


def punjab_extension(copy_serial=False):
    """B22.10 A Punjab extension; the change copies the Chandigarh serial 27 into it."""
    return [{"id": "EXT-PB", "office": "pb:pwd-chd", "year": "2026-27", "serial": "27" if copy_serial else "14",
             "closing": "2026-12-23T15:00"}]


def group2_parts():
    """B22-2 A Punjab office at the same Chandigarh address as UT offices, in search, signature and extension."""
    results, matches = ut_search(add_punjab=True)
    punjab = {"id": "PB-T1", "address": "Sector 9, Chandigarh 160009",
              "signature": {"officer": "Superintending Engineer", "department": "Public Works Department B&R Punjab"}}
    return {"results": results, "matches": matches, "invitations": ut_invitations() + [punjab],
            "tenders": issuer_tenders(), "extensions": punjab_extension(copy_serial=True)}


# ---------------------------------------------------------------- group 3: Jammu and Kashmir
JK_DISTRICTS = ["Anantnag", "Bandipora", "Baramulla", "Budgam", "Doda", "Ganderbal", "Jammu", "Kathua", "Kishtwar",
                "Kulgam", "Kupwara", "Poonch", "Pulwama", "Rajouri", "Ramban", "Reasi", "Samba", "Shopian", "Srinagar",
                "Udhampur"]


def jk_routes(archived=False):
    """B22.11 Current department notices and the detail pages they link to; the change swaps in an archived page."""
    n1 = {"id": "JK-N1", "department": "jk:pwd", "dated": "2026-12-03", "reference": "e-NIT No. 41 of 2026-27",
          "link": "https://jk-tenders.invalid/detail/41"}
    p1 = {"url": "https://jk-tenders.invalid/detail/41", "reference": "e-NIT No. 41 of 2026-27",
          "page_date": "2026-12-03", "labels": ["J&K State tenders (legacy footer)"]}
    if archived:
        n1["link"] = "https://archive-region.invalid/state/detail/41"
        p1 = {"url": "https://archive-region.invalid/state/detail/41", "reference": "NIT No. 41 of 2018-19",
              "page_date": "2018-06-11", "labels": ["State of Jammu and Kashmir"]}
    n2 = {"id": "JK-N2", "department": "jk:jsd", "dated": "2026-12-05", "reference": "e-NIT No. 15 of 2026-27",
          "link": "https://jk-tenders.invalid/detail/15"}
    p2 = {"url": "https://jk-tenders.invalid/detail/15", "reference": "e-NIT No. 15 of 2026-27",
          "page_date": "2026-12-05", "labels": []}
    return [(n1, p1), (n2, p2)]


def jk_listings(move_division=False):
    """B22.12 Public works listings; the change moves the issuing division to neighbouring Kathua."""
    town = "Kathua" if move_division else "Samba"
    return [
        {"id": "JK-L1", "division": "jk:pwd-kathua" if move_division else "jk:pwd-samba",
         "division_address": f"Office of the Executive Engineer, R&B Division, {town}",
         "schedule": [{"item": "1", "site": "Link road km 0-4, block A (synthetic)", "district": "Samba"}]},
        {"id": "JK-L2", "division": "jk:pwd-jammu", "division_address": "Office of the Executive Engineer, R&B Division, Jammu",
         "schedule": [{"item": "1", "site": "Culvert at km 12, block D (synthetic)", "district": "Jammu"}]},
    ]


def jk_civic(one_heading=False):
    """B22.13 Separately signed civic notices with the same number; the change files both under one heading."""
    return [
        {"id": "JK-C1", "heading": "District Anantnag", "invitation_no": "e-NIT 07 of 2026-27",
         "signature": "Executive Officer, Municipal Council Anantnag", "signed_sha": "c1-signed-original (synthetic)"},
        {"id": "JK-C2", "heading": "District Anantnag" if one_heading else "Municipal Committee Bijbehara",
         "invitation_no": "e-NIT 07 of 2026-27", "signature": "Executive Officer, Municipal Committee Bijbehara",
         "signed_sha": "c2-signed-original (synthetic)"},
        {"id": "JK-C3", "heading": "Municipal Council Anantnag", "invitation_no": "e-NIT 07 of 2026-27",
         "signature": "Executive Officer, Municipal Council Anantnag", "signed_sha": "c1-signed-original (synthetic)"},
    ]


def jk_projects(shared=False):
    """B22.14 Power and water projects; the change gives the water project the power division's site coordinates."""
    power_site = {"lat": "32.7301", "lon": "74.8605"}
    return [
        {"id": "PDD-P0", "division": "jk:pdd-ed2", "ref": "PDD/ED-II/2026-27/03", "site": {"lat": "32.7105", "lon": "74.8502"}},
        {"id": "PDD-P1", "division": "jk:pdd-ed2", "ref": "PDD/ED-II/2026-27/09", "site": dict(power_site)},
        {"id": "JSD-P1", "division": "jk:jsd-wd04", "ref": "JSD/WD-04/2026-27/15",
         "site": dict(power_site) if shared else {"lat": "32.7412", "lon": "74.8711"}},
    ]


def jk_boq(repeat=False):
    """B22.15 A two-schedule bill of quantities; the change repeats item 3.2 in Schedule B."""
    b = [{"item": "1.1", "desc": "Site clearance (synthetic)", "qty": "40", "unit": "sqm"},
         {"item": "2.1", "desc": "Stone masonry (synthetic)", "qty": "15", "unit": "cum"}]
    if repeat:
        b.append({"item": "3.2", "desc": "Drain edging (synthetic)", "qty": "60", "unit": "rmt"})
    return {"B": b,  # Schedule B first, so a join on the item number alone would hit its repeated 3.2 first
            "A": [{"item": "3.1", "desc": "Excavation (synthetic)", "qty": "80", "unit": "cum"},
                  {"item": "3.2", "desc": "PCC 1:4:8 (synthetic)", "qty": "120", "unit": "cum"}]}


JK_CORRECTION = "Corrigendum No. 2: In Schedule A, item 3.2, quantity revised to 150 cum."


def group3_parts():
    """B22-3 A Jammu division working in Reasi, and a listing with no site district at all."""
    return {"listings": [
        {"id": "JK-L3", "division": "jk:pwd-jammu", "division_address": "Office of the Executive Engineer, R&B Division, Jammu",
         "schedule": [{"item": "1", "site": "Bridge approach, block R (synthetic)", "district": "Reasi"}]},
        {"id": "JK-L4", "division": "jk:pwd-jammu", "division_address": "Office of the Executive Engineer, R&B Division, Jammu",
         "schedule": [{"item": "1", "site": "Retaining wall, block S (synthetic)", "district": None}]}],
        "projects": jk_projects(shared=True)}


# ---------------------------------------------------------------- group 4: Ladakh
LA_DEPARTMENTS = ["la:ped", "la:pwd"]
LEGACY_PREFIXES = {"JK": "hist:JK-STATE", "J&K": "hist:JK-STATE"}


def la_channels(drop_bid=False):
    """B22.16 Current Ladakh department notices, their dated bids and an older regional link; the change drops a bid."""
    notices = [{"id": "LA-N1", "department": "la:pwd", "dated": "2026-12-02", "bid_ref": "UTL/PWD/LEH/2026-27/112"},
               {"id": "LA-N2", "department": "la:ped", "dated": "2026-12-04", "bid_ref": "UTL/PED/2026-27/31"}]
    bids = [{"ref": "UTL/PWD/LEH/2026-27/112", "dated": "2026-12-02", "host": "ladakh-tenders.invalid"},
            {"ref": "UTL/PED/2026-27/31", "dated": "2026-12-04", "host": "ladakh-tenders.invalid"}]
    if drop_bid:
        bids = bids[1:]
    links = [{"url": "https://legacy-region.invalid/ladakh/pwd", "department": "la:pwd",
              "label": "Ladakh division (erstwhile state portal)", "kind": "legacy"}]
    return {"notices": notices, "bids": bids, "links": links}


def la_invitations(legacy_prefix=False):
    """B22.17 Signed Ladakh works invitations; the change inserts an older regional prefix into the Leh reference."""
    return [
        {"id": "LA-W1", "reference": ("JK/" if legacy_prefix else "") + "UTL/PWD/LEH/2026-27/112",
         "signature": "Executive Engineer, PWD Division Leh"},
        {"id": "LA-W2", "reference": "UTL/PWD/KGL/2026-27/58", "signature": "Executive Engineer, PWD Division Kargil"},
    ]


def la_district_notices(same_serial=False):
    """B22.18 Leh and Kargil board notices plus a Leh notice reproduced on the Kargil board; the change reuses serial 07."""
    return [
        {"id": "LEH-1", "board": "leh", "issuer": "la:dc-leh", "serial": "07", "signed_sha": "leh-07 (synthetic)"},
        {"id": "KGL-1", "board": "kargil", "issuer": "la:dc-kargil", "serial": "07" if same_serial else "11",
         "signed_sha": "kgl-1 (synthetic)"},
        {"id": "KGL-X", "board": "kargil", "issuer": "la:dc-leh", "serial": "07", "signed_sha": "leh-07 (synthetic)"},
    ]


def la_council_purchases(district_banner=False):
    """B22.19 Council purchases; the change publishes the Leh purchase under the district office banner."""
    return [
        {"id": "LC-1", "ref": "LAHDC/L/W/2026-27/19", "signing_clause": "Signed for Executive Councillor Works LAHDC Leh",
         "banner": "Office of the Deputy Commissioner Leh" if district_banner else "Executive Councillor Works LAHDC Leh"},
        {"id": "KC-1", "ref": "LAHDC/K/W/2026-27/08",
         "signing_clause": "Signed for Executive Councillor Works LAHDC Kargil",
         "banner": "Executive Councillor Works LAHDC Kargil"},
    ]


def la_tenders():
    return [{"id": "LA-S1", "bid_closing": "2026-12-20T15:00", "season": {"start": "2027-05-01", "end": "2027-10-15"}},
            {"id": "LA-S2", "bid_closing": "2026-12-21T15:00", "season": {"start": "2027-05-15", "end": "2027-10-01"}}]


def la_extensions(season=False):
    """B22.20 An explicit submissions extension; the change adds a one-month work-season extension with no bid wording."""
    rows = [{"id": "EXT-1", "tender": "LA-S1", "subject": "Last date for online bid submission extended",
             "new": "2026-12-28T15:00"}]
    if season:
        rows.append({"id": "EXT-2", "tender": "LA-S1",
                     "subject": "Mountain construction working season extended by one month", "new": "2027-11-15"})
    return rows


def group4_parts():
    """B22-4 Only a legacy link, a legacy reference prefix and a district banner over a council purchase."""
    return {"channels": la_channels(drop_bid=True), "invitations": la_invitations(legacy_prefix=True),
            "purchases": la_council_purchases(district_banner=True)}


# ---------------------------------------------------------------- group 5: regional checks
UT_EE2 = "Office of the Executive Engineer Construction Division No. 2"


def office_directory(same_name=False):
    """B22.21 Office directory rows per parent government; the change gives a national office the UT office's name."""
    national = UT_EE2 if same_name else "Office of the Executive Engineer Chandigarh Central Division No. 2"
    directory = [
        {"id": "CH-OFF-7", "parent": "gov:CH", "name": UT_EE2, "city": "Chandigarh", "address": "Sector 9, Chandigarh"},
        {"id": "IN-OFF-3", "parent": "gov:IN", "name": national, "city": "Chandigarh", "address": "Sector 7, Chandigarh"},
        {"id": "PB-OFF-4", "parent": "gov:PB", "name": "Office of the Superintending Engineer Construction Circle",
         "city": "Chandigarh", "address": "Sector 9, Chandigarh"},
    ]
    entries = [{"entry": "E1", "name": UT_EE2, "parent": "gov:CH"},
               {"entry": "E2", "name": national, "parent": "gov:IN"},
               {"entry": "E3", "name": "Office of the Superintending Engineer Construction Circle", "parent": "gov:PB"}]
    return directory, entries


def board_postings(repost=False):
    """B22.22 Verified postings across UT boards; the change reposts the national invitation on a second UT board."""
    rows = [
        {"id": "P1", "invitation": "CPWD/CHD/2026-27/14", "office": "in:cpwd-chd", "board": "ch-board", "verified": True},
        {"id": "P2", "invitation": "CD1/2026-27/88", "office": "ch:eng-cd1", "board": "ch-board", "verified": True},
        {"id": "P3", "invitation": "2026_DJB_298986_1", "office": "dl:djb", "board": "dl-board", "verified": True},
        {"id": "P4", "invitation": "UTL/PWD/LEH/2026-27/112", "office": "la:pwd-leh", "board": "la-board",
         "verified": True},
        {"id": "P5", "invitation": "RB/SMB/2026-27/05", "office": "jk:pwd-samba", "board": "jk-board", "verified": False},
    ]
    if repost:
        rows.append({"id": "P6", "invitation": "CPWD/CHD/2026-27/14", "office": "in:cpwd-chd", "board": "dl-board",
                     "verified": True})
    return rows


ASSIGNMENTS = [  # dated authority assignments per area; the transfer date mirrors a documented change (synthetic)
    {"area": "W-017", "authority": "gov:NDMC-N", "start": "2012-01-01", "end": "2022-05-21", "evidence": "order-A (synthetic)"},
    {"area": "W-017", "authority": "gov:MCD", "start": "2022-05-22", "end": None, "evidence": "order-B (synthetic)"},
    {"area": "N-03", "authority": "in:ndmc", "start": "2000-01-01", "end": None, "evidence": "order-C (synthetic)"},
    {"area": "C-05", "authority": "gov:MCD", "start": "2022-05-22", "end": "2023-12-31", "evidence": "order-D (synthetic)"},
    {"area": "C-05", "authority": "in:dda", "start": "2024-02-01", "end": None, "evidence": "order-E (synthetic)"},
    {"area": "C-09", "authority": "gov:MCD", "start": "2022-05-22", "end": None, "evidence": "order-F (synthetic)"},
    {"area": "C-09", "authority": "in:dda", "start": "2025-04-01", "end": None, "evidence": "order-G (synthetic)"},
]


def dated_notices(after=False):
    """B22.23 Notices with recorded authorities; the change moves J-1 from the day before the transfer to the day after."""
    return [
        {"id": "J-1", "area": "W-017", "issued_on": "2022-05-23" if after else "2022-05-21",
         "recorded_authority": "gov:NDMC-N"},
        {"id": "J-2", "area": "N-03", "issued_on": "2026-12-04", "recorded_authority": "in:ndmc"},
        {"id": "J-3", "area": "C-05", "issued_on": "2024-01-15", "recorded_authority": "gov:MCD"},
    ]


def institution_invitations(campus_moved=False):
    """B22.24 A public institution's signed invitations; the change moves INST-1's campus address onto CPWD premises."""
    campus = ("CPWD New Delhi Central Division 3 premises, Block 2, New Delhi 110003" if campus_moved
              else "Public University North campus, Block 2, New Delhi 110007")
    return [
        {"id": "INST-1", "signing_clause": "For and on behalf of Public University North, Registrar",
         "recipient_clause": "Bids shall be addressed to the Registrar, Public University North",
         "campus_address": campus},
        {"id": "INST-2", "signing_clause": "For and on behalf of Public University North, Registrar",
         "recipient_clause": "Bids shall be delivered to CPWD New Delhi Central Division 3 as deposit-work agent",
         "campus_address": "Public University North campus, Block 5, New Delhi 110007"},
    ]


def correction_channels(drop_url=False):
    """B22.25 Per-office invitation and amendment checks; the change removes DoE's local corrections URL."""
    return [
        {"office": "dl:doe", "invitation": {"ref": "2026_DOE_299200_1", "verified_on": "2026-12-05"},
         "corrections": {"url": None if drop_url else "https://doe-dl.invalid/corrigenda",
                         "proof": {"observed_on": "2026-12-06", "item": "CORR-DOE-3"}}},
        {"office": "ch:edu", "invitation": {"ref": "EDU/2026-27/09", "verified_on": "2026-12-04"},
         "corrections": {"url": "https://edu-ch.invalid/corrigenda", "proof": None}},
        {"office": "jk:jsd", "invitation": {"ref": "e-NIT No. 15 of 2026-27", "verified_on": None},
         "corrections": {"url": "https://jk-tenders.invalid/corrigenda",
                         "proof": {"observed_on": "2026-12-07", "item": "CORR-JSD-1"}}},
    ]


def group5_parts():
    """B22-5 A UT and a Punjab authority at one Chandigarh address, with identical office names and one board."""
    directory, entries = office_directory(same_name=True)
    shared = "Mini Secretariat, Sector 9, Chandigarh 160009"
    for row in directory:
        row["address"] = shared
    directory.append({"id": "PB-OFF-9", "parent": "gov:PB", "name": UT_EE2, "city": "Chandigarh", "address": shared})
    entries.append({"entry": "E4", "name": UT_EE2, "parent": "gov:PB"})
    postings = [
        {"id": "S1", "invitation": "CD1/2026-27/88", "office": "ch:eng-cd1", "board": "ch-board", "verified": True},
        {"id": "S2", "invitation": "PB/CC/2026-27/40", "office": "pb:pwd-chd", "board": "ch-board", "verified": True},
    ]
    return {"directory": directory, "entries": entries, "postings": postings,
            "institutions": institution_invitations(campus_moved=True)}


# ---------------------------------------------------------------- exit
UT_AREAS = {"DL": "gov:DL", "CH": "gov:CH", "JK": "gov:JK", "LA": "gov:LA"}
UT_CITIES = {"DL": ["New Delhi", "Delhi"], "CH": ["Chandigarh"], "JK": ["Jammu", "Srinagar", "Samba", "Kathua"],
             "LA": ["Leh", "Kargil"]}


def _sample(nid, office, city, district, basis="site-schedule"):
    return {"id": nid, "office": office, "city": city, "location": {"district": district, "basis": basis}}


def exit_parts(uncertain=False):
    """B22-exit Per-area register, local sample and two similar titles; `uncertain` adds the rollback cases."""
    sample = [
        _sample("X-DL1", "dl:djb", "New Delhi", "New Delhi"),
        _sample("X-DL2", "gov:MCD", "Delhi", "Central Delhi"),
        _sample("X-DL3", "in:cpwd-nd3", "New Delhi", "New Delhi"),
        _sample("X-DL4", "in:ndmc", "New Delhi", "New Delhi"),
        _sample("X-CH1", "ch:eng-cd1", "Chandigarh", "Chandigarh"),
        _sample("X-CH2", "gov:MCC", "Chandigarh", "Chandigarh"),
        _sample("X-CH3", "pb:pwd-chd", "Chandigarh", "Mohali"),
        _sample("X-CH4", "in:cpwd-chd", "Chandigarh", "Chandigarh"),
        _sample("X-JK1", "jk:pwd-samba", "Samba", "Samba"),
        _sample("X-JK2", "gov:MC-ANT", "Anantnag", "Anantnag"),
        _sample("X-JK3", "in:cpwd-sxr", "Srinagar", "Srinagar"),
        _sample("X-LA1", "la:pwd-leh", "Leh", "Leh"),
        _sample("X-LA2", "lahdc-k:works", "Kargil", "Kargil"),
        _sample("X-LA3", "in:cpwd-leh", "Leh", "Leh"),
    ]
    if uncertain:
        sample.append(_sample("X-JK4", "jk:pwd-jammu", "Jammu", "Jammu", "division-address"))
        sample.append(_sample("X-LA4", "la:unknown-cell", "Leh", "Leh"))
    register = {"DL": ["dl:djb", "dl:doe", "gov:MCD"], "CH": ["ch:eng-cd1", "ch:edu", "gov:MCC"],
                "JK": ["jk:pwd-samba", "jk:jsd-wd04", "gov:MC-ANT"], "LA": ["la:pwd-leh", "la:ped", "lahdc-k:works"]}
    titles = [
        {"id": "T-1", "issuer": "Municipal Corporation of Delhi", "ref": "2026_MCD_300990_1", "date": "2026-12-08",
         "title": "Road repair, Ring Road segment 4 (synthetic)"},
        {"id": "T-2", "issuer": "New Delhi Municipal Council", "ref": "2026_NDMC_302001_1", "date": "2026-12-08",
         "title": "Road Repair - Ring Road Segment 4 (synthetic)"},
    ]
    return {"register": register, "sample": sample, "titles": titles}
