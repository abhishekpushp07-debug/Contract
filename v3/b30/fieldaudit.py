"""B30 group 5 (field audit): rotation, family scorecards, two-way comparisons, fallback yield and scoped acceptance."""
from decimal import Decimal
from statistics import median

from audit.engine import _metric  # reuse the Wilson-interval rate used by the audit module
from sampling.design import METHOD, digest as rank_digest  # reuse the seeded sha256 ranking

from .common import Rejected, digest, instant, minutes

PRIORITIES = {"B05": "CPWD", "B06": "GeM", "B07": "Railways", "B08": "NHAI", "B11": "Bihar eProc2",
              "B12": "Andhra Pradesh", "B13": "Uttar Pradesh", "B14": "Madhya Pradesh", "B15": "Delhi NCT",
              "B16": "Maharashtra", "B17": "Gujarat", "B18": "Karnataka", "B19": "West Bengal"}
DECISIONS = ("rights", "monitoring", "quality")
DIRECT_EVENTS = ("invitation", "amendment")


def freeze_rotation(reference, primaries, draws, blockers, seed, per_day=3):
    """B30.21 Freeze a seeded rotation over all 36 codes, each with an independent local draw, blockers retained."""
    codes = sorted(reference["codes"])
    if len(codes) != 36:
        raise Rejected("roster-not-36", edition=reference["edition"], count=len(codes))
    missing = [c for c in codes if c not in draws]
    if missing:
        raise Rejected("local-draw-missing", codes=missing)
    dependent = [c for c in codes if draws[c]["selected_by"] == "product" or draws[c]["route"] == primaries[c]]
    if dependent:
        raise Rejected("local-draw-not-independent", codes=dependent)
    ranked = sorted(codes, key=lambda c: (rank_digest([METHOD, seed, reference["edition"], c]), c))
    rotation = [{"slot": i // per_day + 1, "code": c, "local_draw": draws[c]["buyer"], "local_route": draws[c]["route"],
                 "primary": "blocked" if c in blockers else "open", "blocker": blockers.get(c)}
                for i, c in enumerate(ranked)]
    return {"edition": reference["edition"], "seed": seed, "method": METHOD, "count": len(rotation),
            "blocked": sorted(blockers), "rotation": rotation, "frozen": digest(rotation)}


def family_report(family):
    """B30.22 Score one family from its frozen pre-repair sample; later recoveries are listed apart."""
    frozen = instant(family["frozen_at"])
    pre = [r for r in family["export"] if instant(r["added_at"]) <= frozen]
    late = sorted({r["id"] for r in family["export"] if instant(r["added_at"]) > frozen})
    truth = {t["id"]: t for t in family["truth"]}
    first, copies = {}, 0
    for row in pre:
        if row["id"] in first:
            copies += 1 if row["id"] in truth else 0
            continue
        first[row["id"]] = row
    matched = sorted(i for i in truth if i in first)
    missing = sorted(i for i in truth if i not in first)
    correct = [i for i in matched if first[i]["identity_ok"]]
    wrong = [i for i in matched if not first[i]["identity_ok"]]
    expected = sum(truth[i]["files"] for i in matched)
    found = sum(min(first[i]["files_found"], truth[i]["files"]) for i in matched)
    lags = sorted(minutes(instant(first[i]["seen_at"]), instant(truth[i]["published_at"])) for i in matched
                  if "T" in truth[i]["published_at"])
    return {"family": family["family"], "frozen_at": family["frozen_at"],
            "recall": _metric({"matched": matched, "missing": missing}), "missed": missing,
            "accuracy": _metric({"matched": correct, "missing": wrong}), "duplicates": copies,
            "files": {"found": found, "expected": expected, "missing": expected - found},
            "delay": {"n": len(lags), "median": median(lags) if lags else None, "max": lags[-1] if lags else None},
            "sample": {"proposed": family["proposed"], "observed": len(truth),
                       "shortfall": max(0, family["proposed"] - len(truth))},
            "recovered_after_freeze": late}


def family_reports(families):
    return {f["family"]: family_report(f) for f in families}


