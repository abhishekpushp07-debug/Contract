"""B17 synthetic fixtures modelled on the phase spec's own examples; every value here is synthetic, not observed."""
from copy import deepcopy

# Spec values (GMDC/CO/IT/FMS/01/2026-27, quotation 6793, Wind XII and GMDC dates, 158/70 codes, grants 1-108) are
# used as synthetic replicas of the GJ01-15 evidence, never as observations. Hosts use the reserved .invalid domain.
SYNTHETIC = True

# ---------------------------------------------------------------- group 1: dated Gujarat accounts (B17.01-05)
# Department headings of a 2024-25 appropriation replica: 26 departments and one legislature secretariat.
HEADINGS = [
    ("GJ-H-01", "Agriculture, Farmers Welfare and Co-operation Department", "department"),
    ("GJ-H-02", "Climate Change Department", "department"),
    ("GJ-H-03", "Education Department", "department"),
    ("GJ-H-04", "Energy and Petrochemicals Department", "department"),
    ("GJ-H-05", "Finance Department", "department"),
    ("GJ-H-06", "Food, Civil Supplies and Consumer Affairs Department", "department"),
    ("GJ-H-07", "Forests and Environment Department", "department"),
    ("GJ-H-08", "General Administration Department", "department"),
    ("GJ-H-09", "Health and Family Welfare Department", "department"),
    ("GJ-H-10", "Home Department", "department"),
    ("GJ-H-11", "Industries and Mines Department", "department"),
    ("GJ-H-12", "Information and Broadcasting Department", "department"),
    ("GJ-H-13", "Labour, Skill Development and Employment Department", "department"),
    ("GJ-H-14", "Legal Department", "department"),
    ("GJ-H-15", "Legislative and Parliamentary Affairs Department", "department"),
    ("GJ-H-16", "Narmada, Water Resources, Water Supply and Kalpsar Department", "department"),
    ("GJ-H-17", "Panchayats, Rural Housing and Rural Development Department", "department"),
    ("GJ-H-18", "Ports and Transport Department", "department"),
    ("GJ-H-19", "Revenue Department", "department"),
    ("GJ-H-20", "Roads and Buildings Department", "department"),
    ("GJ-H-21", "Science and Technology Department", "department"),
    ("GJ-H-22", "Social Justice and Empowerment Department", "department"),
    ("GJ-H-23", "Sports, Youth and Cultural Activities Department", "department"),
    ("GJ-H-24", "Tribal Development Department", "department"),
    ("GJ-H-25", "Urban Development and Urban Housing Department", "department"),
    ("GJ-H-26", "Women and Child Development Department", "department"),
    ("GJ-H-27", "Gujarat Legislature Secretariat", "legislature"),
]
# Synthetic grant counts per heading (sum 108); grants are numbered in heading order.
GRANT_SIZES = {"GJ-H-27": 1, "GJ-H-05": 5, "GJ-H-10": 5, "GJ-H-20": 5}
ROWS_PER_PAGE = 12


