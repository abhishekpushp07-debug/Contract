"""B28 group 5 (India reconciliation): state and UT codes, central vs local buyers, register gaps, issuer gaps."""
from collections import Counter

from v3.b28.common import Rejected, day, fold

EVENTS = ("invitation", "amendment", "cancellation")


# ---------------------------------------------------------------- B28.21
def reconcile_states(roster, reference):
    """B28.21 Distinct roster codes compared both ways with the dated 28-state set; every repeated code reported."""
    day(reference["dated"])
    if len(reference["codes"]) != 28:
        raise Rejected("reference-not-28", edition=reference["edition"], size=len(reference["codes"]))
    counts = Counter(r["code"] for r in roster)
    codes, ref = set(counts), set(reference["codes"])
    missing, extra = sorted(ref - codes), sorted(codes - ref)
    duplicates = sorted(c for c, n in counts.items() if n > 1)
    return {"edition": reference["edition"], "rows": len(roster), "distinct": len(codes), "missing": missing,
            "extra": extra, "duplicates": duplicates,
            "status": "reconciled" if not (missing or extra or duplicates) else "failed"}


# ---------------------------------------------------------------- B28.22
def ut_name_map(reference):
    """B28.22 Current UT names plus predecessor names of mergers in force on the reference date."""
    names = {fold(n): c for c, n in reference["codes"].items()}
    legacy = {}
    for order in reference["mergers"]:
        if day(order["effective"]) <= day(reference["dated"]):
            for name in order["predecessors"]:
                legacy[fold(name)] = order["into"]
    return names, legacy


def reconcile_uts(roster, reference):
    """B28.22 Map historical names through the merger order, then match all eight UT codes one by one."""
    if len(reference["codes"]) != 8:
        raise Rejected("reference-not-8", edition=reference["edition"], size=len(reference["codes"]))
    names, legacy = ut_name_map(reference)
    hits, unmapped = {}, []
    for row in roster:
        key = fold(row["name"])
        code = names.get(key) or legacy.get(key)
        if code is None:
            unmapped.append(row["name"])
            continue
        hits.setdefault(code, []).append(row["name"])
    table = {}
    for code in sorted(reference["codes"]):
        got = hits.get(code, [])
        if not got:
            table[code] = {"status": "missing", "names": []}
        elif len(got) == 1:
            table[code] = {"status": "matched", "names": got}
        elif len(set(map(fold, got))) == len(got) and all(fold(n) in legacy for n in got):
            table[code] = {"status": "consolidated", "names": got}
        else:
            table[code] = {"status": "duplicate", "names": got}
    bad = sorted(c for c, v in table.items() if v["status"] in ("missing", "duplicate"))
    return {"edition": reference["edition"], "rows": len(roster), "table": table, "unmapped": unmapped,
            "missing": sorted(c for c, v in table.items() if v["status"] == "missing"),
            "duplicates": sorted(c for c, v in table.items() if v["status"] == "duplicate"),
            "status": "reconciled" if not (bad or unmapped) else "failed"}


# ---------------------------------------------------------------- B28.23
def tally_buyers(listings, register):
    """B28.23 Join listings to the national register on legal identity; tally by controlling tier, central never local."""
    tiers = {"central": set(), "state": set(), "local": set()}
    local_totals, central_local, unmatched = {}, [], []
    for row in sorted(listings, key=lambda r: r["id"]):
        entry = register.get(row.get("legal_id"))
        if entry is None:
            unmatched.append(row["id"])
            continue
        tiers[entry["tier"]].add(row["legal_id"])
        if row["channel"] != "local":
            continue
        if entry["tier"] == "central":
            central_local.append({"listing": row["id"], "legal_id": row["legal_id"], "state": row["state"]})
            continue
        if entry["state"] != row["state"]:
            raise Rejected("listing-state-differs", listing=row["id"])
        local_totals.setdefault(row["state"], set()).add(row["legal_id"])
    return {"national_roster": {t: sorted(v) for t, v in tiers.items()},
            "national_counts": {t: len(v) for t, v in tiers.items()},
            "local_totals": {s: len(v) for s, v in sorted(local_totals.items())},
            "central_listed_locally": central_local, "unmatched": unmatched}


