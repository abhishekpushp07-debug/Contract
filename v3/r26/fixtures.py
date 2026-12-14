"""R26 synthetic fixtures for every group; no record here was observed at an issuer."""
from copy import deepcopy

SYNTHETIC = True
HOST = "https://records.example.invalid"


# ---- group 1: read model ------------------------------------------------------------------------
def revision(notice_id, seq, title, lots, verification="verified", publication="published",
             type_code="OT", observed_at="2026-06-01T10:00:00+05:30"):
    return {"notice_id": notice_id, "seq": seq, "verification": verification, "publication": publication,
            "type_code": type_code, "title": title,
            "lots": [{"lot_id": lot_id, "title": lot_title} for lot_id, lot_title in lots],
            "evidence": {"locator": f"{HOST}/{notice_id}/r{seq}.pdf#page=1", "page": 1},
            "observed_at": observed_at, "synthetic": True}


def g1_revisions():
    return [
        revision("N1", 1, "Construction of boundary wall", [("01", "Boundary wall at block office")]),
        revision("N2", 3, "Repair of rural road", [("01", "Rural road repair stretch A")],
                 observed_at="2026-06-02T11:30:00+05:30"),
    ]


def g1_draft():
    return revision("N1", 2, "Construction of boundary wall and culvert",
                    [("01", "Boundary wall and culvert draft")], verification="unverified", publication="draft",
                    observed_at="2026-06-03T09:00:00+05:30")


def labelled_types():
    labels = {"OT": "open_tender", "LT": "limited_tender", "EOI": "expression_of_interest",
              "RFP": "request_for_proposal", "AUC": "auction_disposal", "BID": "gem_bid", "RA": "reverse_auction"}
    return [{"notice_id": f"T-{code}", "type_code": code, "label": label, "title": f"Example {label} notice"}
            for code, label in labels.items()]


def twin_titles():
    return [{"notice_id": "X1", "type_code": "OT", "label": "open_tender", "title": "Supply of office furniture"},
            {"notice_id": "X2", "type_code": "LT", "label": "limited_tender", "title": "Supply of office furniture"}]


def g1_lot_notices():
    return [revision("N1", 1, "Construction of boundary wall", [("01", "Boundary wall at block office"),
                                                                ("02", "Gate and guard room")]),
            revision("N2", 3, "Repair of rural road", [("02", "Rural road repair stretch A")])]


def g1_lot_change():
    notices = g1_lot_notices()
    notices[1] = revision("N2", 3, "Repair of rural road", [("01", "Culvert near rural road"),
                                                           ("02", "Rural road repair stretch A")])
    return notices


def batch(batch_id, schema_version, revisions):
    return {"batch_id": batch_id, "schema_version": schema_version, "revisions": deepcopy(revisions),
            "synthetic": True}


# ---- group 2: geography -------------------------------------------------------------------------
EXTRA_DISTRICTS = [
    {"state_id": "IN-MH", "district_id": "IN-MH-AURANGABAD", "label": "Aurangabad", "aliases": [],
     "active": True, "synthetic": True},
    {"state_id": "IN-DL", "district_id": "IN-DL-NEW-DELHI", "label": "New Delhi", "aliases": [],
     "active": True, "synthetic": True},
]
BUILDINGS = [{"name": "Darbhanga House", "district_id": "IN-DL-NEW-DELHI", "state_id": "IN-DL",
              "synthetic": True}]


def address(role, state_id, raw):
    return {"role": role, "state_id": state_id, "raw": raw}


def g2_notices():
    return [
        {"notice_id": "G1", "addresses": [address("issuer", "IN-BR", "Patna"),
                                          address("worksite", "IN-BR", "Darbhanga")]},
        {"notice_id": "G2", "addresses": [address("issuer", "IN-BR", "Darbhanga"),
                                          address("delivery", "IN-BR", "Darbhanga"),
                                          address("worksite", "IN-BR", "Patna")]},
        {"notice_id": "G3", "addresses": [address("issuer", "IN-DL", "Bihar Bhawan, New Delhi"),
                                          address("worksite", "IN-BR", "Saharsa")]},
    ]


def g2_aurangabad():
    return [{"notice_id": "A1", "addresses": [address("worksite", "IN-BR", "Aurangabad")]},
            {"notice_id": "A2", "addresses": [address("worksite", "IN-BR", "Darbhanga")]}]


def g2_multi():
    return [{"notice_id": "M1", "addresses": [address("worksite", "IN-BR", "Darbhanga"),
                                              address("worksite", "IN-BR", "Madhubani")]},
            {"notice_id": "M2", "addresses": [address("worksite", "IN-BR", "Saharsa")]}]


def g2_unknown(with_site=True):
    first = [address("issuer", "IN-BR", "Patna")]
    if with_site:
        first.append(address("worksite", "IN-BR", "Saharsa"))
    return [{"notice_id": "U1", "addresses": first},
            {"notice_id": "U2", "addresses": [address("issuer", "IN-BR", "Patna"),
                                              address("worksite", "IN-BR", "Purnia")]}]


# ---- group 3: text ------------------------------------------------------------------------------
def g3_docs():
    from v3.r26.textmatch import reference_record
    return [{"notice_id": "R1", "reference": reference_record("NIT-04/2026-27"), "title": "Museum building"},
            {"notice_id": "R2", "reference": reference_record("38/Civil/D3/2026-27"), "title": "Boundary wall"}]


