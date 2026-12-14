"""B02 group 5 controls: issuer/bidding trace pairs, issuing office, reference and lot, displayed dates, gap files."""
import json
from pathlib import Path

from v3.b02.common import canon, sha256

TRACE_FIELDS = ("reference", "office", "package")


def trace_case(case):
    """B02.21 A case links only when both sides are dated and reference, office and package agree exactly."""
    issuer, bidding = case["issuer"], case["bidding"]
    if not (issuer.get("date") and bidding.get("date") and issuer.get("cite") and bidding.get("cite")):
        return {"case": case["id"], "status": "undated", "mismatches": [], "pair": None}
    mismatches = [f for f in TRACE_FIELDS if " ".join(issuer[f].split()) != " ".join(bidding[f].split())]
    return {"case": case["id"], "status": "unmatched" if mismatches else "linked", "mismatches": mismatches,
            "pair": [[issuer["date"], issuer["cite"]], [bidding["date"], bidding["cite"]]]}


def _office(directory, name, day):
    key = " ".join(name.split()).casefold()
    hits = [e for e in directory if " ".join(e["name"].split()).casefold() == key
            and e["from"] <= day and (e["to"] is None or day < e["to"])]
    return hits[0] if len(hits) == 1 else None


def issuing_department(notice, directory):
    """B02.22 The signature block's contracting office decides the department; host and agent stay separate."""
    day = notice["date"]
    signer = _office(directory, notice["signature"]["office"], day)
    letterhead = _office(directory, notice["letterhead"], day)
    host = _office(directory, notice["host"], day)
    if signer is None or signer["role"] != "contracting":
        return {"notice": notice["id"], "status": "pending", "issuing_department": None, "contracting_office": None,
                "host": host and host["id"], "agent": None}
    agent = letterhead["id"] if letterhead and letterhead["role"] == "purchasing-agent" else None
    return {"notice": notice["id"], "status": "resolved", "issuing_department": signer["department"],
            "contracting_office": signer["id"], "host": host and host["id"], "agent": agent}


def match_reference(issuer_doc, bidding_doc):
    """B02.23 Issuer-scoped printed reference and lot label must match exactly, suffixes and zeros included."""
    reasons = [f for f in ("issuer", "reference", "lot") if issuer_doc[f] != bidding_doc[f]]
    return {"match": not reasons, "reasons": reasons, "same_title": issuer_doc["title"] == bidding_doc["title"]}


LABELS = {"display till": "listing_end", "last date of display": "listing_end",
          "last date and time for submission of bids": "submission_cutoff",
          "bid submission end date": "submission_cutoff"}


def _bind(rows):
    out = {}
    for row in rows:
        name = LABELS.get(" ".join(row["label"].split()).casefold())
        if name:
            out.setdefault(name, {"value": row["value"], "label": row["label"]})
    return out


def bind_display(listing, invitation):
    """B02.24 Bind each value to its labelled clause; the deadline comes only from the invitation's cutoff."""
    shown, printed = _bind(listing["fields"]), _bind(invitation["clauses"])
    cutoff, listing_end = printed.get("submission_cutoff"), shown.get("listing_end")
    flags = []
    if cutoff is None:
        flags.append("no-submission-clause")
    elif listing_end and listing_end["value"] > cutoff["value"][:10]:
        flags.append("listing-end-after-cutoff")
    return {"deadline": cutoff and cutoff["value"], "deadline_source": cutoff and "invitation: " + cutoff["label"],
            "listing_end": listing_end and listing_end["value"],
            "listing_source": listing_end and "listing: " + listing_end["label"], "flags": flags, "countdown": not flags}


def gap_report(target, expected, evidence):
    """B02.25 One target's chain: its own expected steps, dated evidence by step and explicit missing links."""
    evidenced, uncredited = {}, []
    for item in evidence:
        if item["target"] != target["name"]:
            continue
        need = target.get("scopes", {}).get(item["step"], "direct")
        if item["step"] in expected and item["scope"] == need and item.get("date"):
            evidenced.setdefault(item["step"], []).append({"date": item["date"], "cite": item["cite"]})
        else:
            uncredited.append({"step": item["step"], "scope": item["scope"], "cite": item["cite"]})
    missing = [step for step in expected if step not in evidenced]
    return {"target": target["name"], "expected": list(expected),
            "evidenced": {s: sorted(evidenced[s], key=lambda e: (e["date"], e["cite"])) for s in expected if s in evidenced},
            "missing": missing, "missing_count": len(missing), "uncredited": uncredited,
            "route_complete": not missing, "synthetic": True}


def write_reports(targets, evidence, out_dir):
    """B02.25 Write one separate file per target and return each file's digest."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    digests = {}
    for target in targets:
        report = gap_report(target, target["expected"], evidence)
        data = canon(report)
        (out / (target["slug"] + ".json")).write_bytes(data)
        digests[target["slug"]] = sha256(data)
    return digests


def read_reports(out_dir):
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(out_dir).glob("*.json"))}


def b03_readiness(reports):
    """B02-exit Each target with a complete evidenced route may proceed alone; the rest list their gaps."""
    return {slug: ("proceed" if r["route_complete"] else "hold:" + ",".join(r["missing"]))
            for slug, r in sorted(reports.items())}
