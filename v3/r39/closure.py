"""R39 case closure: recovery evidence chain, access exclusions, safe status, recurring misses and repair timings."""
from copy import deepcopy

from rights import evaluate  # reuse the dated, per-action permission engine for the pre-run recheck

from v3.r39.core import Rejected, digest, seconds


# R39.21 ---------------------------------------------------------------------------------------------------------
def recovery_chain(notice, write, result, documents):
    """R39.21 Official citation -> verified indexed revision -> observed search result, each link consistent."""
    for link, value in (("notice_citation", notice and notice.get("citation")), ("verified_revision", write),
                        ("search_result", result)):
        if not value:
            raise Rejected("chain_incomplete", link=link)
    if write["status"] not in ("indexed", "retry") or write["revision"] != notice["revision"]:
        raise Rejected("revision_unverified")
    doc = next((d for d in documents if d["key"] == write["key"]), None)
    if doc is None or doc["revision"] != write["revision"] or doc["citation"] != notice["citation"]:
        raise Rejected("citation_mismatch")
    if (result["key"], result["revision"], result["tender_id"], result["lot"]) != \
            (write["key"], write["revision"], notice["tender_id"], notice["lot"]):
        raise Rejected("search_result_mismatch")
    chain = {"citation": notice["citation"], "revision": write["revision"], "fingerprint": write["fingerprint"],
             "search_key": result["key"], "tender_id": notice["tender_id"], "lot": notice["lot"]}
    return {"status": "verified", "chain": chain, "digest": digest(chain)}


# R39.22 ---------------------------------------------------------------------------------------------------------
def recheck_and_run(jobs, snapshots, resources, run):
    """R39.22 Recheck the route grant before each queued rescan; a refusal cancels it with a dated exclusion."""
    asks = [{"id": j["job"], "at": j["run_at"], "resource": j["source"], "action": "listing", "interval_minutes": 60}
            for j in jobs]
    decisions = evaluate({"snapshots": snapshots, "resources": resources, "requests": asks})["decisions"]
    ran, excluded = [], []
    for job, d in zip(jobs, decisions):
        if d["status"] == "allow":
            ran.append({"job": job["job"], "result": run(job)})
            continue
        snap = next((s for s in snapshots if s["id"] == d["snapshot"]), None)
        excluded.append({"job": job["job"], "source": job["source"], "reason": d["reason"],
                         "date": job["run_at"][:10], "snapshot": d["snapshot"],
                         "evidence": snap["evidence"] if snap else None, "status": "cancelled"})
    return {"ran": ran, "excluded": excluded}


# R39.23 ---------------------------------------------------------------------------------------------------------
SAFE = ("opened_on", "progress", "reference", "updated_on")
PROGRESS = {"received": "Received", "diagnosed": "Under investigation", "scheduled": "Repair scheduled",
            "recovered": "Recovered and searchable", "documented_exclusion": "Closed: source not collected",
            "reopened": "Reopened"}


def status_view(ref, case):
    """R39.23 Authorised status projection: progress and safe dates only."""
    key = case.get("outcome") or case["state"]
    return {"reference": ref, "progress": PROGRESS[key], "opened_on": case["opened_at"][:10],
            "updated_on": case["updated_at"][:10]}


def check_status(response):
    """R39.23 Refuse a status response carrying any field outside the safe projection."""
    extra = sorted(set(response) - set(SAFE))
    if extra:
        raise Rejected("private_field", fields=extra)
    return response


# R39.24 ---------------------------------------------------------------------------------------------------------
def reopen(closed, miss, variants):
    """R39.24 Reopen the prior case for the same source and failure reason, append evidence, flag route variants."""
    match = next((c for c in closed if c["source"] == miss["source"] and c["reason"] == miss["reason"]), None)
    related = sorted(v for v in variants.get(miss["source"], []) if v != miss["variant"])
    if match is None:
        return {"status": "new_case", "case": None, "flagged_variants": related}
    case = match
    if miss["evidence"] not in case["evidence"]:
        case["evidence"].append(miss["evidence"])
    if miss["variant"] not in case["variants_seen"]:
        case["variants_seen"].append(miss["variant"])
    case["state"] = "reopened"
    return {"status": "reopened", "case": case["ref"], "evidence": list(case["evidence"]),
            "variants_seen": list(case["variants_seen"]), "flagged_variants": related}


# R39.25 ---------------------------------------------------------------------------------------------------------
def intervals(times):
    """R39.25 Intake->diagnosis and diagnosis->verified recovery, measured separately; unfinished ones stay open."""
    def span(start, end):
        if times.get(start) and times.get(end):
            return {"seconds": seconds(times[start], times[end]), "open": False}
        return {"seconds": None, "open": True}
    out = {"intake_to_diagnosis": span("intake_at", "diagnosed_at"),
           "diagnosis_to_recovery": span("diagnosed_at", "recovered_at")}
    if times.get("recovered_at") and not times.get("recovery_verified"):
        out["diagnosis_to_recovery"] = {"seconds": None, "open": True, "note": "recovery_unverified"}
    return deepcopy(out)
