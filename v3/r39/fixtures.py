"""R39 synthetic fixtures: authority inventory, independent directory, pipeline stages, routes and terms.

Every authority, office, URL, directory entry and term below is synthetic (reserved .invalid hosts). The
archive tender bsbccl-nit04-2026 is read through indexing.archive_revision as a labelled public sample.
"""
from copy import deepcopy

SYNTHETIC = True
T0 = "2026-12-14T10:00:00Z"
TENDER = "bsbccl-nit04-2026"

AUTHORITIES = [
    {"id": "auth-bihar-water", "state": "Bihar", "districts": ["Saharsa", "Darbhanga", "Patna"],
     "offices": ["Chief Engineer, Saharsa Circle"], "sources": ["src-bihar-water-works"],
     "names": [{"name": "Example Water Resources Department", "valid_from": "2024-04-01", "valid_to": None},
               {"name": "Example Irrigation Department", "valid_from": "2001-01-01", "valid_to": "2024-04-01"}]},
    {"id": "auth-up-irrigation", "state": "Uttar Pradesh", "districts": ["Lucknow"],
     "offices": ["Chief Engineer, Lucknow Zone"], "sources": ["src-up-irrigation"],
     "names": [{"name": "Example Irrigation Department", "valid_from": "2001-01-01", "valid_to": None}]},
    {"id": "auth-bihar-buildings", "state": "Bihar", "districts": ["Saharsa", "Darbhanga"],
     "offices": ["Divisional Office, Saharsa"], "sources": ["src-bihar-buildings"],
     "names": [{"name": "Example Building Works Corporation", "valid_from": "2008-01-01", "valid_to": None}]},
    {"id": "auth-bihar-roads", "state": "Bihar", "districts": ["Patna", "Gaya"],
     "offices": ["Road Division, Gaya"], "sources": [],
     "names": [{"name": "Example Rural Roads Department", "valid_from": "2010-01-01", "valid_to": None}]},
]

DIRECTORY = {  # synthetic independent official directory edition
    "auth-bihar-water": {"name": "Example Water Resources Department",
                         "official_url": "https://water.bihar-example.invalid/tenders/",
                         "citation": {"kind": "official_directory", "observed_at": "2026-11-20T00:00:00Z",
                                      "source": "synthetic state directory edition 2026-11, entry 14"}},
    "auth-bihar-roads": {"name": "Example Rural Roads Department",
                         "official_url": "https://roads.bihar-example.invalid/tenders/",
                         "citation": {"kind": "official_directory", "observed_at": "2026-11-20T00:00:00Z",
                                      "source": "synthetic state directory edition 2026-11, entry 22"}},
}


def authorities():
    return deepcopy(AUTHORITIES)


def directory():
    return deepcopy(DIRECTORY)


def stages():
    """R39.13 Expected source, capture, parsed notice and indexed revision rows keyed by printed reference."""
    return {
        "expected": {"WRD/SAH/14/2026-27": "src-bihar-water-works", "WRD/SAH/15/2026-27": "src-bihar-water-works",
                     "BWC/DBG/07/2026-27": "src-bihar-buildings", "UPI/LKO/03/2026-27": "src-up-irrigation"},
        "exclusions": {"src-up-irrigation": {"reason": "listing_prohibited", "date": "2026-11-30",
                                             "citation": "synthetic terms snapshot up-terms-2"}},
        "captures": {"WRD/SAH/14/2026-27": "cap-101", "BWC/DBG/07/2026-27": "cap-207"},
        "parsed": {"WRD/SAH/14/2026-27": "notice-101", "BWC/DBG/07/2026-27": "notice-207"},
        "indexed": {"WRD/SAH/14/2026-27": 1, "BWC/DBG/07/2026-27": 2},
    }


def form(**change):
    base = {"department": "Example Water Resources Department", "reference": None, "url": None,
            "state": "Bihar", "district": "Saharsa", "description": "Works notices since June are not in search."}
    base.update(change)
    return {k: v for k, v in base.items() if v is not None}


# Routes and dated terms for rights.evaluate (reused permission engine) -------------------------------------------
def snapshot(origin, sid, observed_at, effect="allow", previous=None, owner="auth-bihar-water",
             start=None, end="2027-06-01T00:00:00Z", disallow=()):
    rule = {"id": "listing-1", "action": "listing", "path": "/tenders/", "owner": owner, "class": "notice",
            "effect": effect, "start": start or observed_at, "end": end}
    if effect == "allow":
        rule["min_minutes"] = 60
    snap = {"id": sid, "origin": origin, "url": origin + "/terms", "observed_at": observed_at,
            "evidence": f"synthetic terms note {sid}", "robots": {"url": origin + "/robots.txt",
                                                                    "disallow": list(disallow)},
            "rules": [rule]}
    if previous:
        snap["previous"] = previous
    return snap


WATER = "https://water.bihar-example.invalid"
ROADS = "https://roads.bihar-example.invalid"
UP = "https://irrigation.up-example.invalid"


def resource(rid, origin, owner):
    return {"id": rid, "url": origin + "/tenders/list", "owner": owner, "class": "notice"}


def terms():
    """R39 Water route allowed since November; UP route refused from 30 Nov (synthetic)."""
    return [snapshot(WATER, "water-terms-1", "2026-11-01T00:00:00Z"),
            snapshot(UP, "up-terms-1", "2026-11-01T00:00:00Z", owner="auth-up-irrigation"),
            snapshot(UP, "up-terms-2", "2026-11-30T00:00:00Z", effect="deny", previous="up-terms-1",
                     owner="auth-up-irrigation", disallow=["/tenders/"])]


def resources():
    return [resource("src-bihar-water-works", WATER, "auth-bihar-water"),
            resource("src-up-irrigation", UP, "auth-up-irrigation")]


def revoke_water(at="2026-12-15T06:00:00Z"):
    """R39.22 A later, withdrawn listing grant for the water route (synthetic)."""
    return snapshot(WATER, "water-terms-2", at, effect="deny", previous="water-terms-1", disallow=["/tenders/"])


# Parser cohort (R39.20) -------------------------------------------------------------------------------------------
GOOD = "<table><tr><th>Reference</th><th>Title</th><th>Deadline</th></tr><tr><td>{r}</td><td>Works</td>" \
       "<td>2026-12-30 15:00 IST</td></tr></table>"
CHANGED = GOOD.replace("<th>Reference</th>", "<th>Local code</th>")

DEPARTMENTS = [
    {"id": "auth-bihar-water", "parser": "table-3", "format": "html-table"},
    {"id": "auth-bihar-buildings", "parser": "table-3", "format": "html-table"},
    {"id": "auth-bihar-roads", "parser": "table-3", "format": "html-table"},
    {"id": "auth-up-irrigation", "parser": "table-3", "format": "pdf-list"},
]


def samples(**changed):
    out = {d["id"]: {"permitted": d["id"] != "auth-bihar-roads", "markup": GOOD.format(r=d["id"][-5:])}
           for d in DEPARTMENTS}
    for dept, markup in changed.items():
        out[dept.replace("_", "-")]["markup"] = markup
    return out
