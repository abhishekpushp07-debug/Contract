"""R26 exit: index the public archive sample by reference, rebuild it and roll reads back."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re

from v3.r26.readmodel import current_projection

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data" / "sample.json"
NATIONAL = ROOT / "lib" / "national.ts"
REMOVED = ("withdrawn", "cancelled")


def sample_bytes():
    return SAMPLE.read_bytes()


def sample_sha256():
    return sha256(sample_bytes()).hexdigest()


def national_labels():
    """R26 exit Reviewed national issuer labels, read (never edited) from the website library."""
    source = NATIONAL.read_text(encoding="utf-8")
    block = source[source.index("nationalDepartments = new Map(["):]
    return set(re.findall(r"^\s*\['([^']+)',", block[:block.index("]);")], re.M))


def archive_revisions(sample):
    """R26 exit Treat each archived invitation as one published revision (historical, not V3-verified)."""
    return [{"notice_id": t["id"], "seq": 1, "verification": "verified", "publication": "published",
             "basis": "public-sample-stand-in-not-v3-verified",
             "title": t["title"], "reference": t["reference"], "buyer": t["buyer"], "observed_at": t["checked"],
             "lots": t["lots"]} for t in sample]


def archive_rows(revisions, national):
    """R26 exit One search row per lot from the current projection, with scope, worksite and status."""
    rows = []
    for nid, rev in current_projection(revisions).items():
        scope = "national" if rev["buyer"] in national else None
        for lot in rev["lots"]:
            state = lot.get("state")
            rows.append({
                "doc_id": f"{nid}/{lot['id']}", "notice_id": nid, "lot_id": lot["id"],
                "reference": rev["reference"], "title": f"{rev['title']} {lot['title']}",
                "scope": scope or (f"state:{state}" if state else "unplaced"),
                "channel": "national" if scope else ("bihar" if state == "Bihar" else "other_state"),
                "state": state, "districts": [lot["district"]] if lot.get("district") else [],
                "status": "removed" if lot.get("status") in REMOVED else "active",
                "observed_at": rev["observed_at"],
            })
    return rows


def load_rows(extra_revisions=()):
    sample = json.loads(sample_bytes())
    return archive_rows(archive_revisions(sample) + list(extra_revisions), national_labels())


def edition_observed(rows):
    """R26 exit The edition's observation time is its latest source observation, never the build clock."""
    return max(rows, key=lambda r: datetime.fromisoformat(r["observed_at"]))["observed_at"]


PINNED = [
    {"reference": "38/Civil/D3/2026-27", "scope": "national", "districts": [], "states": ["Uttar Pradesh"]},
    {"reference": "NIT-04/2026-27", "scope": "state:Bihar", "districts": ["Darbhanga", "Saharsa"],
     "states": ["Bihar"]},
    {"reference": "PW/CE/CRF/23/2026/9", "scope": "state:Meghalaya", "districts": [], "states": ["Meghalaya"]},
]