def grant_rows(replace=None):
    """B17.01 Grant rows by page and position; 93 is printed after 95. `replace` = (old, new) renumbers one row."""
    numbered, n = [], 0
    for hid, name, kind in HEADINGS:
        for _ in range(GRANT_SIZES.get(hid, 4)):
            n += 1
            numbered.append({"grant": n, "heading_id": hid, "heading": name, "kind": kind})
    order = [g for g in numbered if g["grant"] != 93]
    order.insert(next(i for i, g in enumerate(order) if g["grant"] == 95) + 1, numbered[92])
    rows = []
    for i, g in enumerate(order):
        row = dict(g, page=i // ROWS_PER_PAGE + 1, position=i % ROWS_PER_PAGE + 1)
        if replace and row["grant"] == replace[0]:
            row["grant"] = replace[1]
        rows.append(row)
    return rows


ORDER = "SYN-GAD-ALLOC-%s"
ALLOCATION_ORDERS = [
    {"order": ORDER % "2025-03", "para": "4", "kind": "split", "from": ["GJ-H-16"], "effective": "2025-06-01",
     "to": [{"id": "GJ-N-02", "name": "Narmada, Water Resources and Kalpsar Department"},
            {"id": "GJ-N-03", "name": "Water Supply Department"}]},
    {"order": ORDER % "2025-01", "para": "2", "kind": "rename", "from": ["GJ-H-21"], "effective": "2025-04-01",
     "to": [{"id": "GJ-N-01", "name": "Science, Technology and Innovation Department"}]},
    {"order": ORDER % "2025-07", "para": "3", "kind": "merger", "from": ["GJ-H-14", "GJ-H-15"],
     "effective": "2025-09-15", "to": [{"id": "GJ-N-04", "name": "Legal and Legislative Affairs Department"}]},
    {"order": ORDER % "2026-01", "para": "6", "kind": "addition", "from": [], "effective": "2026-01-01",
     "to": [{"id": "GJ-N-05", "name": "Digital Governance Department"}]},
]
UNLISTED_DIRECTORY_NAME = "Office of the Chief Electoral Officer"


def baseline_headings():
    return [{"id": hid, "name": name, "kind": kind} for hid, name, kind in HEADINGS]


def allocation_orders(drop_split_date=False):
    """B17.02 Dated allocation orders; the change removes the split's effective date."""
    orders = deepcopy(ALLOCATION_ORDERS)
    if drop_split_date:
        orders[0]["effective"] = None
    return orders


def gad_directory():
    """B17.02 Current directory names: every current heading plus one office that is not an appropriation heading."""
    changed = {"GJ-H-14", "GJ-H-15", "GJ-H-16", "GJ-H-21"}
    names = [name for hid, name, _ in HEADINGS if hid not in changed]
    names += [t["name"] for o in ALLOCATION_ORDERS for t in o["to"]]
    return {"as_of": "2026-11-30", "names": sorted(names + [UNLISTED_DIRECTORY_NAME])}


SUBSIDIARIES = [
    ("GUVNL", "Gujarat Urja Vikas Nigam Limited", "corporation", "GJ-H-04"),
    ("GSECL", "Gujarat State Electricity Corporation Limited", "corporation", "GUVNL"),
    ("GETCO", "Gujarat Energy Transmission Corporation Limited", "corporation", "GUVNL"),
    ("DGVCL", "Dakshin Gujarat Vij Company Limited", "corporation", "GUVNL"),
    ("MGVCL", "Madhya Gujarat Vij Company Limited", "corporation", "GUVNL"),
    ("PGVCL", "Paschim Gujarat Vij Company Limited", "corporation", "GUVNL"),
    ("UGVCL", "Uttar Gujarat Vij Company Limited", "corporation", "GUVNL"),
    ("GMDC", "Gujarat Mineral Development Corporation Limited", "corporation", "GJ-H-11"),
    ("GIDC", "Gujarat Industrial Development Corporation", "corporation", "GJ-H-11"),
    ("GPCB", "Gujarat Pollution Control Board", "board", "GJ-H-07"),
    ("GMB", "Gujarat Maritime Board", "board", "GJ-H-18"),
    ("GSRTC", "Gujarat State Road Transport Corporation", "corporation", "GJ-H-18"),
    ("SSNNL", "Sardar Sarovar Narmada Nigam Limited", "corporation", "GJ-H-16"),
    ("GLPC-SYN", "Synthetic rural livelihood mission", "mission", "GJ-H-17"),
    ("GCERT", "Gujarat Council of Educational Research and Training", "society", "GJ-H-03"),
    ("GCRI", "Gujarat Cancer and Research Institute", "autonomous", "GJ-H-09"),
]
CHARTS = {
    "GJ-H-04": {"url": "https://energy.syn-gujarat.invalid/org-chart.pdf", "date": "2026-04-01"},
    "GJ-H-11": {"url": "https://imd.syn-gujarat.invalid/organisation.pdf", "date": "2026-03-15"},
    "GJ-H-18": {"url": "https://ports.syn-gujarat.invalid/structure.pdf", "date": "2025-11-20"},
    "GUVNL": {"url": "https://guvnl.syn-gujarat.invalid/group-structure.pdf", "date": "2026-05-10"},
}
GROUP_SIZES = {"GUVNL": 6}


def subsidiaries(collide=None):
    """B17.03 Subsidiary rows; the change gives one subsidiary the GUVNL parent's own ID."""
    rows = [{"id": sid, "name": name, "type": kind, "parent": parent} for sid, name, kind, parent in SUBSIDIARIES]
    if collide:
        rows = [dict(r, id="GUVNL") if r["id"] == collide else r for r in rows]
    return rows


# Public works (VLC) and forest office codes: 158 and 70 in the replica baseline.
OFFICE_BASELINE = {"VLC": 158, "FOREST": 70}
DISTRICTS = [("AHM", "Ahmedabad"), ("SRT", "Surat"), ("VAD", "Vadodara"), ("RJT", "Rajkot"), ("DNG", "Dang"),
             ("KUT", "Kutch")]
CITY_OF = {"AHM": "Ahmedabad", "SRT": "Surat", "VAD": "Vadodara", "RJT": "Rajkot", "DNG": "Ahwa"}
FOREST_CIRCLES = 9


def office_rows(cast_001=False):
    """B17.04 Office rows with literal codes; the change casts VLC 001 to an integer before import."""
    rows = []
    special = {
        "001": ("Capital Project Division No. 1 (synthetic)", "Capital Projects", "Gandhinagar capital area",
                "Gandhinagar", "AHM"),
        "D-54": ("City Roads Division (synthetic)", "City Works", "Ahmedabad city", "Ahmedabad", "AHM"),
        "D-89": ("District Panchayat Roads Division (synthetic)", "District Works", "Ahmedabad district",
                 "Ahmedabad", "AHM"),
    }
    codes = ["%03d" % n for n in range(1, 151)] + ["D-12", "D-23", "D-31", "D-47", "D-54", "D-62", "D-75", "D-89"]
    for i, code in enumerate(codes):
        if code in special:
            office, division, jurisdiction, city, district = special[code]
        else:
            district = DISTRICTS[i % 5][0]
            office, division = "Works Sub-division %s (synthetic)" % code, "Works Division %d" % (i % 12 + 1)
            jurisdiction, city = "%s works area %d" % (CITY_OF[district], i % 4 + 1), CITY_OF[district]
        imported = 1 if cast_001 and code == "001" else code
        rows.append({"system": "VLC", "code": imported, "source_text": code, "office": office, "division": division,
                     "jurisdiction": jurisdiction, "postal_city": city, "district": district})
    rows.append({"system": "FOREST", "code": "GO-1", "source_text": "GO-1", "office": "Forest head office (synthetic)",
                 "division": "Head of Forest Force", "jurisdiction": "Gujarat State", "postal_city": "Gandhinagar",
                 "district": "AHM"})
    for c in range(1, FOREST_CIRCLES + 1):
        district = DISTRICTS[c % 5][0]
        rows.append({"system": "FOREST", "code": "CIR-%02d" % c, "source_text": "CIR-%02d" % c,
                     "office": "Forest Circle %02d (synthetic)" % c, "division": "Circle %02d" % c,
                     "jurisdiction": "Circle %02d territory" % c, "postal_city": CITY_OF[district],
                     "district": district})
    for d in range(1, 61):
        circle = (d - 1) % FOREST_CIRCLES + 1
        district = DISTRICTS[d % 5][0]
        rows.append({"system": "FOREST", "code": "DIV-%02d" % d, "source_text": "DIV-%02d" % d,
                     "office": "Forest Division %02d (synthetic)" % d, "division": "Circle %02d" % circle,
                     "jurisdiction": "Division %02d range" % d, "postal_city": CITY_OF[district],
                     "district": district})
    return rows


def district_rows():
    """B17.05 District pages: Dang has no archive and Kutch has no mapped offices in the synthetic register."""
    out = []
    for code, name in DISTRICTS:
        out.append({"id": "DIST-" + code, "code": code, "name": name,
                    "notice_page": "https://%s.syn-gujarat.invalid/tenders" % code.lower(),
                    "archive": None if code == "DNG" else "https://%s.syn-gujarat.invalid/tenders/archive"
                    % code.lower()})
    return out


LOCAL_BODIES = [
    {"id": "ISS-AMC", "name": "Ahmedabad Municipal Corporation", "kind": "municipal-corporation", "district": "AHM",
     "parent": "DIST-AHM", "aliases": ["AMC", "Ahmedabad Municipal Corporation"]},
    {"id": "ISS-SMC", "name": "Surat Municipal Corporation", "kind": "municipal-corporation", "district": "SRT",
     "parent": "DIST-SRT", "aliases": ["SMC", "Surat Municipal Corporation"]},
    {"id": "ISS-VMC", "name": "Vadodara Municipal Corporation", "kind": "municipal-corporation", "district": "VAD",
     "parent": "DIST-VAD", "aliases": ["VMC"]},
    {"id": "ISS-DP-SRT", "name": "Surat District Panchayat", "kind": "district-panchayat", "district": "SRT",
     "parent": "DIST-SRT", "aliases": ["District Panchayat, Surat"]},
    {"id": "ISS-TP-OLP", "name": "Olpad Taluka Panchayat", "kind": "taluka-panchayat", "district": "SRT",
     "parent": "ISS-DP-SRT", "aliases": ["Taluka Panchayat, Olpad"]},
    {"id": "ISS-SMIMER", "name": "Surat Municipal Institute of Medical Education and Research", "kind": "institution",
     "district": "SRT", "parent": "ISS-SMC", "aliases": ["SMIMER", "SMIMER, Surat"]},
    {"id": "ISS-SVP", "name": "Synthetic municipal hospital, Ahmedabad", "kind": "institution", "district": "AHM",
     "parent": "ISS-AMC", "aliases": ["Municipal hospital, Ahmedabad (synthetic)"]},
]


def local_bodies():
    rows = deepcopy(LOCAL_BODIES)
    for r in rows:
        slug = r["id"][4:].lower()
        r["current_url"] = "https://%s.syn-gujarat.invalid/tenders" % slug
        r["archive_url"] = "https://%s.syn-gujarat.invalid/tenders/archive" % slug
    return rows


def local_notices(smimer_issuer="ISS-SMIMER"):
    """B17.05 Notices with a printed issuer label and an assigned issuer ID; the change reassigns the SMIMER one."""
    return [
        {"id": "N-SMC-W3", "issuer_label": "Surat Municipal Corporation", "issuer_id": "ISS-SMC"},
        {"id": "N-SMC-W4", "issuer_label": "SMC", "issuer_id": "ISS-SMC"},
        {"id": "N-SMIMER-Q6793", "issuer_label": "SMIMER, Surat", "issuer_id": smimer_issuer},
        {"id": "N-AMC-0412", "issuer_label": "Ahmedabad Municipal Corporation", "issuer_id": "ISS-AMC"},
        {"id": "N-TP-OLP-07", "issuer_label": "Taluka Panchayat, Olpad", "issuer_id": "ISS-TP-OLP"},
    ]


WORKS_NOTICES = [  # B17-1 synthetic notices citing the city and district works division codes
    {"id": "N-RB-CITY-01", "office_code": "D-54", "system": "VLC", "postal_city": "Ahmedabad"},
    {"id": "N-RB-DIST-01", "office_code": "D-89", "system": "VLC", "postal_city": "Ahmedabad"},
    {"id": "N-RB-CAP-01", "office_code": "001", "system": "VLC", "postal_city": "Gandhinagar"},
]

# ---------------------------------------------------------------- group 2: nProcure tenants (B17.06-10)
STATE_HOST, GMDC_HOST, SMC_HOST = "tender.nprocure.invalid", "gmdctender.nprocure.invalid", "smctender.nprocure.invalid"
OBSERVED = "2026-12-10T10:00"
GMDC_REF = "GMDC/CO/IT/FMS/01/2026-27"
STATE_REF, SMC_REF = "SYN-RNB/2026-27/14", "SMC/SYN/ENG/12/2026-27"

BIDS = [
    {"id": "BID-RNB-14", "buyer": "Roads and Buildings Department",
     "clause": "Bids shall be submitted online only on https://tender.nprocure.invalid/ before the due date."},
    {"id": "BID-NWR-02", "buyer": "Narmada, Water Resources and Kalpsar Department",
     "clause": "Online submission through https://tender.nprocure.invalid/nprocure/bids is mandatory."},
    {"id": "BID-GMDC-FMS3", "buyer": "GMDC",
     "clause": "The price bid shall be submitted online at https://gmdctender.nprocure.invalid/ and the technical "
               "bid in physical form at the corporate office."},
    {"id": "BID-SMC-W3", "buyer": "Surat Municipal Corporation",
     "clause": "Bidders must upload their offers on https://SMCTender.nprocure.invalid/ within the time limit."},
]


def probes(down=None):
    """B17.06 Synthetic per-host responses; the change returns 503 for one host only."""
    out = {h: {"status": 200, "observed": OBSERVED} for h in (STATE_HOST, GMDC_HOST, SMC_HOST)}
    if down:
        out[down] = {"status": 503, "observed": OBSERVED}
    return out


TENANTS = [{"id": "tender", "host": STATE_HOST, "first": "p1", "declared_pages": 2},
           {"id": "gmdctender", "host": GMDC_HOST, "first": "p1", "declared_pages": 3},
           {"id": "smctender", "host": SMC_HOST, "first": "p1", "declared_pages": 2}]
_ORG = {
    "tender": [[("ORG-RNB", None, "Roads and Buildings Department", ["R&B Department"]),
                ("ORG-RNB-CE", "ORG-RNB", "Chief Engineer (synthetic)", []),
                ("ORG-RNB-D54", "ORG-RNB-CE", "City Roads Division (synthetic)", ["R&B City Dn"])],
               [("ORG-NWR", None, "Narmada, Water Resources and Kalpsar Department", ["NWRWS"]),
                ("ORG-NWR-SE2", "ORG-NWR", "Superintending Engineer 2 (synthetic)", [])]],
    "gmdctender": [[("GMDC-HO", None, "GMDC Head Office", ["GMDC Ltd"]),
                    ("GMDC-CO-IT", "GMDC-HO", "Corporate Office IT (synthetic)", ["CO-IT"])],
                   [("GMDC-PROJ", "GMDC-HO", "Projects (synthetic)", []),
                    ("GMDC-PROJ-KUT", "GMDC-PROJ", "Kutch project office (synthetic)", ["Kutch project"])],
                   [("GMDC-PROJ-BHV", "GMDC-PROJ", "Bhavnagar project office (synthetic)", []),
                    ("GMDC-PROJ-PAN", "GMDC-PROJ", "Panandhro project office (synthetic)", ["Panandhro"])]],
    "smctender": [[("SMC-HO", None, "Surat Municipal Corporation", ["SMC"]),
                   ("SMC-ENG", "SMC-HO", "Engineering wing (synthetic)", [])],
                  [("SMC-SMIMER", "SMC-HO", "SMIMER (synthetic office)", ["SMIMER"])]],
}


def org_pages(drop=None):
    """B17.07 Office-list pages per tenant with next cursors; `drop` = (tenant, cursor) removes one capture."""
    pages = {}
    for tenant, chunks in _ORG.items():
        for i, chunk in enumerate(chunks, 1):
            cursor = "p%d" % i
            if drop == (tenant, cursor):
                continue
            pages[(tenant, cursor)] = {"cursor": cursor, "next": "p%d" % (i + 1) if i < len(chunks) else None,
                                       "retrieved": "2026-12-10",
                                       "offices": [{"id": o, "parent": p, "name": n, "aliases": a}
                                                   for o, p, n, a in chunk]}
    return pages


def retrieval_log():
    return [{"tenant": t, "cursor": "p%d" % i, "status": 200, "retrieved": "2026-12-10"}
            for t, chunks in _ORG.items() for i in range(1, len(chunks) + 1)]


def org_terms():
    """B17.07 Synthetic usage terms per tenant host allowing extraction of the public organisation list."""
    snaps = []
    for t in TENANTS:
        origin = "https://" + t["host"]
        snaps.append({"id": "terms-" + t["id"], "origin": origin, "url": origin + "/terms",
                      "observed_at": "2026-12-01T00:00:00Z", "evidence": "synthetic terms page, para 3",
                      "rules": [{"id": "allow-org-" + t["id"], "action": "extract", "path": "/org/",
                                 "owner": t["id"], "class": "notice", "effect": "allow",
                                 "start": "2026-11-01T00:00:00Z", "end": "2027-11-01T00:00:00Z"}]})
    return {"snapshots": snaps}


CROSS_DEPARTMENTS = ["GJ-H-04", "GJ-H-09", "GJ-H-11", "GJ-H-20", "GJ-H-24", "GJ-H-25", "GJ-N-02"]  # current IDs
CROSS_BUYERS = [{"id": "B-GUVNL", "department": "GJ-H-04"}, {"id": "B-GCRI", "department": "GJ-H-09"},
                {"id": "B-GMDC", "department": "GJ-H-11"}, {"id": "B-RNB-D54", "department": "GJ-H-20"},
                {"id": "B-SMC", "department": "GJ-H-25"}]
AGENT_GIL = ("AG-GIL", "Gujarat Informatics Limited")


def channel_routes(add_agent_only=False):
    """B17.08 Buyer-to-channel rows with separate principal and agent IDs; the change adds an agent-only GeM row."""
    rows = [
        {"id": "R1", "channel": "nprocure:tender", "principal": "GJ-H-20", "agent": None, "verified": True},
        {"id": "R2", "channel": "nprocure:tender", "principal": "B-RNB-D54", "agent": None, "verified": True},
        {"id": "R3", "channel": "nprocure:gmdctender", "principal": "B-GMDC", "agent": None, "verified": True},
        {"id": "R4", "channel": "gem", "principal": "GJ-H-09", "agent": AGENT_GIL[0], "agent_name": AGENT_GIL[1],
         "verified": True},
        {"id": "R5", "channel": "company-site", "principal": "B-GUVNL", "agent": None, "verified": True},
        {"id": "R6", "channel": "gem", "principal": "GJ-H-24", "agent": AGENT_GIL[0], "agent_name": AGENT_GIL[1],
         "verified": False},
        {"id": "R7", "channel": "nprocure:smctender", "principal": "B-SMC", "agent": None, "verified": True},
    ]
    if add_agent_only:
        rows.append({"id": "R8", "channel": "gem", "principal": None, "agent": AGENT_GIL[0],
                     "agent_name": "Gujarat Informatics Ltd.", "verified": True})
    return rows


def _file(label, ref):
    return ("%s\n%s\nsynthetic replica for offline tests\n" % (label, ref)).encode()


SEARCH = {
    STATE_HOST: {"status": 200, "results": [{"result_id": "41257", "ref": STATE_REF,
                                             "detail": "https://tender.nprocure.invalid/detail/41257"}]},
    GMDC_HOST: {"status": 200, "results": [{"result_id": "8812", "ref": GMDC_REF,
                                            "detail": "https://gmdctender.nprocure.invalid/detail/8812"}]},
    SMC_HOST: {"status": 200, "results": [{"result_id": "8812", "ref": SMC_REF,
                                           "detail": "https://smctender.nprocure.invalid/detail/8812"}]},
}
DETAILS = {
    "https://tender.nprocure.invalid/detail/41257": {
        "status": 200, "result_id": "41257", "ref": STATE_REF, "issuer": "Roads and Buildings Department",
        "files": [("NIT.pdf", _file("NIT", STATE_REF))], "amendments": []},
    "https://gmdctender.nprocure.invalid/detail/8812": {
        "status": 200, "result_id": "8812", "ref": GMDC_REF, "issuer": "GMDC",
        "files": [("RFP.pdf", _file("RFP", GMDC_REF))] + [("Corrigendum-%s.pdf" % n, _file("Corrigendum " + n, GMDC_REF))
                                                         for n in ("I", "II", "III")],
        "amendments": ["I", "II", "III"]},
    "https://smctender.nprocure.invalid/detail/8812": {
        "status": 200, "result_id": "8812", "ref": SMC_REF, "issuer": "Surat Municipal Corporation",
        "files": [("Work-3.pdf", _file("Work 3", SMC_REF))], "amendments": []},
}
TRACE_CASES = [(STATE_HOST, STATE_REF), (GMDC_HOST, GMDC_REF), (SMC_HOST, SMC_REF)]


def search_pages(swap_detail=False, down=None):
    """B17.09 Search pages per host; the change points GMDC's result at Surat's detail page with the same numeric ID."""
    out = deepcopy(SEARCH)
    if swap_detail:
        out[GMDC_HOST]["results"][0]["detail"] = "https://smctender.nprocure.invalid/detail/8812"
    if down:
        out[down] = {"status": 503, "results": []}
    return out


def gmdc_fms3(technical_online=False):
    """B17.10 GMDC FMS III envelopes after Corrigendum III: online price and physical technical, both 18:00 12 Jan 2027."""
    tech = {"envelope": "technical", "delivery": "online" if technical_online else "physical",
            "closes": "2027-01-12T18:00", "where": "https://gmdctender.nprocure.invalid/" if technical_online
            else "GMDC corporate office (synthetic address)", "source": "Corrigendum III para 2"}
    return {"ref": GMDC_REF, "title": "FMS III (synthetic replica)", "governing": "Corrigendum III",
            "envelopes": [{"envelope": "price", "delivery": "online", "closes": "2027-01-12T18:00",
                           "where": "https://gmdctender.nprocure.invalid/", "source": "Corrigendum III para 2"}, tech]}

# ---------------------------------------------------------------- group 3: off-portal buyers (B17.11-15)
GMDC_SITE = "https://gmdc.syn-gujarat.invalid/tenders/fms3/"
GMDC_DOCS = [("RFP", "rfp.pdf"), ("Corrigendum I", "corr-1.pdf"), ("Corrigendum II", "corr-2.pdf"),
             ("Corrigendum III", "corr-3.pdf")]


def gmdc_listing():
    """B17.11 The company's own listing for the GMDC reference with its four linked files."""
    return {"company": "GMDC", "ref": GMDC_REF, "publication": "company-site", "listed_at": "2026-12-20T10:00",
            "files": [{"label": label, "url": GMDC_SITE + name} for label, name in GMDC_DOCS]}


def gmdc_files(corr2_is_copy_of_1=False):
    """B17.11 Linked file bytes by URL; the change serves Corrigendum I's bytes at Corrigendum II's URL."""
    out = {GMDC_SITE + name: _file(label, GMDC_REF) for label, name in GMDC_DOCS}
    if corr2_is_copy_of_1:
        out[GMDC_SITE + "corr-2.pdf"] = out[GMDC_SITE + "corr-1.pdf"]
    return out


GUVNL_SITE, BET_SITE = "https://guvnl.syn-gujarat.invalid", "https://bharat-electronictender.invalid"
PUBLISHERS = {"guvnl.syn-gujarat.invalid": "GUVNL", "gmdc.syn-gujarat.invalid": "GMDC"}
SUBMISSION_SERVICES = {"bharat-electronictender.invalid": "Bharat Electronic Tender",
                       GMDC_HOST: "nProcure (GMDC tenant)"}
EXPECTED_PARAMS = {"GSECL": {"compcode": "90"}}


def energy_rows(strip_compcode=False):
    """B17.12 Company publication and submission URLs; the change strips compcode=90 from the GSECL listing."""
    gsecl = GUVNL_SITE + ("/tenders/list?sid=77c2" if strip_compcode else "/tenders/list?compcode=90&sid=77c2")
    return [
        {"buyer": "GUVNL", "notice": "GUVNL tender list", "publisher": GUVNL_SITE + "/tenders/list?sid=a81f",
         "submission": None},
        {"buyer": "GSECL", "notice": "GSECL tender list", "publisher": gsecl, "submission": None},
        {"buyer": "GUVNL", "notice": "Wind XII", "publisher": GUVNL_SITE + "/re/wind-phase-xii",
         "submission": BET_SITE + "/tenders/guvnl"},
        {"buyer": "GMDC", "notice": "FMS III", "publisher": "https://gmdc.syn-gujarat.invalid/tenders",
         "submission": "https://gmdctender.nprocure.invalid/"},
    ]


def re_notices(drebp_capacity=250):
    """B17.13 Renewable energy items; the change gives the DREBP policy item the wind tenders' 500 MW."""
    return [
        {"id": "RE-W11", "buyer": "GUVNL", "technology": "wind", "capacity_mw": 500,
         "title": "Request for Selection for 500 MW Wind Power Projects (Phase XI) (synthetic)",
         "operative": "GUVNL invites bids from eligible bidders for supply of power from 500 MW wind projects."},
        {"id": "RE-W12", "buyer": "GUVNL", "technology": "wind", "capacity_mw": 500,
         "title": "Request for Selection for 500 MW Wind Power Projects (Phase-XII) (synthetic)",
         "operative": "GUVNL hereby invites e-bids for procurement of power from 500 MW grid-connected wind projects."},
        {"id": "RE-W12-A1", "buyer": "GUVNL", "technology": "wind", "capacity_mw": 500,
         "title": "Amendment-1 to RfS for 500 MW Wind Power Projects (Phase-XII) (synthetic)",
         "operative": "The bid submission and opening dates stand revised as below."},
        {"id": "RE-DREBP", "buyer": "GUVNL", "technology": "wind", "capacity_mw": drebp_capacity,
         "title": "DREBP policy announcement (synthetic)",
         "operative": "The State notifies the DREBP framework; eligible entities may register under the policy."},
    ]


SURAT_LINES = [
    {"page": 1, "line": 4, "original": "કામ નં. ૩ : રસ્તાનું રિસરફેસિંગ કામ, ઓનલાઇન બિડ તા. ૧૫/૧૨/૨૦૨૬ ના ૧૮:૦૦ કલાક સુધી",
     "translation": "Work No. 3: road resurfacing work, online bid by 15/12/2026 18:00 hrs (synthetic)"},
    {"page": 1, "line": 5, "original": "કામ નં. ૪ : ગટર લાઇનનું કામ, ઓનલાઇન બિડ તા. ૧૬/૧૨/૨૦૨૬ ના ૧૮:૦૦ કલાક સુધી",
     "translation": "Work No. 4: drainage line work, online bid by 16/12/2026 18:00 hrs (synthetic)"},
    {"page": 2, "line": 2,
     "original": "ક્વોટેશન નં. ૬૭૯૩ : સ્મીમેર માટે તબીબી સાધન ખરીદી, ભાવપત્રક ટપાલ દ્વારા તા. ૧૮/૧૨/૨૦૨૬ સુધીમાં મળવા જોઈએ",
     "translation": "Quotation No. 6793: medical equipment for SMIMER; quotations must reach by post by 18/12/2026 "
                    "(synthetic)"},
]


def surat_extracted(midnight=False):
    """B17.14 Structured rows from the translation stage; the change inserts 00:00 as quotation 6793's receipt time."""
    return [
        {"page": 1, "line": 4, "kind": "work", "number": "3",
         "receipt": {"mode": "online", "date": "2026-12-15", "time": "18:00"}},
        {"page": 1, "line": 5, "kind": "work", "number": "4",
         "receipt": {"mode": "online", "date": "2026-12-16", "time": "18:00"}},
        {"page": 2, "line": 2, "kind": "quotation", "number": "6793",
         "receipt": {"mode": "post", "date": "2026-12-18", "time": "00:00" if midnight else None}},
    ]


AHM_PAGE = "https://ahm.syn-gujarat.invalid/tenders"
AHM_ARCHIVE = AHM_PAGE + "/archive"


def _pdf_text(title):
    from pdftext.fixtures import pdf  # reuse the repository's synthetic PDF builder
    return pdf([{"runs": [(60, 700, title)]}])


def _pdf_image():
    from pdftext.fixtures import pdf
    return pdf([{"image": (60, 400, 200, 200, 8, 8, bytes(range(64)))}])


def ahmedabad_responses(image_only=False, current_rows=()):
    """B17.15 Current list, archive and attachments; the change serves an image-only PDF from the archive."""
    return {
        AHM_PAGE: {"status": 200, "rows": list(current_rows), "empty_marker": "No tenders are currently available.",
                   "archive": AHM_ARCHIVE},
        AHM_ARCHIVE: {"status": 200, "rows": [
            {"title": "Supply of office furniture (synthetic)", "file": AHM_PAGE + "/files/a-101.pdf"},
            {"title": "Repair of collectorate building (synthetic)", "file": AHM_PAGE + "/files/a-102.pdf"}]},
        AHM_PAGE + "/files/a-101.pdf": {"status": 200, "body": _pdf_text("Supply of office furniture")},
        AHM_PAGE + "/files/a-102.pdf": {"status": 200, "body": _pdf_image() if image_only
                                        else _pdf_text("Repair of collectorate building")},
    }

# ---------------------------------------------------------------- group 4: online and paper terms (B17.16-20)
def surat_versions(reuse_for_work4=False):
    """B17.16 Surat works 3, 4 and 5 (work 5 re-attempted); the change gives work 4 work 3's date and reference."""
    rows = [
        {"issuer": "SMC", "ref": "SMC/SYN/ENG/12/2026-27", "attempt": 1, "work": "3", "date": "2026-12-01",
         "requirement": "REQ-SMC-W3"},
        {"issuer": "SMC", "ref": "SMC/SYN/ENG/13/2026-27", "attempt": 1, "work": "4", "date": "2026-12-03",
         "requirement": "REQ-SMC-W4"},
        {"issuer": "SMC", "ref": "SMC/SYN/ENG/12/2026-27", "attempt": 1, "work": "5", "date": "2026-12-01",
         "requirement": "REQ-SMC-W5"},
        {"issuer": "SMC", "ref": "SMC/SYN/ENG/19/2026-27", "attempt": 2, "work": "5", "date": "2026-12-10",
         "requirement": "REQ-SMC-W5"},
    ]
    if reuse_for_work4:
        rows[1].update(ref=rows[0]["ref"], date=rows[0]["date"])
    return rows


WIND_ID = "SYN-GUVNL-WIND-XII-2026"


def copies(buyer_on_portal="GUVNL", phase_on_portal="XII"):
    """B17.17 Issuer and portal copies keyed by verified tender ID; the change alters the buyer on the portal copy."""
    signed_wind, signed_gmdc = "9f1c" * 16, "4be0" * 16
    return [
        {"source": GUVNL_SITE + "/re/wind-phase-xii", "tender_id": WIND_ID, "id_verified": True, "issuer": "GUVNL",
         "buyer": "GUVNL", "phase": "XII", "signed_sha": signed_wind},
        {"source": BET_SITE + "/tenders/guvnl/xii", "tender_id": WIND_ID, "id_verified": True, "issuer": "GUVNL",
         "buyer": buyer_on_portal, "phase": phase_on_portal, "signed_sha": signed_wind},
        {"source": "https://gmdc.syn-gujarat.invalid/tenders", "tender_id": GMDC_REF, "id_verified": True,
         "issuer": "GMDC", "buyer": "GMDC", "phase": "FMS III", "signed_sha": signed_gmdc},
        {"source": "https://gmdctender.nprocure.invalid/detail/8812", "tender_id": GMDC_REF, "id_verified": True,
         "issuer": "GMDC", "buyer": "GMDC", "phase": "FMS III", "signed_sha": signed_gmdc},
    ]


GMDC_RFP = {"ref": GMDC_REF, "fields": {"prebid": "2026-11-10T11:00", "bid_due": "2026-11-27T18:00",
                                        "opening": "2026-11-28T15:00"}}
GMDC_AMENDMENTS = [
    {"number": "I", "changes": {"prebid": "2026-11-13T11:00"}},
    {"number": "II", "changes": {"bid_due": "2026-12-11T18:00", "opening": "2026-12-12T15:00"}},
    {"number": "III", "changes": {"bid_due": "2027-01-12T18:00", "opening": "2027-01-13T15:00"}},
]

WIND_PAGE = GUVNL_SITE + "/re/wind-phase-xii"
WIND_PRIOR = {"online_submission": "2026-12-03", "paper_submission": "2026-12-05", "opening": "2026-12-07"}
WIND_META = {"page": WIND_PAGE, "listing_expiry": "2028-03-31"}
LISTING_END_LINE = "This notice will remain listed on the website till 31.03.2028."


def wind_amendment(append_listing_end=False):
    """B17.19 Wind XII amendment lines (synthetic wording with the spec's dates); the change appends the 2028 list end."""
    lines = ["Amendment-1 to RfS for 500 MW Wind Power Projects (Phase-XII) (synthetic replica)",
             "Last date and time for online bid submission: 17.12.2026",
             "Last date for physical submission of bid processing fee and EMD documents: 19.12.2026",
             "Opening of techno-commercial bids: 21.12.2026",
             "All other terms and conditions of the RfS remain unchanged."]
    return lines + ([LISTING_END_LINE] if append_listing_end else [])


def status_fetches(drop_live=False):
    """B17.20 Two synthetic fetches of one listing; the change removes live tender T-103 without any cancellation."""
    first = {"at": "2026-12-12", "listing": {
        "T-101": {"files": {"nit.pdf": b"T-101 NIT v1 (synthetic)"}, "text": "Tender for supply of pumps (synthetic)"},
        "T-102": {"files": {"nit.pdf": b"T-102 NIT v1 (synthetic)"}, "text": "Tender for lining works (synthetic)"},
        "T-103": {"files": {"nit.pdf": b"T-103 NIT v1 (synthetic)"}, "text": "Tender for desilting (synthetic)"},
        "T-104": {"files": {"nit.pdf": b"T-104 NIT v1 (synthetic)"}, "text": "Tender for fencing (synthetic)"}}}
    second = {"at": "2026-12-15", "listing": {
        "T-101": {"files": {"nit.pdf": b"T-101 NIT v2 revised BOQ (synthetic)"},
                  "text": "Tender for supply of pumps (synthetic)"},
        "T-102": {"files": {"nit.pdf": b"T-102 NIT v1 (synthetic)"},
                  "text": "This tender is cancelled vide order SYN-11 (synthetic)"},
        "T-103": {"files": {"nit.pdf": b"T-103 NIT v1 (synthetic)"}, "text": "Tender for desilting (synthetic)"},
        "T-104": {"files": {"nit.pdf": b"T-104 NIT v1 (synthetic)"},
                  "text": "Letter of acceptance issued; tender awarded (synthetic)"},
        "T-105": {"files": {"nit.pdf": b"T-105 NIT v1 (synthetic)"},
                  "text": "Fresh invitation for the work of T-102 (synthetic)"}}}
    if drop_live:
        del second["listing"]["T-103"]
    return [first, second]

# ---------------------------------------------------------------- group 5: Gujarat omissions (B17.21-25)
FOREST_BUYERS = [{"id": "FC-CIR-%02d" % c, "department": "GJ-H-07"} for c in range(1, FOREST_CIRCLES + 1)]
COVERAGE_REGISTERS = {
    "department": {"as_of": "2026-11-30", "ids": sorted(CROSS_DEPARTMENTS + ["GJ-H-07"])},
    "buyer": {"as_of": "2026-11-30", "rows": CROSS_BUYERS + FOREST_BUYERS},
    "local_body": {"as_of": "2026-11-30", "ids": ["ISS-AMC", "ISS-DP-SRT", "ISS-SMC", "ISS-SMIMER", "ISS-TP-OLP",
                                                  "ISS-VMC"]},
    "channel": {"as_of": "2026-12-01", "ids": ["bet", "gem", "gmdctender", "guvnl-site", "smctender", "tender"]},
}
COVERAGE_EXCEPTIONS = {"GJ-N-02": {"reason": "route under owner review", "signed": "SYN-EXC-07"},
                       "ISS-TP-OLP": {"reason": "notice board only, monthly visit", "signed": "SYN-EXC-09"}}


def coverage_checks(department_scan=None, drop_circle=None):
    """B17.21 Dated check results by entity ID; the change adds a department scan with its buyers left unchecked."""
    rows = [("department", "GJ-H-04", "2026-12-09", True), ("department", "GJ-H-09", "2026-12-10", True),
            ("department", "GJ-H-20", "2026-12-10", True), ("department", "GJ-H-25", "2026-12-08", True),
            ("department", "GJ-H-07", "2026-12-10", True), ("department", "GJ-H-24", "2026-12-10", False),
            ("buyer", "B-GUVNL", "2026-12-09", True), ("buyer", "B-RNB-D54", "2026-12-10", True),
            ("buyer", "B-SMC", "2026-12-04", True), ("buyer", "B-SMC", "2026-12-10", False),
            ("local_body", "ISS-AMC", "2026-12-09", True), ("local_body", "ISS-SMC", "2026-12-10", True),
            ("local_body", "ISS-SMIMER", "2026-12-10", True), ("local_body", "ISS-DP-SRT", "2026-12-07", True),
            ("channel", "tender", "2026-12-10", True), ("channel", "gmdctender", "2026-12-10", True),
            ("channel", "smctender", "2026-12-10", False), ("channel", "gem", "2026-12-09", True),
            ("channel", "guvnl-site", "2026-12-09", True), ("channel", "bet", "2026-12-08", True)]
    rows += [("buyer", b["id"], "2026-12-10", True) for b in FOREST_BUYERS if b["id"] != (drop_circle or "FC-CIR-07")]
    if department_scan:
        rows.append(("department", department_scan, "2026-12-11", True))
    return [{"dimension": d, "id": i, "at": t, "ok": ok, "evidence": "SYN-CHK-%s-%s" % (i, t)} for d, i, t, ok in rows]


def _window(name, sizes, start):
    pages, n = [], 0
    for i, size in enumerate(sizes, 1):
        refs = ["GJ-SYN-%s-%03d" % (name, n + k) for k in range(1, size + 1)]
        n += size
        body = len(",".join(refs).encode())
        pages.append({"cursor": i, "page_no": i, "refs": refs, "length": body, "content_length": body})
    return {"window": name, "range": start, "declared_total": n, "pages": pages}


def listing_windows(repeat_4_as_5=False):
    """B17.22 Two time windows of listing pages; the change returns page 4 again under the page 5 cursor."""
    w1 = _window("W49", [10, 10, 10, 10, 7], "2026-12-01/2026-12-07")
    w2 = _window("W50", [10, 10, 3], "2026-12-08/2026-12-14")
    if repeat_4_as_5:
        w1["pages"][4] = dict(deepcopy(w1["pages"][3]), cursor=5)
    return [w1, w2]


def injected_windows():
    """B17.22 The three Pass injections on window W49: missing middle page, repeated last page, partial download."""
    base = listing_windows()[0]
    missing = dict(deepcopy(base), pages=[p for p in deepcopy(base["pages"]) if p["cursor"] != 3])
    repeated = deepcopy(base)
    repeated["pages"].append(dict(deepcopy(base["pages"][-1]), cursor=6))
    partial = deepcopy(base)
    partial["pages"][1]["length"] = partial["pages"][1]["content_length"] - 40
    return {"missing-middle": missing, "repeated-last": repeated, "partial-download": partial}


def quiet_pairs(second_timeout=False):
    """B17.23 Primary queries paired with dated second checks; the change turns Forests' second empty into a timeout."""
    empty = {"status": 200, "count": 0, "empty_marker": True}
    forest_second = {"kind": "archive", "period": "2026-11", "status": "timeout", "count": None, "at": "2026-12-02"} \
        if second_timeout else dict(empty, kind="archive", period="2026-11", at="2026-12-02")
    return [
        {"dept": "GJ-H-07", "period": "2026-11", "primary": dict(empty, at="2026-12-01"), "second": forest_second},
        {"dept": "GJ-H-24", "period": "2026-11", "primary": dict(empty, at="2026-12-01"),
         "second": {"kind": "delegated-buyer", "period": "2026-11", "status": 200, "count": 2, "empty_marker": False,
                    "at": "2026-12-02"}},
        {"dept": "GJ-H-13", "period": "2026-11", "primary": dict(empty, at="2026-12-01"), "second": None},
        {"dept": "GJ-H-02", "period": "2026-11", "primary": dict(empty, at="2026-12-01"),
         "second": dict(empty, kind="archive", period="2026-10", at="2026-12-02")},
        {"dept": "GJ-H-12", "period": "2026-11", "primary": {"status": 503, "count": None, "empty_marker": False,
                                                             "at": "2026-12-01"}, "second": None},
    ]


PRIOR_RECORDS = {"GJ-R1": {"ref": "GJ-R1", "first_seen": "2026-12-05T08:00", "fields": {"bid_due": "2026-12-15T18:00"},
                           "amendments": []},
                 "GJ-R2": {"ref": "GJ-R2", "first_seen": "2026-12-04T16:00", "fields": {"bid_due": "2026-12-18T18:00"},
                           "amendments": []}}
LAST_SUCCESS, OUTAGE, CATCH_UP_AT, OVERLAP_MINUTES = ("2026-12-05T09:30", ("2026-12-05T10:00", "2026-12-06T16:00"),
                                                     "2026-12-06T18:00", 120)


def outage_events(amendment_inside=False):
    """B17.24 Events around the outage; the change inserts an amendment to GJ-R2 inside the outage window."""
    rows = [
        {"id": "E-R0", "kind": "notice", "ref": "GJ-R0", "at": "2026-12-04T12:00", "fields": {}},
        {"id": "E-R1", "kind": "notice", "ref": "GJ-R1", "at": "2026-12-05T08:00",
         "fields": {"bid_due": "2026-12-15T18:00"}},
        {"id": "E-N3", "kind": "notice", "ref": "GJ-N3", "at": "2026-12-05T09:45",
         "fields": {"bid_due": "2026-12-22T18:00"}},
        {"id": "E-N4", "kind": "notice", "ref": "GJ-N4", "at": "2026-12-05T14:00",
         "fields": {"bid_due": "2026-12-24T18:00"}},
        {"id": "E-N5", "kind": "notice", "ref": "GJ-N5", "at": "2026-12-06T17:00",
         "fields": {"bid_due": "2026-12-28T18:00"}},
    ]
    if amendment_inside:
        rows.append({"id": "E-A1", "kind": "amendment", "ref": "GJ-R2", "number": 1, "at": "2026-12-06T09:00",
                     "fields": {"bid_due": "2026-12-21T18:00"}})
    return rows


REQUIRED_ROUTES = [{"id": "RT-tender", "status": "covered"}, {"id": "RT-gmdctender", "status": "covered"},
                   {"id": "RT-smctender", "status": "gap"}, {"id": "RT-guvnl-site", "status": "covered"},
                   {"id": "RT-ahm-archive", "status": "gap"}]


def signed_exceptions(drop_next_review=None):
    """B17.25 Signed exception register by route ID; the change removes one open exception's next review date."""
    rows = {"RT-smctender": {"signed": "SYN-EXC-01", "owner": "coverage-owner (role)", "next_review": "2027-01-11",
                             "evidence": "SYN export request queued 2026-12-10"},
            "RT-ahm-archive": {"signed": "SYN-EXC-02", "owner": "district-desk (role)", "next_review": "2026-12-28",
                               "evidence": "SYN review item for image-only attachment"}}
    if drop_next_review:
        rows[drop_next_review]["next_review"] = None
    return rows


DIRECTORY_STATE = {"as_of": "2026-11-30", "current": True, "unresolved_rows": []}
