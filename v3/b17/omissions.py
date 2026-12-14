"""B17 group 5 controls: per-dimension coverage, window continuity, quiet-department audits, outage recovery, approval."""
import json
from datetime import timedelta
from pathlib import Path

from v3.b17.common import Ledger, at, canon, digest

DIMENSIONS = ("department", "buyer", "local_body", "channel")


def coverage(registers, checks, exceptions):
    """B17.21 Four denominators; each entity joins only its own latest successful check, else an exception or pending."""
    out = {}
    for dim in DIMENSIONS:
        reg = registers[dim]
        ids = [r["id"] for r in reg["rows"]] if "rows" in reg else list(reg["ids"])
        rows = {}
        for eid in ids:
            wins = sorted((c for c in checks if c["dimension"] == dim and c["id"] == eid and c["ok"]),
                          key=lambda c: c["at"])
            if wins:
                rows[eid] = {"state": "evidence", "last_success": wins[-1]["at"], "evidence": wins[-1]["evidence"]}
            elif eid in exceptions:
                rows[eid] = {"state": "exception", "signed": exceptions[eid]["signed"],
                             "reason": exceptions[eid]["reason"]}
            else:
                rows[eid] = {"state": "pending-verification"}
        counts = {s: sum(1 for r in rows.values() if r["state"] == s)
                  for s in ("evidence", "exception", "pending-verification")}
        out[dim] = {"as_of": reg["as_of"], "denominator": len(ids), "counts": counts, "rows": dict(sorted(rows.items()))}
    return out


def statewide_totals(cov):
    """B17-5 Statewide totals never collapse a pending row: each dimension lists its pending IDs by name."""
    return {dim: {"denominator": v["denominator"], "evidence": v["counts"]["evidence"],
                  "exception": v["counts"]["exception"],
                  "pending": sorted(k for k, r in v["rows"].items() if r["state"] == "pending-verification"),
                  "complete": v["counts"]["pending-verification"] == 0} for dim, v in cov.items()}


def window_complete(window):
    """B17.22 Check page sequence, repeats and transfer lengths before comparing the window's total."""
    problems, seen = [], {}
    cursors = [p["cursor"] for p in window["pages"]]
    missing = [c for c in range(1, max(cursors) + 1) if c not in cursors]
    if missing:
        problems.append({"reason": "missing-page", "cursors": missing})
    for p in window["pages"]:
        if p["length"] != p["content_length"]:
            problems.append({"reason": "partial-download", "cursor": p["cursor"], "length": p["length"],
                             "content_length": p["content_length"]})
        if p["page_no"] != p["cursor"]:
            problems.append({"reason": "page-cursor-mismatch", "cursor": p["cursor"], "page_no": p["page_no"]})
        body = digest(sorted(p["refs"]))
        if body in seen:
            problems.append({"reason": "repeated-page", "cursor": p["cursor"], "same_as": seen[body]})
        seen.setdefault(body, p["cursor"])
    refs = sorted({r for p in window["pages"] for r in p["refs"]})
    total = None
    if not problems:
        total = len(refs)
        if total != window["declared_total"]:
            problems.append({"reason": "count-mismatch", "declared": window["declared_total"], "observed": total})
    return {"window": window["window"], "range": window["range"], "pages": cursors, "total": total,
            "state": "complete" if not problems else "incomplete", "problems": problems,
            "refs_digest": digest(refs)}


def _valid_empty(r):
    return r["status"] == 200 and r["count"] == 0 and r.get("empty_marker")


def quiet_audit(pairs):
    """B17.23 Zero activity needs a valid empty primary and a dated valid empty second check for the same period."""
    out = {}
    for p in pairs:
        prim, sec = p["primary"], p["second"]
        row = {"period": p["period"], "primary_count": prim["count"], "second_count": sec and sec["count"],
               "second_kind": sec and sec["kind"], "second_at": sec and sec.get("at")}
        if prim["status"] != 200:
            row["decision"] = "access-failure-primary"
        elif prim["count"]:
            row["decision"] = "active"
        elif not _valid_empty(prim):
            row["decision"] = "unverified-empty"
        elif sec is None or not sec.get("at"):
            row["decision"] = "pending-second-check"
        elif sec["period"] != p["period"]:
            row["decision"] = "pending-second-check"
            row["note"] = "second-check-period-mismatch"
        elif sec["status"] != 200:
            row["decision"] = "access-failure-unverified"
        elif sec["count"]:
            row["decision"] = "activity-found-by-second-check"
        elif _valid_empty(sec):
            row["decision"] = "zero-activity"
        else:
            row["decision"] = "unverified-empty"
        out[p["dept"]] = row
    return out


