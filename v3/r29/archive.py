"""R29 exit: find, open and hand off three notices from one archive edition (public sample, not V3-verified)."""
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

from cards import render_card
from notices import render_detail
from search import query
from v3.r28.archive import national_labels  # reviewed national labels read from lib/national.ts (read-only)
from v3.r29 import handoff as H

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data" / "sample.json"
BASIS = "public-sample-stand-in-not-v3-verified"
VIEWPORTS = {"phone": 320, "desktop": 1280}


def edition():
    """R29 exit The single edition every look-up must come from: the sample bytes and their digest."""
    raw = SAMPLE.read_bytes()
    return json.loads(raw), sha256(raw).hexdigest()


def find(sample, **filters):
    """R29 exit Search the archive edition with the existing offline search; return (tender, lot) hits."""
    result = query(dict(archive=sample, **filters))
    return [(item["tender_id"], item["lot"], item["live"]) for item in result["items"]]


def walk(sample, digest, tender_id, lot_id):
    """R29 exit Card, detail and official handoff for one lot, with phone and desktop layout checks."""
    tender = next(t for t in sample if t["id"] == tender_id)
    card = render_card(dict(tender=tender, lot=lot_id))
    detail = render_detail(tender_id, archive=sample, lot=lot_id)
    shown = detail["lots"]
    layouts = {name: H.phone_layout(tender["reference"], width) for name, width in VIEWPORTS.items()}
    file_link, page = card["source"], detail["source"]
    doc = {"id": "notice-file", "revision": 1, "kind": "notice file", "access": "public", "url": file_link}
    expired = H.handoff({"official_url": page}, doc, {"status": 410, "reason": "expired"},
                        {("notice-file", 1): file_link})
    return {
        "edition": digest, "basis": BASIS, "tender": tender_id, "lot": lot_id, "issuer": detail["issuer"],
        "card_lot": card["lot_label"], "card_scope_lot": card["scope"]["lot"], "detail_lots": [u["id"] for u in shown],
        "permalink": detail["permalink"], "canonical": card["canonical"],
        "official_file": file_link, "official_page": H.canonical(page),
        "same_issuer_host": urlsplit(file_link).hostname == urlsplit(page).hostname,
        "separate": file_link.split("#")[0] != page,
        "layouts": {k: (v["horizontal_scroll"], v["action_reachable"]) for k, v in layouts.items()},
        "expired_fallback": expired["official"]["href"] if expired["fallback"] else None,
    }


def exit_run():
    """R29 exit National, Bihar and another state's notice from the same edition, each traced to its lot."""
    sample, digest = edition()
    national = set(national_labels())
    finds = {
        "national": find(sample, q="boundary wall", state="UP"),
        "bihar": find(sample, q="सहरसा", state="BR"),
        "other_state": find(sample, q="Karaikal", state="PY"),
    }
    walks = {name: walk(sample, digest, hits[0][0], hits[0][1]) for name, hits in finds.items() if hits}
    issuers = {name: w["issuer"] for name, w in walks.items()}
    return {"edition": digest, "finds": finds, "walks": walks,
            "national_issuer_reviewed": issuers.get("national") in national,
            "bihar_issuer_national": issuers.get("bihar") in national}