# ---------------------------------------------------------------- B28.24
MEDIA = ("paper", "digital")
ACCESS = ("office-inspection", "restricted", "open")


def register_gaps(authorities):
    """B28.24 Medium and access logged apart; paper-only and restricted digital registers are separate gap groups."""
    log, gaps = [], {"paper-only": [], "restricted-digital": []}
    for a in sorted(authorities, key=lambda a: a["authority"]):
        if a.get("medium") not in MEDIA or a.get("access") not in ACCESS:
            raise Rejected("medium-or-access-unknown", authority=a["authority"])
        log.append({"authority": a["authority"], "medium": a["medium"], "access": a["access"]})
        if a["medium"] == "paper":
            gaps["paper-only"].append(a["authority"])
        elif a["access"] != "open":
            gaps["restricted-digital"].append(a["authority"])
    return {"log": log, "gaps": gaps, "counts": {k: len(v) for k, v in gaps.items()}}


# ---------------------------------------------------------------- B28.25
def issuer_gaps(issuers, evidence):
    """B28.25 Expand each issuer into invitation, amendment and cancellation rows; unmatched rows are named gaps."""
    found = {}
    for e in evidence:
        if e["event"] not in EVENTS:
            raise Rejected("event-type-unknown", sample=e["sample"])
        if e["issuer"] not in issuers:
            raise Rejected("issuer-not-expanded", sample=e["sample"])
        found.setdefault((e["issuer"], e["event"]), []).append(e["sample"])
    rows, gaps = [], []
    for issuer in sorted(issuers):
        for event in EVENTS:
            samples = sorted(found.get((issuer, event), []))
            rows.append({"issuer": issuer, "event": event, "status": "matched" if samples else "gap", "samples": samples})
            if not samples:
                gaps.append("%s|%s" % (issuer, event))
    unmatched = {}
    for gap in gaps:
        issuer, event = gap.split("|")
        unmatched.setdefault(issuer, []).append(event)
    return {"rows": rows, "gaps": gaps, "unmatched_issuers": unmatched,
            "national_statement": "withheld" if gaps else "permitted-offline"}


# ---------------------------------------------------------------- B28-5
def reconcile_india(master, states_ref, uts_ref):
    """B28-5 Reconcile the 36-row master list; a jurisdiction listed twice never stands in for a missing one."""
    state_names = {fold(n): c for c, n in states_ref["codes"].items()}
    states = [{"code": state_names.get(fold(r["name"]), "?" + r["name"]), "name": r["name"]}
              for r in master if r["type"] == "State"]
    uts = [r for r in master if r["type"] == "UT"]
    s, u = reconcile_states(states, states_ref), reconcile_uts(uts, uts_ref)
    gaps = (["missing-state:" + c for c in s["missing"]] + ["duplicate-state:" + c for c in s["duplicates"]]
            + ["unlisted-state:" + c for c in s["extra"]] + ["missing-UT:" + c for c in u["missing"]]
            + ["duplicate-UT:" + c for c in u["duplicates"]] + ["unlisted-UT:" + n for n in u["unmapped"]])
    measured = sorted([c for c in set(r["code"] for r in states) if c in states_ref["codes"]]
                      + [c for c, v in u["table"].items() if v["status"] != "missing"])
    return {"rows": len(master), "states": s["status"], "uts": u["status"], "measured": measured,
            "measured_count": len(measured), "gaps": gaps,
            "status": "reconciled" if s["status"] == u["status"] == "reconciled" else "failed",
            "india_statement": "permitted-offline" if not gaps else "withheld"}
