"""Shared offline fixtures for the L04 tests: a synthetic L03 state directory. Every origin,
tender ID, title and organisation is invented. The store is written with gepnic_store.save, so
the exporter reads it through the same sealed loader as real state."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import _l03_support as s
from live import gepnic_store as st

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "gepnic-edition.json"
MANIFEST = ROOT / "tests" / "fixtures" / "gepnic-current.json"
ORIGIN, ORIGIN_B = "https://etenders.demo.example", "https://demo-tenders.example"
NOW = datetime(2026, 12, 20, 6, 0, tzinfo=timezone.utc)  # the export instant
STAMP = "2026-12-20T06:00:00Z"
FIRST, SEEN = "2026-12-14T08:00:00Z", "2026-12-19T08:00:00Z"
DIGEST = "5" * 64
A, B, C = "2026_DEMO_100001_1", "2026_DEMO_100002_1", "2026_ALT_200001_1"
WATER, ROADS = "Demo Water Board", "Demo Roads Department"


def fields(n, code="DEMO", **changes):
    """The page fields of synthetic tender n; a change of None drops that field."""
    base = {"work_item_id": f"DemoWorkItem{n:010d}", "tender_id": f"2026_{code}_{n}_1",
            "reference": f"DWB/SWD/{n}/2026-27", "title": f"Desilting of Storm Water Drain Reach {n}",
            "published": "2026-12-14T13:25:00Z", "closing": "2026-12-22T03:30:00Z",
            "opening": "2026-12-23T03:30:00Z", "org_chain": [WATER, "North Circle", "Works Division"]}
    return {k: v for k, v in (base | changes).items() if v is not None}


def entry(page=None, detail=None, seen=SEEN, absent=None):
    scopes = {k: v for k, v in (("page", page), ("detail", detail)) if v is not None}
    return {"first_seen": FIRST, "last_seen": seen, "last_changed": FIRST, "digest": {k: DIGEST for k in scopes},
            "fields": scopes, "previous": [], "not_listed_since": absent}


def detail(n, **changes):
    return fields(n, **({"status": "Published", "stage": "To_be_Opened"} | changes))


def store(fetched=STAMP):
    """Three open tenders on two portals, and one row for each reason to leave a row out. Each portal's
    newest last_seen is `fetched`, on a row that is closed anyway (so the open records do not change)."""
    demo = {
        A: entry(fields(100001, title="Desilting of Storm Water Drain Reach 1", reference="DWB/SWD/001/2026-27"),
                 detail(100001)),
        B: entry(fields(100002, reference=None, title="Supply of laptops for district offices", org_chain=[WATER],
                        published="2026-12-13T19:00:00Z", closing="2026-12-21T12:00:00Z")),
        "2026_DEMO_100003_1": entry(fields(100003, closing="2026-12-19T09:30:00Z")),  # closed yesterday
        "2026_DEMO_100004_1": entry(fields(100004), absent=SEEN),  # a complete listing no longer shows it
        "2026_DEMO_100005_1": entry(fields(100005), detail(100005, status="Withdrawn")),
        "2026_DEMO_100006_1": entry(fields(100006, title=None)),
        "2026_DEMO_100007_1": entry(fields(100007, closing=None)),
        "2026_DEMO_100008_1": entry(fields(100008, org_chain=None)),
        "2026_DEMO_100009_1": entry(fields(100009, org_chain=["Demo " * 60 + "Board"])),  # 305 characters
        "2026_DEMO_100010_1": entry(fields(100010, closing=STAMP), seen=fetched),  # closes at the export instant; the newest fetch
    }
    alt = {C: entry(fields(200001, code="ALT", reference="DRD/W4/07/2026", org_chain=[ROADS, "Drains Division"],
                           title="Construction of storm water drain at Ward 4", published="2026-12-16T05:00:00Z",
                           closing="2026-12-24T05:30:00Z"), seen="2026-12-19T09:15:00Z"),
           # a closed row: the newest fetch of this portal, so the portal is fresh
           "2026_ALT_200002_1": entry(fields(200002, code="ALT", closing="2026-12-19T09:30:00Z"), seen=fetched)}
    lost = {"2026_LOST_300001_1": entry(fields(300001, code="LOST"))}  # no portal origin recorded
    return {"demo": demo, "alt": alt, "lost": lost}


ORIGINS = {"demo": ORIGIN, "alt": ORIGIN_B}
EXCLUDED = {"absent": 1, "buyer-invalid": 1, "closed": 3, "missing-buyer": 1, "missing-closing": 1,
            "missing-title": 1, "no-origin": 1, "withdrawn": 1}


def write_state(path, data=None, origins=None):
    """A sealed store.json and portals.json in `path`, as an L03 run leaves them."""
    path.mkdir(parents=True, exist_ok=True)
    st.save(path / "store.json", "store", store() if data is None else data)
    st.save(path / "portals.json", "portals", {"origins": ORIGINS if origins is None else origins, "start": 0})
    return path


def files(path):
    """Everything under `path` with its bytes (None for a directory), inode and modification time:
    what a no-op keeps. A directory's time also moves when a temp file came and went in it."""
    return {str(p.relative_to(path)): (p.read_bytes() if p.is_file() else None, p.stat().st_ino, p.stat().st_mtime_ns)
            for p in sorted(path.rglob("*"))}


def without(data, code, *ids):
    data = deepcopy(data)
    for tender_id in ids:
        del data[code][tender_id]
    return data


class Offline(s.Offline):
    """A tripwire and a temporary directory holding state/ and editions/."""
    def setUp(self):
        super().setUp()
        self.state = write_state(self.dir / "state")
        self.editions = self.dir / "editions"
        self.editions.mkdir()
