"""Bind already published archive labels to a separately reviewed public directory."""
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

from .engine import Directory, Scope, publish

ROOT = Path(__file__).resolve().parents[1]

# Review labels, references, IDs and landing pages before changing an input pin.
# A local import or a live response must never supply the public register.
PINS = {
    "data/sample.json": "5882cea76068993b6788cd9d18551b4420a334945dded3e0af5b3e4136d341ca",
    "geo/data/directory.json": "da385ccab9241c6738940fc735e36d4936a2f16831824b90862e64a27f77c097",
}
# Jurisdiction of the publishing channel, independent of the individual worksite.
SOURCES = {
    "bsbccl.bihar.gov.in": ("bsbccl", "BSBCCL tender board", "Bihar"),
    "www.nls.ac.in": ("nlsiu", "NLSIU news and events", "Karnataka"),
    "www.iitk.ac.in": ("iitk", "IIT Kanpur tender hall", "Uttar Pradesh"),
    "karaikal.gov.in": ("karaikal", "Karaikal past tenders", "Puducherry"),
    "meghalaya.gov.in": ("meghalaya", "Meghalaya tenders", "Meghalaya"),
    "dumka.nic.in": ("dumka", "Dumka district tenders", "Jharkhand"),
    "diu.gov.in": ("diu", "Diu district tenders", "Dadra and Nagar Haveli and Daman and Diu"),
    "tripura.gov.in": ("tripura", "Tripura tenders", "Tripura"),
}
# No verified shared landing page for individual NLSIU and Meghalaya detail pages.
DETAIL_ONLY = {"nlsiu", "meghalaya"}
BUYER_IDS = {
    "bsbccl": "bihar-building",
    "nlsiu": "law-school",
    "iitk": "iit-kanpur",
    "karaikal": "karaikal-pwd",
    "mits": "meghalaya-it",
    "dumka": "dumka-education",
    "diu": "diu-pwd",
    "meghalaya-crif": "meghalaya-pwd",
    "ttdc": "tripura-tea",
    "meghalaya-boats": "meghalaya-tourism",
}

# Source-level historical aggregate approved for the display, without private
# record keys, contacts, payloads, or transport metadata. One example is public.
DUMKA_HISTORY = (
    {"at": "2026-12-11T20:59:51.472683+00:00", "result": "success", "status": 200, "retainedCount": 7},
    {"at": "2026-12-11T21:04:10+00:00", "result": "failed", "status": 503},
)


def _read(name):
    content = (ROOT / name).read_bytes()
    if sha256(content).hexdigest() != PINS[name]:
        raise ValueError("Review changed public data before exporting")
    return json.loads(content)


def example():
    geo = _read("geo/data/directory.json")
    areas = {r["label"]: r["kind"] for r in geo["regions"]
             if r["kind"] in ("state", "ut") and r["verified"]
             and r["start"] <= geo["snapshot"] and (not r["end"] or geo["snapshot"] <= r["end"])}
    scopes, references, dossiers = {}, {}, {}
    for item in _read("data/sample.json"):
        key = item["id"]
        buyer, = [slug for prefix, slug in BUYER_IDS.items() if key.startswith(prefix + "-")]
        url = item["source"]
        source, name, state = SOURCES[urlsplit(url).hostname]
        official = None if source in DETAIL_ONLY else url
        scope = Scope(source, name, state, buyer, item["buyer"], None, official,
                      "public-sample" if official else None, "listing" if source == "dumka" else "sample")
        if scopes.setdefault(buyer, scope) != scope:
            raise ValueError("Conflicting archive scopes")
        references[key] = (buyer, item["reference"])
        dossier = dossiers.setdefault(buyer, dict(id=buyer, verified=True, roles=["notices"],
            stage="archive", permission="unreviewed", issuerProof=scope.proof, attempts=[], records=[]))
        checked = item["checked"]
        dossier["records"].append(dict(id=key, checked=checked))
        if source == "dumka":
            dossier["attempts"] = list(DUMKA_HISTORY)
        elif not any(a["at"] == checked for a in dossier["attempts"]):
            dossier["attempts"].append(dict(at=checked, result="success"))
    catalogue = Directory(areas, scopes, references)
    panel = dict(revision="r1", asOf=geo["snapshot"] + "T00:00:00+00:00", regions=list(areas),
                 dossiers=list(dossiers.values()), claims=[dict(id=k, role="notices") for k in dossiers])
    return catalogue, panel


def demo():
    return publish(*example())
