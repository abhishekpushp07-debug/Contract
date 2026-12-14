"""R39 gap repair: bound the gap, plan a permitted bounded rescan, recover revisions, compare search, check cohort."""
from datetime import date, timedelta

from indexing import index_projection  # reuse the versioned offline search store (stale/retry, never older)
from rights import evaluate  # reuse the dated, per-action permission engine for the recovery route

from v3.r39.core import Rejected

STAGES = ("capture", "parse", "index")


# R39.16 ---------------------------------------------------------------------------------------------------------
def bound_gap(observations, source):
    """R39.16 Earliest failure across stages, paired with the preceding success at that same stage."""
    rows = sorted((o for o in observations if o["source"] == source), key=lambda o: (o["at"], STAGES.index(o["stage"])))
    failure = next((o for o in rows if not o["ok"]), None)
    if failure is None:
        return {"source": source, "stage": None, "last_success": None, "first_failure": None, "bounded": True}
    same = [o for o in rows if o["stage"] == failure["stage"]]
    before = [o["at"] for o in same if o["ok"] and o["at"] < failure["at"]]
    after = [o["at"] for o in same if o["ok"] and o["at"] > failure["at"]]
    return {"source": source, "stage": failure["stage"], "last_success": before[-1] if before else None,
            "first_failure": failure["at"], "recovered_at": after[0] if after else None, "bounded": bool(before)}


# R39.17 ---------------------------------------------------------------------------------------------------------
def _day(text):
    return date.fromisoformat(text[:10])


def plan_rescan(request, approval, snapshots, resources, at):
    """R39.17 Intersect the missed dates with the approved period after a current listing grant for the route."""
    if request["source"] != approval["source"]:
        raise Rejected("source_not_approved", source=request["source"])
    asked = {"id": "rescan", "at": at, "resource": approval["source"], "action": "listing", "interval_minutes": 60}
    decision = evaluate({"snapshots": snapshots, "resources": resources, "requests": [asked]})["decisions"][0]
    if decision["status"] != "allow":
        raise Rejected("route_not_permitted", why=decision["reason"], snapshot=decision["snapshot"])
    start = max(_day(request["start"]), _day(approval["start"]))
    end = min(_day(request["end"]), _day(approval["end"]))  # end dates are exclusive
    if start >= end:
        raise Rejected("outside_approved_dates")
    pages = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days)]
    clipped = []
    if _day(request["start"]) < start:
        clipped.append([request["start"], start.isoformat()])
    if _day(request["end"]) > end:
        clipped.append([end.isoformat(), request["end"]])
    return {"source": approval["source"], "start": start.isoformat(), "end": end.isoformat(), "pages": pages,
            "max_requests": approval["max_requests"], "clipped": clipped, "snapshot": decision["snapshot"]}


class Budget:
    """R39.17 Source request budget: reserve before each recovery page, never overdraw."""

    def __init__(self, limit):
        self.limit, self.used = limit, 0

    def reserve(self):
        if self.used >= self.limit:
            return False
        self.used += 1
        return True


def run_rescan(plan, fetch, budget, cursor=0):
    """R39.17 / R39-4 Run pages from the cursor; stop on exhaustion or failure and keep the cursor (offline fetch)."""
    rows, ran = [], []
    for i in range(cursor, len(plan["pages"])):
        day = plan["pages"][i]
        if not (plan["start"] <= day < plan["end"]):
            raise Rejected("page_outside_plan", day=day)
        if not budget.reserve():
            return {"rows": rows, "ran": ran, "cursor": i, "stopped": "budget_exhausted", "requests": budget.used}
        page = fetch(plan["source"], day)
        if page is None:
            return {"rows": rows, "ran": ran, "cursor": i, "stopped": "page_failed", "requests": budget.used}
        ran.append(day)
        rows.extend(page)
    return {"rows": rows, "ran": ran, "cursor": len(plan["pages"]), "stopped": None, "requests": budget.used}


