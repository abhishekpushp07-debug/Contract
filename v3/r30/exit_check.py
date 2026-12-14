"""R30 exit (offline): exact-reference and district controls on the archive sample, plus latency disclosure."""
from v3.r30 import acceptance as P
from v3.r30 import archive as A
from v3.r30 import district as G
from v3.r30 import fixtures as F
from v3.r30 import relevance as R
from v3.r30.core import digest

TARGET_MS = 1000


def reference_errors(docs, short, records):
    """R30 exit Every printed archive reference must return its own invitation alone at rank 1."""
    errors, checked = [], 0
    for record in records:
        checked += 1
        results = R.rank_unique(docs, record["reference"], short)["results"]
        if not results or results[0]["invitation_id"] != record["id"] or results[0]["tier"] != "exact_reference":
            errors.append({"query": record["reference"], "expected": record["id"],
                           "got": [r["invitation_id"] for r in results[:3]]})
    return checked, errors


def district_errors(records, registry):
    """R30 exit Each archive lot with a stated district is local there and nowhere else; Delhi's building never is."""
    lots = [lot for record in records for lot in F.archive_lots(record["id"])
            if lot["assignments"][0]["text"] and lot["assignments"][0]["state_id"]]
    lots.append(dict(F.delhi_house(F.archive_lots()[0]), lot_key="SYN-DELHI-HOUSE/01", invitation_id="SYN-DELHI-HOUSE"))
    errors, checked = [], 0
    for district_id in sorted({lot_district for lot in lots for lot_district in
                               [G.resolve(lot["assignments"][0]["text"], lot["assignments"][0]["state_id"],
                                          registry, F.BUILDINGS)[0]] if lot_district}):
        found = G.local_matches(lots, district_id, registry, F.BUILDINGS)
        for decision in found["decisions"]:
            checked += 1
            lot = next(x for x in lots if x["lot_key"] == decision["lot_key"])
            own, _ = G.resolve(lot["assignments"][0]["text"], lot["assignments"][0]["state_id"], registry, F.BUILDINGS)
            local = decision["decision"] == "local"
            if local != (own == district_id):
                errors.append({"district": district_id, "lot": decision["lot_key"], "decision": decision["decision"]})
    return checked, errors, len(lots)


def exit_run(trials):
    """R30 exit Zero critical errors on both controls; latency distribution with every missed target disclosed."""
    records, edition = A.sample()
    docs, short = A.documents(records), A.short_names(records)
    ref_checked, ref_errors = reference_errors(docs, short, records)
    dist_checked, dist_errors, lot_count = district_errors(records, F.registry())
    timing = P.latency(trials)
    misses = [t["trial"] for t in trials if t["usable_ms"] - t["submit_ms"] > TARGET_MS]
    return {"edition": edition, "basis": A.BASIS,
            "exact_reference": {"checked": ref_checked, "critical_errors": ref_errors},
            "district": {"lots": lot_count, "decisions": dist_checked, "critical_errors": dist_errors},
            "latency": {k: timing[k] for k in ("n", "median", "p95", "max")}, "target_ms": TARGET_MS,
            "missed_targets": misses, "preview": "limited",
            "preview_reasons": ["field_sample_pending"] + (["latency_target_missed"] if misses else [])
            + (["critical_errors"] if ref_errors or dist_errors else []),
            "digest": digest([ref_errors, dist_errors, timing, misses])}
