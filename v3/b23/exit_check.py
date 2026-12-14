"""B23 exit (offline): four jurisdictions, local authorities across legacy names, and a district-only tender."""
from v3.b23 import dnhdd as D
from v3.b23 import regional as X
from v3.b23.common import Rejected, digest, ref_key


def district_absence(capture, state_index):
    """B23-exit A district tender is absent from the state index only with a signed capture and a complete index."""
    present = any(r["issuer"] == capture["issuer"] and ref_key(r["ref"]) == ref_key(capture["ref"])
                  for r in state_index["rows"])
    if present:
        return "present"
    evidence = capture.get("evidence") or {}
    permits = (evidence.get("kind") == "signed-notice" and bool(evidence.get("captured_on"))
               and state_index.get("complete") is True and bool(state_index.get("dated")))
    return "confirmed-absent" if permits else "held-insufficient-evidence"


def exit_check(samples, gaps, juris_aliases, registry_rows, aliases, rosters, names, verified, listed, on,
               capture, state_index):
    """B23-exit Verify four jurisdictions, keep authorities across legacy names, hold uncertain rows intact."""
    local = X.local_samples(samples, gaps, juris_aliases)
    tenders, held = [], []
    for row in registry_rows:
        try:
            tenders.extend(D.works_tenders([row], aliases)["tenders"])
        except Rejected as err:
            held.append({"notice": row["id"], "reason": err.reason, "row_digest": digest(row)})
    missing = X.missing_authorities(rosters, names, verified, listed, on)
    absence = district_absence(capture, state_index)
    checks = {"four_jurisdictions": local["complete"] and local["count"] == 4,
              "single_merged_ut": sorted({t["territory"] for t in tenders}) == [D.MERGED_UT],
              "legacy_names_preserved": all(t["original_spelling"] and t["division"] for t in tenders)
              and all(v["reconciled"] for v in missing.values()),
              "district_tender_absent": absence == "confirmed-absent"}
    return {"checks": checks, "offline_pass": all(checks.values()),
            "jurisdictions": {k: v["status"] for k, v in local["jurisdictions"].items()},
            "tenders": tenders, "absence": absence,
            "rollback": {"held": held, "registry_rows": len(registry_rows), "registry_digest": digest(registry_rows)}}
