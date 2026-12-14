"""R27 synthetic notices, departments and a fresh offline API per test run."""
from copy import deepcopy
import json
from pathlib import Path
from urllib.parse import urlsplit

from indexing.model import digest

from .api import Api
from .handling import PageCache, RequestLog
from .model import Clock, Store, epoch

SYNTHETIC = True
START = epoch("2026-12-14T09:00:00Z")
KEY = b"r27-synthetic-cursor-key"
APPROVED = frozenset({"publisher.invalid"})
DIRECTORY = {
    "dept-syn-works": {"label": "Synthetic Works Department", "legacy": ["Synthetic Works Department", "syn-works"]},
    "dept-syn-health": {"label": "Synthetic Health Department", "legacy": ["Synthetic Health Department"]},
    "dept-syn-education": {"label": "Synthetic Education Department",
                           "legacy": ["Synthetic Education Department", "syn-edu"]},
}


def _notice(n, title, dept, district, published, closing, estimate, aliases=()):
    nid = f"syn-r27-{n:03d}"
    return {"id": nid, "synthetic": True, "title": title, "department_id": dept,
            "buyer": DIRECTORY[dept]["label"], "district": district, "state": "Bihar",
            "published": published, "closing": closing, "estimate": estimate, "aliases": list(aliases),
            "checked": f"2026-12-14T0{n % 8}:{(n * 7) % 60:02d}:00Z",
            "evidence": [{"label": "Notice PDF", "url": f"https://publisher.invalid/notices/{nid}.pdf#page=1"},
                         {"label": "Stored copy", "path": f"private-store/objects/{nid}.pdf"}],
            "storage_key": f"objects/{digest(nid)[:12]}", "review_note": "synthetic internal note"}


# Store order is deliberately not ID order, so a missing ID tie-breaker would show.
CURRENT = [
    _notice(4, "Repair of community health centre roof", "dept-syn-health", "Gaya", "2026-11-05",
            "2026-12-19T17:30", 910000),
    _notice(1, "Construction of boundary wall at block office", "dept-syn-works", "Patna", "2026-11-02",
            "2026-12-18T15:00", "1250000.00", ["चारदीवारी निर्माण"]),
    _notice(3, "Repair of primary health centre roof", "dept-syn-health", "Patna", "2026-11-04",
            "2026-12-19T17:00", "845000.50"),
    _notice(2, "मदरसा भवन निर्माण", "dept-syn-education", "Gaya", "2026-11-03", "2026-12-19", None,
            ["madrasa building construction"]),
    _notice(9, "Drainage works in ward 12", "dept-syn-works", "Patna", "2026-11-10", "2026-12-22T15:00", 760000),
    _notice(5, "Construction of school toilet block", "dept-syn-education", "Patna", "2026-11-06",
            "2026-12-20T11:00", 300000),
    _notice(6, "Road resurfacing near the bypass", "dept-syn-works", "Gaya", "2026-11-07", "2026-12-21T15:00",
            5600000),
    _notice(8, "मदरसा भवन निर्माण कार्य द्वितीय चरण", "dept-syn-education", "Patna", "2026-11-09",
            "2026-12-22T15:00", 2100000),
    _notice(7, "Supply of hostel furniture", "dept-syn-education", "Patna", "2026-11-08", None, None),
    _notice(10, "Construction of anganwadi centre", "dept-syn-works", "Gaya", "2026-11-11", "2026-12-23T15:00",
            980000),
]
ARCHIVE = [
    _notice(51, "Construction of boundary wall at district court", "dept-syn-works", "Gaya", "2025-10-01",
            "2025-11-03T15:00", 640000),
    _notice(52, "Construction of boundary wall at block office", "dept-syn-works", "Patna", "2025-09-12",
            "2025-10-01T15:00", 1180000),
    _notice(53, "Repair of primary health centre roof", "dept-syn-health", "Patna", "2025-08-01",
            "2025-08-20T17:00", 700000),
]


def current(*replace, drop=()):
    """R27 fresh copies of the current records with whole-record replacements by ID."""
    rows = [deepcopy(r) for r in CURRENT if r["id"] not in drop]
    for new in replace:
        rows = [new if r["id"] == new["id"] else r for r in rows]
        if new["id"] not in {r["id"] for r in rows}:
            rows.append(new)
    return rows


def record(nid, **changes):
    row = deepcopy(next(r for r in CURRENT + ARCHIVE if r["id"] == nid))
    row.update(changes)
    return row


def build(records=None, archive=None, *, feed=("2026-12-14T08:00:00Z", 21600), cache=False, log=False,
          counts=False, **options):
    """R27 a fresh store, clock and API; nothing is shared between calls."""
    clock, store = Clock(START), Store()
    store.publish("current", CURRENT if records is None else records, "2026-12-14T08:00:00Z")
    store.publish("archive", ARCHIVE if archive is None else archive, "2026-01-31T00:00:00Z")
    if feed is not None:
        store.observe("current", *feed)
    api = Api(store, clock, KEY, DIRECTORY, APPROVED, cache=PageCache() if cache else None,
              log=RequestLog() if log else None, counts={} if counts else None, **options)
    return api


SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample.json"


def sample_records():
    """R27 project the checked-in archive sample onto the read model, one row per tender."""
    rows = []
    for t in json.loads(SAMPLE.read_bytes()):
        lots = t["lots"]
        deadlines = sorted(l["deadline"] for l in lots if l.get("deadline") and not l.get("status"))
        districts = [l.get("district") for l in lots if l.get("district")]
        rows.append({"id": t["id"], "title": t["title"], "buyer": t["buyer"],
                     "department_id": "dept-" + digest(t["buyer"])[:10],
                     "district": districts[0] if districts else "Unrecorded",
                     "state": next((l["state"] for l in lots if l.get("state")), "Unrecorded"),
                     "published": t.get("issued"), "closing": deadlines[0] if deadlines else None,
                     "estimate": lots[0].get("estimate") if len(lots) == 1 else None,
                     "aliases": [t["reference"], t["category"], *[l["title"] for l in lots]],
                     "checked": t["checked"],
                     "evidence": [{"label": "Publisher listing", "url": t["source"]}]})
    return rows


def sample_api():
    rows = sample_records()
    hosts = frozenset(urlsplit(r["evidence"][0]["url"]).hostname for r in rows)
    clock, store = Clock(START), Store()
    store.publish("archive", rows, "2026-12-11T00:00:00Z")
    directory = {r["department_id"]: {"label": r["buyer"], "legacy": [r["buyer"]]} for r in rows}
    return Api(store, clock, KEY, directory, hosts)


PRIVATE = (b"storage_key", b"review_note", b"synthetic internal note", b"private-store", b'"path"', b"objects/")


def ids(response):
    return [item["id"] for item in response.json()["items"]]


def leaks(response):
    """R27 private markers found in a response body (empty when none)."""
    return [m.decode() for m in PRIVATE if m in response.body]
