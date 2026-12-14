"""R28 exit: read the public archive sample into the R28 read model (historical, not V3-verified)."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from v3.r28 import fixtures as F

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data" / "sample.json"
NATIONAL = ROOT / "lib" / "national.ts"
BASIS = "public-sample-stand-in-not-v3-verified"


def sample_bytes():
    return SAMPLE.read_bytes()


def sample_sha256():
    return sha256(sample_bytes()).hexdigest()


def national_labels():
    """R28 exit Reviewed national issuer labels, read (never edited) from the website library."""
    source = NATIONAL.read_text(encoding="utf-8")
    block = source[source.index("nationalDepartments = new Map(["):]
    return sorted(set(re.findall(r"^\s*\['([^']+)',", block[:block.index("]);")], re.M)))


def registry(sample, national):
    """R28 exit Authority register keyed by the exact archive label; only reviewed labels are national."""
    names = sorted({t["buyer"] for t in sample} | set(national))
    return {name: {"id": name, "name": name, "level": "national" if name in national else "unreviewed",
                   "aliases": []} for name in names}


def _lot(t, unit):
    state = unit.get("state")
    districts = unit.get("workDistricts") or ([unit["district"]] if unit.get("district") else [None])
    changes = unit.get("changes", [])
    emd = unit.get("emd")
    return {"id": unit["id"], "revision": 1, "class": None,
            "sites": [F.site(state, d) for d in districts] if state else [],
            "estimate": unit["estimate"] * 100 if unit.get("estimate") is not None else None,
            "emd": F.deposit("unknown") if emd is None else F.deposit("zero" if emd == 0 else "required", emd * 100),
            "closing": changes[0]["from"] if changes else unit.get("deadline"),
            "start": unit.get("submissionStart"), "start_verified": bool(unit.get("submissionStartEvidence")),
            "attachments": [{"id": e["label"], "access": "link_only", "available": True, "url": e["url"]}
                            for e in unit.get("evidence", [])]}


def _local(stamp):
    return datetime.fromisoformat(stamp).astimezone(ZoneInfo(F.TZ)).strftime("%Y-%m-%dT%H:%M")


def to_notice(t):
    """R28 exit One archived invitation; archived corrections are cited and applied in order."""
    corrections = [{"lot": unit["id"], "seq": i + 1, "closing": c["to"], "verified": True, "basis": BASIS}
                   for unit in t["lots"] for i, c in enumerate(unit.get("changes", []))]
    removed = all(unit.get("status") in ("withdrawn", "cancelled") for unit in t["lots"])
    return {"id": t["id"], "synthetic": False, "basis": BASIS, "authority": t["buyer"], "verified": True,
            "tz": F.TZ, "office": {"state": None, "district": None}, "method": None, "category": t["category"],
            "published": t.get("issued"), "title": t["title"],
            "lots": [_lot(t, unit) for unit in t["lots"]], "corrections": corrections, "amendments": [],
            # The archive records removal, not its time: the check time is an upper bound.
            "cancellation": {"at": _local(t["checked"]), "verified": True, "basis": "observed_by_check"}
            if removed else None,
            "attachments": [], "listed_status": None}


def load():
    sample = json.loads(sample_bytes())
    national = national_labels()
    return sample, [to_notice(t) for t in sample], registry(sample, national)


def railway_stand_in():
    """R28 exit SYNTHETIC national-issuer Bihar work: the public sample has none (labelled, never observed)."""
    return dict(F.notice(
        "synthetic-rly-bihar-1", "Indian Railways",
        [F.lot("01", F.site("Bihar", "Patna"), estimate=1200000000, emd=F.deposit("required", 24000000),
               closing="2027-01-12T15:00"),
         F.lot("02", F.site("Bihar", "Gaya"), estimate=3000000000, emd=F.deposit("required", 60000000),
               closing="2027-01-19T15:00")],
        office=("Delhi", "New Delhi"), category="Railway works", title="Synthetic railway station platform works"),
        basis="synthetic-stand-in")