# Decomposed nukta (U+0921 U+093C) on purpose: queries use the precomposed U+095C form.
ROAD_HI_DECOMPOSED = "सड़क"
ROAD_HI_PRECOMPOSED = "सड़क"


def g3_bilingual():
    return [{"notice_id": "B1", "titles": {"en": "Construction of road from Rampur to Sonpur",
                                           "hi": f"रामपुर से सोनपुर तक {ROAD_HI_DECOMPOSED} निर्माण"}},
            {"notice_id": "B2", "titles": {"hi": "पंचायत भवन निर्माण"}},
            {"notice_id": "B3", "titles": {"en": "Supply of school benches"}}]


def g3_abbreviations():
    return [{"abbreviation": "PWD", "department_id": "D-PWD", "full_name": "Public Works Department",
             "scope": "IN-PY", "verified": True},
            {"abbreviation": "RWD", "department_id": "D-RWD", "full_name": "Rural Works Department",
             "scope": "IN-PY", "verified": True},
            {"abbreviation": "PWD", "department_id": "D-PWD-ML", "full_name": "Public Works Department",
             "scope": "IN-ML", "verified": True},
            {"abbreviation": "WRD", "department_id": "D-WRD", "full_name": "Water Resources Department",
             "scope": "IN-PY", "verified": False}]


def g3_departments():
    return [{"notice_id": "P1", "scope": "IN-PY", "department": "Public Works Department"},
            {"notice_id": "P2", "scope": "IN-PY", "department": "Rural Works Department"},
            {"notice_id": "P3", "scope": "IN-ML", "department": "Public Works Department"},
            {"notice_id": "P4", "scope": "IN-PY", "department": "Water Resources Department"}]


def g3_category_table(edition="E7"):
    return {"edition": edition, "synthetic": True, "aliases": {
        "road": {"category": "road", "approved": True},
        "highway works": {"category": "road", "approved": True},
        "building": {"category": "building", "approved": True},
        "civil construction": {"category": "civil", "approved": True},
        "paving": {"category": "road", "approved": False}}}


def g3_category_docs():
    return [{"notice_id": "C1", "category": "road"}, {"notice_id": "C2", "category": "building"},
            {"notice_id": "C3", "category": "road"}, {"notice_id": "C4", "category": "consultancy"}]


# ---- group 4: incremental -----------------------------------------------------------------------
def event(notice_id, lot_id, seq, kind, fields=None, channel="bihar", commit_seq=None):
    return {"notice_id": notice_id, "lot_id": lot_id, "seq": seq, "kind": kind, "fields": fields or {},
            "revision_id": f"{notice_id}-{lot_id}-r{seq}", "channel": channel,
            "commit_seq": commit_seq if commit_seq is not None else seq, "committed": True, "synthetic": True}


def g4_events():
    return [event("NIT04", "01", 1, "invitation", {"deadline": "2026-06-10T15:00"}, commit_seq=40),
            event("NIT04", "02", 1, "invitation", {"deadline": "2026-06-10T15:00"}, commit_seq=41),
            event("NIT04", "02", 8, "correction", {"deadline": "2026-06-22T15:00"}, commit_seq=43)]


def g4_late():
    return event("NIT04", "02", 7, "correction", {"deadline": "2026-06-15T15:00"}, commit_seq=42)


# ---- group 5: replacement -----------------------------------------------------------------------
def row(doc_id, channel, reference, title, scope, state, districts, status="active",
        observed_at="2026-12-11T21:00:00+00:00"):
    return {"doc_id": doc_id, "notice_id": doc_id.split("/")[0], "channel": channel, "reference": reference,
            "title": title, "scope": scope, "state": state, "districts": list(districts), "status": status,
            "observed_at": observed_at, "synthetic": True}


def g5_rows(edition="old"):
    rows = [
        row("C1/01", "central", "CPW/EE/12/2026-27", "Repair of guest house roof", "national", "Bihar",
            ["Darbhanga"]),
        row("C2/01", "central", "CPW/EE/13/2026-27", "Repair of hostel roof", "national", "Delhi", ["New Delhi"]),
        row("B1/01", "bihar", "NIT-04/2026-27", "Museum building roof", "state:Bihar", "Bihar", ["Saharsa"]),
        row("B2/01", "bihar", "NIT-43/2026-27", "Office building", "state:Bihar", "Bihar", ["Patna"],
            status="cancelled"),
        row("M1/01", "meghalaya", "PW/CE/CRF/23/2026/9", "Road side shelter", "state:Meghalaya", "Meghalaya", []),
    ]
    if edition == "new":
        rows.append(row("B3/01", "bihar", "NIT-50/2026-27", "Panchayat roof repair", "state:Bihar", "Bihar",
                        ["Gaya"], observed_at="2026-12-12T21:00:00+00:00"))
    return rows


def g5_pinned():
    return [{"reference": "CPW/EE/12/2026-27", "scope": "national", "districts": ["Darbhanga"]},
            {"reference": "NIT 04 / 2026-27", "scope": "state:Bihar", "districts": ["Saharsa"]},
            {"reference": "PW/CE/CRF/23/2026/9", "scope": "state:Meghalaya", "districts": []}]