def compare_lists(official, vendor, pages, board):
    """B30.23 Compare official-first and vendor-first; a paywall is unknown both ways, vendor-only leads unresolved."""
    by_ref = {}
    for lead in vendor["leads"]:
        if lead["official_ref"]:
            by_ref.setdefault(lead["official_ref"], lead)
    official_first = {}
    for ref in sorted(official["ids"]):
        lead = by_ref.get(ref)
        if lead is None:
            official_first[ref] = "not-in-vendor"
        elif pages[lead["lead"]] == "paywall":
            official_first[ref] = "unknown"
        else:
            official_first[ref] = "found"
    vendor_first = {}
    known = set(official["ids"]) | set(board["ids"])
    for lead in sorted(vendor["leads"], key=lambda x: x["lead"]):
        if pages[lead["lead"]] == "paywall":
            vendor_first[lead["lead"]] = "unknown"
        elif lead["official_ref"] in known:
            vendor_first[lead["lead"]] = "confirmed"
        else:
            vendor_first[lead["lead"]] = "unresolved"

    def tally(rows):
        out = {}
        for v in rows.values():
            out[v] = out.get(v, 0) + 1
        return dict(sorted(out.items()))
    return {"official_first": official_first, "vendor_first": vendor_first,
            "summary": {"official_first": tally(official_first), "vendor_first": tally(vendor_first)}}


def fallback_yield(primary, fallbacks):
    """B30.24 Divide each fallback's cost by verified IDs not already known; zero gain is flagged, classes kept."""
    seen = set(primary)
    rows = []
    for fb in fallbacks:
        verified = {r["id"] for r in fb["recovered"] if r["verified"]}
        new = sorted(verified - seen)
        seen |= set(new)
        cost = Decimal(fb["cost"])
        rows.append({"fallback": fb["name"], "cost": str(cost), "recovered": len(fb["recovered"]),
                     "already_known": sorted(verified - set(new)),
                     "unverified": sorted(r["id"] for r in fb["recovered"] if not r["verified"]),
                     "additional": new, "cost_per_additional": str((cost / len(new)).quantize(Decimal("0.01")))
                     if new else None, "flags": [] if new else ["zero-recovery"],
                     "unresolved_classes": sorted(fb["unresolved"])})
    return {"primary": len(primary), "fallbacks": rows, "total_additional": len(seen) - len(set(primary))}


def scoped_acceptance(decisions, snapshot):
    """B30.25 Full acceptance needs all 13 priorities with three decisions and direct events; a trial never counts."""
    in_scope, excluded = [], []
    for pid in sorted(PRIORITIES):
        d = decisions.get(pid, {})
        gaps = [k for k in DECISIONS if d.get(k) != "accepted"]
        gaps += ["direct-%s-evidence" % e for e in DIRECT_EVENTS if not d.get("events", {}).get(e)]
        if gaps:
            excluded.append({"priority": pid, "family": PRIORITIES[pid], "missing": gaps})
        else:
            in_scope.append(pid)
    reasons = []
    if excluded:
        reasons.append("priorities-incomplete")
    if snapshot["kind"] == "trial":
        reasons.append("trial-snapshot-not-approval")
    return {"snapshot": snapshot["id"], "kind": snapshot["kind"], "in_scope": in_scope, "excluded": excluded,
            "full_acceptance": not reasons, "reasons": reasons, "deployment": "none", "approval_recorded": False}


def group_check(fx):
    """B30-5 A listing recovered after the comparison stays a miss in the frozen recall score."""
    rotation = freeze_rotation(fx["reference"], fx["primaries"], fx["draws"], fx["blockers"], fx["seed"])
    before = family_report(fx["family"])
    comparison = compare_lists(fx["official"], fx["vendor"], fx["pages"], fx["board"])
    recovery = fallback_yield(fx["primary"], fx["fallbacks"])
    repaired = dict(fx["family"], export=fx["family"]["export"] + fx["recovered_rows"])
    after = family_report(repaired)
    acceptance = scoped_acceptance(fx["decisions"], fx["snapshot"])
    return {"rotation": rotation["frozen"], "scheduled": rotation["count"],
            "recall_before": before["recall"], "recall_after_recovery": after["recall"],
            "missed": after["missed"], "recovered_after_freeze": after["recovered_after_freeze"],
            "comparison": comparison["summary"], "additional": recovery["total_additional"],
            "full_acceptance": acceptance["full_acceptance"]}
