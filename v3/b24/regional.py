"""B24 group 5 (regional checks): script digits, ownership totals, island evidence, local eligibility and omissions."""
import re
from collections import defaultdict

from v3.b24.common import Rejected, day, digit_scripts, ref_key


# ---------------------------------------------------------------- B24.21
def _skeleton(folded):
    return re.sub(r"\d", "#", folded)


def _digit_gap(a, b):
    da, db = re.sub(r"\D", "", a), re.sub(r"\D", "", b)
    return sum(x != y for x, y in zip(da, db)) if len(da) == len(db) else None


def reconcile_refs(local, feed):
    """B24.21 Match on folded digits keeping source glyphs; a one-digit Bengali/Odia conflict goes to page review."""
    feed_keys = {}
    for row in feed:
        feed_keys.setdefault(ref_key(row["ref"]), row)
    items, review = [], []
    for item in sorted(local, key=lambda i: i["id"]):
        key = ref_key(item["ref"])
        scripts = digit_scripts(item["ref"])
        row = {"id": item["id"], "channel": item["channel"], "glyphs": item["ref"], "folded": key, "scripts": scripts}
        if key in feed_keys:
            row.update(status="present", feed=feed_keys[key]["ref"])
        else:
            near = sorted(f["ref"] for k, f in feed_keys.items() if _skeleton(k) == _skeleton(key)
                          and _digit_gap(k, key) == 1)
            if near and set(scripts) & {"BENGALI", "ODIA"}:
                row.update(status="script-review", script_pair={"local": item["ref"], "feed": near[0]})
                review.append({"id": item["id"], "local": item["ref"], "folded": key, "feed": near,
                               "page": item["page"], "reason": "indic-digit-conflict"})
            else:
                row.update(status="absent-from-feed")
        items.append(row)
    return {"items": items, "review": review}


def count_missing(recon, resolutions=None):
    """B24.21 Count a notice missing only when it is absent outright or a page review ruled the pair different."""
    resolutions = resolutions or {}
    missing, open_review, matched = [], [], []
    for item in recon["items"]:
        if item["status"] == "absent-from-feed":
            missing.append(item["id"])
        elif item["status"] == "script-review":
            verdict = resolutions.get(item["id"])
            if verdict == "different":
                missing.append(item["id"])
            elif verdict == "same":
                matched.append(item["id"])
            else:
                open_review.append(item["id"])
        else:
            matched.append(item["id"])
    return {"missing": missing, "review_open": open_review, "matched": matched}


# ---------------------------------------------------------------- B24.22
def buyer_totals(contracts, entities, ownership):
    """B24.22 Count distinct contracts per signing entity ID; ownership feeds only a separate consolidated view."""
    signed = defaultdict(set)
    unattributed = set()
    for contract in contracts:
        signer = contract.get("signer_id")
        if signer in entities:
            signed[signer].add(contract["contract_id"])
        else:
            unattributed.add(contract["contract_id"])

    def root(entity):
        seen = set()
        while entity in ownership and entity not in seen:
            seen.add(entity)
            entity = ownership[entity]
        return entity

    consolidated = defaultdict(set)
    for signer, ids in signed.items():
        consolidated[root(signer)] |= ids
    return {"by_signer": {k: len(v) for k, v in sorted(signed.items())},
            "consolidated": {k: len(v) for k, v in sorted(consolidated.items())},
            "unattributed": sorted(unattributed)}


# ---------------------------------------------------------------- B24.23
def assign_island(notice, islands):
    """B24.23 Assign an island only from a delivery or consignee clause; billing geography stays in invoice fields."""
    clauses = notice.get("clauses", {})
    for basis in ("delivery", "consignee"):
        clause = clauses.get(basis)
        if clause and clause.get("island") in islands:
            return {"ref": ref_key(notice["ref"]), "island": clause["island"], "place": clause["place"],
                    "basis": basis, "status": "assigned", "billing": dict(notice.get("invoice", {}))}
    return {"ref": ref_key(notice["ref"]), "island": None, "place": None, "basis": None, "status": "unresolved",
            "reason": "no-island-delivery-clause", "billing": dict(notice.get("invoice", {}))}


# ---------------------------------------------------------------- B24.24
_RULED = {"different": "missing", "same": "present"}


def eligibility(announcement, window, scope):
    """B24.24 Scope, issue date and competitive terms decide eligibility before any feed comparison."""
    reasons = []
    if announcement["jurisdiction"] not in scope["jurisdictions"] or announcement["kind"] not in scope["kinds"]:
        reasons.append("out-of-scope")
    if not day(window["start"]) <= day(announcement["issued_on"]) <= day(window["end"]):
        reasons.append("issue-date-outside-window")
    if announcement["terms"] not in scope["competitive_terms"]:
        reasons.append("non-competitive-terms")
    return reasons


