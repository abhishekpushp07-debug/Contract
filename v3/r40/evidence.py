"""R40 group 5 controls: final evidence (operating days, scorecard, frozen audit, verification gate, owner report)."""
from datetime import date, timedelta

from .core import Rejected, digest, seconds, utc

AUDIT_DAYS, OPERATING_DAYS = 14, 7


def live(record):
    """R40 Only a record marked real, carrying an evidence reference and no simulation flag, counts as live."""
    return record.get("kind") == "real" and bool(record.get("evidence")) and not record.get("simulated")


# R40.21 ------------------------------------------------------------------------------------------------------------
def operating_period(audit, checks, gaps, days=OPERATING_DAYS):
    """R40.21 Calendar after the completed 14-day audit; each day needs a real check; gaps are listed, never filled."""
    if audit.get("days") != AUDIT_DAYS or not audit.get("complete"):
        raise Rejected("audit_incomplete", days=audit.get("days"))
    first = date.fromisoformat(audit["start"]) + timedelta(days=AUDIT_DAYS)
    calendar, run, best = [], 0, 0
    for i in range(days):
        day = (first + timedelta(days=i)).isoformat()
        mine = [c for c in checks if c["day"] == day]
        real = [c for c in mine if live(c)]
        state = "real" if real else ("simulated_only" if mine else "no_check")
        run = run + 1 if real else 0
        best = max(best, run)
        calendar.append({"day": day, "state": state, "checks": sorted(c["evidence"] or "" for c in real),
                         "gaps": sorted(g["id"] for g in gaps if g["day"] == day)})
    early = sorted({c["day"] for c in checks if c["day"] < first.isoformat()})
    return {"first_day": first.isoformat(), "calendar": calendar, "longest_real_run": best,
            "qualified": best >= days and len(calendar) >= days,
            "not_counted": [d["day"] for d in calendar if d["state"] != "real"], "inside_audit": early}


# R40.22 ------------------------------------------------------------------------------------------------------------
RESOLVED = ("covered",)


def scorecard(registry, outcomes):
    """R40.22 Left-join every priority family and failed district to final outcomes; missing rows stay unresolved."""
    found = {o["id"]: o for o in outcomes if not o.get("simulated")}
    rows = []
    for entry in sorted(registry, key=lambda e: (e["kind"], e["id"])):
        outcome = found.get(entry["id"])
        rows.append({"id": entry["id"], "kind": entry["kind"], "prior": entry["status"],
                     "final": outcome["status"] if outcome else "unresolved", "outcome_row": outcome is not None})
    known = {e["id"] for e in registry}
    return {"rows": rows, "unresolved": [r["id"] for r in rows if r["final"] not in RESOLVED],
            "unregistered": sorted(o["id"] for o in outcomes if o["id"] not in known),
            "ignored_simulated": sorted(o["id"] for o in outcomes if o.get("simulated"))}


# R40.23 ------------------------------------------------------------------------------------------------------------
class FrozenAudit:
    """R40.23 Discovery times and missing IDs frozen at the cutoff; later repairs link to them without rewriting them."""

    def __init__(self, cutoff, published, discovered):
        rows, missing = {}, []
        for nid in sorted(published):
            seen = discovered.get(nid)
            if seen is not None and utc(seen) <= utc(cutoff):
                rows[nid] = {"published": published[nid], "first_discovery": seen,
                             "delay_seconds": seconds(published[nid], seen)}
            else:
                missing.append(nid)
        self.cutoff = cutoff
        self.frozen = {"cutoff": cutoff, "discoveries": rows, "missing": missing,
                       "counts": {"expected": len(published), "found": len(rows), "missing": len(missing)}}
        self.frozen_digest = digest(self.frozen)
        self.repairs = []

    def repair(self, notice_id, found_at, evidence):
        if notice_id not in self.frozen["missing"]:
            raise Rejected("not_a_frozen_miss", notice=notice_id)
        if utc(found_at) <= utc(self.cutoff):
            raise Rejected("repair_before_cutoff", notice=notice_id)
        if not live(evidence):
            raise Rejected("simulated_repair", notice=notice_id)
        row = {"notice": notice_id, "found_at": found_at, "evidence": evidence["evidence"]}
        if row in self.repairs:
            return False
        self.repairs.append(row)
        return True

    def report(self):
        if digest(self.frozen) != self.frozen_digest:
            raise Rejected("frozen_metrics_changed")
        repaired = {r["notice"] for r in self.repairs}
        return {"frozen": self.frozen, "frozen_digest": self.frozen_digest, "repairs": list(self.repairs),
                "still_missing": [n for n in self.frozen["missing"] if n not in repaired]}


# R40.24 ------------------------------------------------------------------------------------------------------------
REQUIRED = ("regressions", "typecheck", "clean_build")


def verification_gate(revision, results):
    """R40.24 Recovery verification completes only when regressions, type check and clean build pass on one revision."""
    by = {}
    for r in results:
        if r["check"] in by:
            raise Rejected("duplicate_result", check=r["check"])
        by[r["check"]] = r
    missing = [c for c in REQUIRED if c not in by or by[c].get("simulated")]
    other = [c for c in REQUIRED if c in by and by[c]["revision"] != revision]
    failing = [c for c in REQUIRED if c in by and c not in missing and by[c]["result"] != "pass"]
    complete = not (missing or other or failing)
    return {"revision": revision, "status": "complete" if complete else "incomplete", "failing": failing,
            "missing": missing, "other_revision": other, "results": {c: by.get(c, {}).get("result") for c in REQUIRED}}


# R40.25 ------------------------------------------------------------------------------------------------------------
def owner_report(matrix, approvals):
    """R40.25 Owner review report: verified scope, pending live examples and outstanding approvals (nothing is sent)."""
    verified, pending = [], []
    for row in sorted(matrix, key=lambda r: r["scope"]):
        citation = row.get("live_citation")
        if row["claim"] == "verified" and citation and live(citation):
            verified.append({"scope": row["scope"], "citation": citation["evidence"]})
        else:
            reason = "missing_live_citation" if row["claim"] == "verified" else row["claim"]
            pending.append({"scope": row["scope"], "reason": reason})
    outstanding = sorted(a["name"] for a in approvals if not a.get("granted"))
    return {"verified": verified, "pending_live": pending, "outstanding_approvals": outstanding,
            "deployment_authorised": False, "status": "draft_for_owner_review", "sent": False}
