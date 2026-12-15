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


DELHI_KEY = "SYN-DELHI-HOUSE/01"
DARBHANGA = "IN-BR-DARBHANGA"


def expected_district(label, state_id, registry):
    """R30 exit Oracle: the one registry row whose printed label matches in that state (no aliases, no buildings)."""
    found = [key for key, row in registry.items()
             if row["state_id"] == state_id and row["label"].casefold() == (label or "").casefold()]
    return found[0] if len(found) == 1 else None


def district_errors(records, registry):
    """R30 exit Each lot is local only in the district its printed archive label names; Delhi's building never in Bihar."""
    lots, expected = [], {}
    for record in records:
        printed = {lot["id"]: (lot.get("district"), F.STATE_IDS.get(lot.get("state"))) for lot in record["lots"]}
        for lot in F.archive_lots(record["id"]):
            label, state_id = printed[lot["lot"]]
            if label and state_id:
                lots.append(lot)
                expected[lot["lot_key"]] = expected_district(label, state_id, registry)
    lots.append(dict(F.delhi_house(F.archive_lots()[0]), lot_key=DELHI_KEY, invitation_id="SYN-DELHI-HOUSE"))
    expected[DELHI_KEY] = expected_district("New Delhi", "IN-DL", registry)  # printed place, outside Bihar
    errors = [{"lot": key, "oracle": "label_not_in_registry"} for key, value in expected.items() if value is None]
    if (expected[DELHI_KEY] or "").startswith("IN-BR"):
        errors.append({"lot": DELHI_KEY, "oracle": "expected_outside_bihar"})
    checked, delhi_in_darbhanga = 0, None
    for district_id in sorted({d for d in expected.values() if d} | {DARBHANGA}):
        found = G.local_matches(lots, district_id, registry, F.BUILDINGS)
        for decision in found["decisions"]:
            checked += 1
            local = decision["decision"] == "local"
            if local != (expected[decision["lot_key"]] == district_id):
                errors.append({"district": district_id, "lot": decision["lot_key"], "decision": decision["decision"]})
            if decision["lot_key"] == DELHI_KEY and district_id == DARBHANGA:
                delhi_in_darbhanga = decision["decision"]
    delhi = {"expected": expected[DELHI_KEY], "in_darbhanga": delhi_in_darbhanga}
    return checked, errors, len(lots), delhi


def exit_run(trials):
    """R30 exit Zero critical errors on both controls; latency distribution with every missed target disclosed."""
    records, edition = A.sample()
    docs, short = A.documents(records), A.short_names(records)
    ref_checked, ref_errors = reference_errors(docs, short, records)
    dist_checked, dist_errors, lot_count, delhi = district_errors(records, F.registry())
    timing = P.latency(trials)
    misses = [t["trial"] for t in trials if t["usable_ms"] - t["submit_ms"] > TARGET_MS]
    return {"edition": edition, "basis": A.BASIS,
            "exact_reference": {"checked": ref_checked, "critical_errors": ref_errors},
            "district": {"lots": lot_count, "decisions": dist_checked, "critical_errors": dist_errors,
                         "delhi_house": delhi},
            "latency": {k: timing[k] for k in ("n", "median", "p95", "max")}, "target_ms": TARGET_MS,
            "missed_targets": misses, "preview": "limited",
            "preview_reasons": ["field_sample_pending"] + (["latency_target_missed"] if misses else [])
            + (["critical_errors"] if ref_errors or dist_errors else []),
            "digest": digest([ref_errors, dist_errors, timing, misses])}