def check_local(announcements, feed, window, scope, resolutions=None):
    """B24.24 Compare only eligible local announcements with the feed; an ineligible one is never counted missing."""
    resolutions = resolutions or {}
    eligible, ineligible = [], []
    for item in sorted(announcements, key=lambda a: a["id"]):
        reasons = eligibility(item, window, scope)
        if reasons:
            ineligible.append({"id": item["id"], "channel": item["channel"], "status": "ineligible",
                               "reasons": reasons})
        else:
            eligible.append(item)
    recon = reconcile_refs(eligible, feed)
    items = []
    for row in recon["items"]:
        status = "missing" if row["status"] == "absent-from-feed" else row["status"]
        ruling = resolutions.get(row["id"]) if "script_pair" in row else None
        if ruling in _RULED:
            status = _RULED[ruling]
        entry = {"id": row["id"], "channel": row["channel"], "status": status, "eligibility": "confirmed"}
        if "script_pair" in row:
            entry["script_pair"] = row["script_pair"]
        if ruling in _RULED:
            entry["resolution"] = ruling
        items.append(entry)
    return {"items": items, "ineligible": ineligible, "review": recon["review"],
            "missing": [i["id"] for i in items if i["status"] == "missing"]}


# ---------------------------------------------------------------- B24.25
def omission_report(items, inaccessible, frame):
    """B24.25 Omissions by channel; a script pair with no page-review ruling stays apart from missing and present."""
    channels = {ch: {"sampled": 0, "present": 0, "missing": [], "inaccessible": [], "script_review": []}
                for ch in sorted(frame)}
    corrected = []
    for item in sorted(items, key=lambda i: i["id"]):
        status = item["status"]
        pair = item.get("script_pair")
        if pair and ref_key(pair["local"]) != ref_key(pair["feed"]):
            ruled = _RULED.get(item.get("resolution"), "script-review")
            if status != ruled:
                corrected.append(item["id"])
                status = ruled
        if status == "missing" and item.get("eligibility") != "confirmed":
            raise Rejected("missing-without-confirmed-eligibility", id=item["id"])
        bucket = channels.setdefault(item["channel"], {"sampled": 0, "present": 0, "missing": [], "inaccessible": [],
                                                       "script_review": []})
        bucket["sampled"] += 1
        if status == "present":
            bucket["present"] += 1
        elif status == "missing":
            bucket["missing"].append(item["id"])
        elif status == "script-review":
            bucket["script_review"].append(item["id"])
        else:
            raise Rejected("unknown-item-status", id=item["id"], status=status)
    for register in sorted(inaccessible, key=lambda r: r["id"]):
        bucket = channels.setdefault(register["channel"], {"sampled": 0, "present": 0, "missing": [],
                                                           "inaccessible": [], "script_review": []})
        bucket["sampled"] += 1
        bucket["inaccessible"].append(register["id"])
    totals = {"sampled": 0, "present": 0, "missing": 0, "inaccessible": 0, "script_review": 0}
    gaps = {}
    for ch, bucket in channels.items():
        totals["sampled"] += bucket["sampled"]
        totals["present"] += bucket["present"]
        for name in ("missing", "inaccessible", "script_review"):
            totals[name] += len(bucket[name])
        if bucket["sampled"] != frame.get(ch, 0):
            gaps[ch] = {"frame": frame.get(ch, 0), "accounted": bucket["sampled"]}
    return {"channels": channels, "totals": totals, "reconciles": not gaps, "unreconciled": gaps,
            "corrected_flags": corrected}


# ---------------------------------------------------------------- B24-5
def group_check(announcements, feed, window, scope, inaccessible, frame, resolutions=None):
    """B24-5 A script mismatch ends as a review item in the omission report, never as a counted absence."""
    local = check_local(announcements, feed, window, scope, resolutions)
    report = omission_report(local["items"], inaccessible, frame)
    counted = count_missing(reconcile_refs([a for a in announcements
                                            if a["id"] in {i["id"] for i in local["items"]}], feed), resolutions)
    return {"missing": sorted(i for b in report["channels"].values() for i in b["missing"]),
            "script_review": sorted(i for b in report["channels"].values() for i in b["script_review"]),
            "inaccessible": sorted(i for b in report["channels"].values() for i in b["inaccessible"]),
            "review_queue": [(r["id"], r["local"], r["feed"][0], r["page"]) for r in local["review"]],
            "ineligible": [i["id"] for i in local["ineligible"]], "counted": counted,
            "reconciles": report["reconciles"], "totals": report["totals"]}
