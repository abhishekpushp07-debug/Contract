"""R30 read model over the public archive sample (data/sample.json, read-only; not V3-verified)."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data" / "sample.json"
DIRECTORY = ROOT / "geo" / "data" / "directory.json"
BASIS = "public-sample-stand-in-not-v3-verified"
ACRONYM = re.compile(r"[A-Z]{3,}")


def sample():
    """R30 The archive records and the SHA-256 of their bytes (the edition every run must share)."""
    raw = SAMPLE.read_bytes()
    return json.loads(raw), sha256(raw).hexdigest()


def department_id(buyer):
    """R30 Project department ID from the printed buyer name (not a government code)."""
    return "DEPT-" + "-".join(re.findall(r"[a-z0-9]+", buyer.casefold()))


def short_names(records):
    """R30.02 Acronym aliases used by exactly one buyer; a shared acronym such as PWD names no department."""
    owners = defaultdict(set)
    for record in records:
        for alias in record.get("aliases") or []:
            if ACRONYM.fullmatch(alias):
                owners[alias].add(department_id(record["buyer"]))
    return {alias: next(iter(ids)) for alias, ids in sorted(owners.items()) if len(ids) == 1}


def documents(records):
    """R30 One searchable document per archive invitation, with its single verified source link."""
    docs = []
    for record in records:
        lots = record["lots"]
        aliases = list(record.get("aliases") or []) + [a for lot in lots for a in lot.get("aliases") or []]
        docs.append({
            "doc_id": record["id"], "invitation_id": record["id"], "department": record["buyer"],
            "department_id": department_id(record["buyer"]), "reference": record["reference"],
            "title": record["title"], "lot_titles": [lot.get("title") or "" for lot in lots],
            "aliases": aliases, "popularity": 0,
            "lots": [{"lot": lot["id"], "state": lot.get("state"), "district": lot.get("district")} for lot in lots],
            "source": {"portal": urlsplit(record["source"]).hostname, "locator": record["source"],
                       "verified": True}})
    return docs


def bihar_districts():
    """R30 Active Bihar and other district rows from the bundled directory, keyed by project district ID."""
    release = json.loads(DIRECTORY.read_text(encoding="utf-8"))
    return {r["key"]: {"district_id": r["key"], "state_id": r["parent"], "label": r["label"],
                       "names": [r["label"], *r["aliases"]], "active": r["end"] is None}
            for r in release["regions"] if r["kind"] == "district"}