class Recovery:
    """B17.24 Resume from the last success minus an overlap and replay events against persistent records and alerts."""

    def __init__(self, store, prior_records):
        self.store = Path(store)
        self.records_path = self.store / "records.json"
        self.alerts = Ledger(self.store / "alerts.jsonl")
        if not self.records_path.exists():
            self.records_path.write_bytes(canon(prior_records))
            for ref, rec in sorted(prior_records.items()):
                self.alerts.put("notice|" + ref, {"ref": ref, "at": rec["first_seen"]})

    def records(self):
        return json.loads(self.records_path.read_text(encoding="utf-8"))

    def catch_up(self, events, last_success, outage, now, overlap_minutes):
        start = at(last_success) - timedelta(minutes=overlap_minutes)
        window = sorted((e for e in events if start <= at(e["at"]) <= at(now)), key=lambda e: (e["at"], e["id"]))
        records, sent, held = self.records(), [], []
        for e in window:
            if e["kind"] == "notice":
                records.setdefault(e["ref"], {"ref": e["ref"], "first_seen": e["at"], "fields": dict(e["fields"]),
                                              "amendments": []})
                key, body = "notice|" + e["ref"], {"ref": e["ref"], "at": e["at"]}
            else:
                rec = records.get(e["ref"])
                if rec is None:
                    held.append(e["id"])
                    continue
                if e["number"] not in rec["amendments"]:
                    rec["fields"].update(e["fields"])
                    rec["amendments"].append(e["number"])
                key, body = "amendment|%s|%d" % (e["ref"], e["number"]), {"ref": e["ref"], "fields": e["fields"]}
            if self.alerts.put(key, body) == "written":
                sent.append(key)
        new_bytes = canon(records)
        if new_bytes != self.records_path.read_bytes():
            self.records_path.write_bytes(new_bytes)
        covered = start <= at(outage[0]) and at(now) >= at(outage[1])
        return {"window": [start.isoformat(), at(now).isoformat()], "replayed": [e["id"] for e in window],
                "alerts_sent": sent, "held": held, "backfilled": covered,
                "gap": "cleared" if covered and not held else "open"}


def approve(routes, exceptions, directory, on):
    """B17.25 Join required routes to signed exceptions; any unresolved route or directory row withholds the claim."""
    rows, open_gaps, reasons = {}, [], []
    for r in routes:
        if r["status"] == "covered":
            rows[r["id"]] = {"state": "covered"}
            continue
        exc = exceptions.get(r["id"]) or {}
        missing = [f for f in ("signed", "owner", "next_review", "evidence") if not exc.get(f)]
        if not missing and exc["next_review"] < on:
            missing = ["next_review-overdue"]
        if missing:
            rows[r["id"]] = {"state": "unresolved", "missing": missing}
            reasons.append("route-unresolved:" + r["id"])
        else:
            rows[r["id"]] = {"state": "signed-exception", "signed": exc["signed"]}
            open_gaps.append({"route": r["id"], "owner": exc["owner"], "next_check": exc["next_review"],
                              "evidence": exc["evidence"]})
    if not directory["current"]:
        reasons.insert(0, "directory-not-current")
    reasons[0:0] = ["directory-row-unresolved:" + x for x in directory["unresolved_rows"]]
    claim = None if reasons else ("all-departments-with-signed-exceptions" if open_gaps else "all-departments")
    return {"routes": rows, "open_gaps": open_gaps, "claim": claim, "withheld": reasons,
            "directory_as_of": directory["as_of"]}
