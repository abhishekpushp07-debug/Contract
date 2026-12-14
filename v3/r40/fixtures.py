"""R40 synthetic fixtures: a two-package works notice (synthetic replica of NIT-04/2026-27), saved queries and clocks."""
from copy import deepcopy

SYNTHETIC = True
TENDER = "bsbccl-nit04-2026"  # public archive ID reused as a synthetic replica; nothing here was observed live
REFERENCE = "NIT-04/2026-27"
DUE = "2026-06-10T15:00"
FIRST_EXTENSION = "2026-06-15T15:00"
SECOND_EXTENSION = "2026-06-22T15:00"


def lots():
    return {
        "01": {"title": "Madrasa building, Ghanshyampur (synthetic)", "district": "Darbhanga", "deadline": DUE,
               "value_inr": 41000000},
        "02": {"title": "Museum building, Mahishi (synthetic)", "district": "Saharsa", "deadline": DUE,
               "value_inr": 136162606},
    }


def tender(revision_id="rev-1", sequence=1, **lot_changes):
    """R40 One tender revision; lot_changes maps a lot code to the fields that differ from the founding notice."""
    body = {"synthetic": True, "tender_id": TENDER, "reference": REFERENCE, "revision_id": revision_id,
            "sequence": sequence, "category": "Building works", "state": "Bihar",
            "title": "Construction of two public buildings (synthetic replica)", "lots": lots()}
    for code, change in lot_changes.items():
        body["lots"][code] = dict(body["lots"][code], **change)
    return body


def queries():
    """R40 Saved queries; each starts with in-product updates only."""
    rows = [
        {"id": "Q-BIH", "state": "Bihar", "districts": None, "category": "Building works"},
        {"id": "Q-DBG", "state": "Bihar", "districts": ["Darbhanga"], "category": None},
        {"id": "Q-MDB", "state": "Bihar", "districts": ["Madhubani"], "category": None},
        {"id": "Q-SAH", "state": "Bihar", "districts": ["Saharsa"], "category": "Building works"},
        {"id": "Q-ROAD", "state": "Bihar", "districts": ["Saharsa"], "category": "Road works"},
    ]
    return [dict(row, synthetic=True, preferences={"in_product": True}) for row in rows]


def query(query_id, **prefs):
    """R40 One saved query; prefs (e.g. email=True) are stored on it but never used for delivery."""
    row = deepcopy(next(q for q in queries() if q["id"] == query_id))
    row["preferences"].update(prefs)
    return row