# R39.18 ---------------------------------------------------------------------------------------------------------
def recover(database, issuer, invitation, amendments=()):
    """R39.18 Upsert a missed invitation by verified issuer and reference, then replay amendments by revision."""
    batch = [invitation] + sorted(amendments, key=lambda r: r["revision"])
    for row in batch:
        if row["buyer"] != issuer["buyer"] or row["reference"] != issuer["reference"]:
            raise Rejected("issuer_unverified", revision=row["revision"])
        if (row["tender_id"], row["lot"]) != (invitation["tender_id"], invitation["lot"]):
            raise Rejected("amendment_not_linked", revision=row["revision"])
    report = index_projection({"revisions": batch}, database=database)
    return {"writes": [(w["revision"], w["status"]) for w in report["writes"]],
            "documents": sorted((d["tender_id"], d["lot"], d["revision"]) for d in report["documents"]),
            "fingerprints": {(d["tender_id"], d["lot"]): d["fingerprint"] for d in report["documents"]},
            "report": report}


def ingest(database, rows):
    """R39-4 Index recovered page rows in revision order; the store only adds or advances, never deletes."""
    batch = sorted(rows, key=lambda r: (r["tender_id"], r["lot"], r["revision"]))
    report = index_projection({"revisions": batch}, database=database)
    return [(w["revision"], w["status"]) for w in report["writes"]]


def known(database):
    """R39-4 Current (tender, lot) -> revision held by the local search store."""
    docs = index_projection({"revisions": []}, database=database)["documents"]
    return {(d["tender_id"], d["lot"]): d["revision"] for d in docs}


# R39.19 ---------------------------------------------------------------------------------------------------------
def search_row(documents, tender_id):
    """R39.19 Aggregate a tender's indexed lot documents into one comparable search row."""
    docs = [d for d in documents if d["tender_id"] == tender_id]
    buyers = sorted({d["buyer"] for d in docs})
    return {"tender": tender_id, "buyer": buyers[0] if len(buyers) == 1 else buyers,
            "lots": {d["lot"]: d["deadline_utc"] for d in docs}}


def compare_projection(row, official):
    """R39.19 The corrected row must match the official buyer, each open lot's cutoff and the set of open lots."""
    open_lots = {k: v["cutoff"] for k, v in official["lots"].items() if v["status"] == "open"}
    problems = []
    if row["buyer"] != official["buyer"]:
        problems.append("buyer_mismatch")
    problems += [f"inactive_lot_listed:{k}" for k in sorted(set(row["lots"]) - set(open_lots))]
    problems += [f"open_lot_missing:{k}" for k in sorted(set(open_lots) - set(row["lots"]))]
    problems += [f"cutoff_mismatch:{k}" for k in sorted(set(open_lots) & set(row["lots"]))
                 if row["lots"][k] != open_lots[k]]
    return {"tender": row["tender"], "verified": not problems, "problems": problems}


# R39.20 ---------------------------------------------------------------------------------------------------------
HEADER = ["Reference", "Title", "Deadline"]


def parse_table(markup):
    """R39.20 The shared table-3 parser: refuses a page whose header row changed."""
    header = [cell.split("</th>")[0] for cell in markup.split("<th>")[1:]]
    if header != HEADER:
        raise Rejected("header_changed", header=header)
    return [row.split("<td>")[1].split("</td>")[0] for row in markup.split("<tr>")[2:]]


def cohort_check(departments, failing, samples, parse=parse_table):
    """R39.20 Replay permitted samples for every department sharing the failing parser version and input format."""
    key = next((d["parser"], d["format"]) for d in departments if d["id"] == failing)
    cohort = sorted(d["id"] for d in departments if (d["parser"], d["format"]) == key)
    out = {"key": list(key), "cohort": cohort, "failing": [], "passing": [], "not_replayed": []}
    for dept in cohort:
        sample = samples.get(dept)
        if not sample or not sample["permitted"]:
            out["not_replayed"].append(dept)
            continue
        try:
            parse(sample["markup"])
            out["passing"].append(dept)
        except Rejected:
            out["failing"].append(dept)
    return out
