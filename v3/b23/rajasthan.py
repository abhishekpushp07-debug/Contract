"""B23 group 1 (Rajasthan): SPPP versus eProcurement, district schedules, agency buyers, city boards, extensions."""
from datetime import datetime

from v3.b23 import parties
from v3.b23.common import Rejected, ref_key

REGISTERS = ("SPPP", "eProc")


def _at(stamp):
    value = datetime.fromisoformat(stamp)
    if value.tzinfo is None:
        raise Rejected("naive-timestamp", stamp=stamp)
    return value


def sppp_coverage(sppp_rows, eproc_rows, details):
    """B23.01 Keep every dated SPPP row, attach its eProc twin if any; confirm online bidding only with evidence."""
    index = {}
    for row in eproc_rows:
        index.setdefault((row["issuer"], ref_key(row["bid"])), []).append(row["eproc_id"])
    out = []
    for row in sppp_rows:
        if not row.get("published_on"):
            raise Rejected("undated-sppp-row", row=row["row"])
        hits = index.get((row["issuer"], ref_key(row["bid"])), [])
        if len(hits) > 1:
            raise Rejected("ambiguous-eproc-match", row=row["row"], eproc=sorted(hits))
        match = hits[0] if hits else None
        detail = details.get(match) if match else None
        confirmed = bool(detail and detail.get("online_submission") is True and detail.get("evidence"))
        reason = None if confirmed else ("no-eproc-match" if match is None else "no-detail-evidence")
        out.append({"row": "%s@%s" % (row["row"], row["published_on"]), "issuer": row["issuer"], "bid": row["bid"],
                    "visible": True, "eproc": match, "online_submission": "confirmed" if confirmed else "unconfirmed",
                    "evidence": detail["evidence"] if confirmed else None, "reason": reason})
    missing = [r["row"] for r in out if r["eproc"] is None]
    return {"rows": out, "coverage": {"sppp": len(out), "matched": len(out) - len(missing), "missing": missing}}


def district_table(invitation, schedule, districts):
    """B23.02 Table rows keyed by invitation, line and district code; no schedule name is dropped."""
    table, seen = [], set()
    for line in schedule:
        for name in line["districts"]:
            did = districts.get(name)
            if did is None:
                raise Rejected("unknown-district", invitation=invitation["id"], line=line["line"], name=name)
            if (line["line"], did) in seen:
                continue
            seen.add((line["line"], did))
            table.append({"invitation": invitation["id"], "line": line["line"], "district": did, "text": name})
    by_line = {}
    for row in table:
        by_line.setdefault(str(row["line"]), []).append(row["district"])
    return {"invitations": sorted({r["invitation"] for r in table}), "table": table,
            "by_line": {k: sorted(v) for k, v in by_line.items()},
            "districts": sorted({r["district"] for r in table})}


HOUSING_WORDS = ("housing", "quarters", "residential", "flats")
STAFF_WORDS = ("staff", "quarters", "employee")


def agency_buyer(tender, registry):
    """B23.03 Buyer from the contracting-party clause; staff housing is a scope class, never a buyer."""
    found = parties.resolve(tender, registry, "contracting_party")
    scope = tender.get("scope", "").casefold()
    if any(w in scope for w in STAFF_WORDS):
        subject = "staff-housing"
    else:
        subject = "housing" if any(w in scope for w in HOUSING_WORDS) else "other"
    return {"tender": tender["id"], "buyer": found["buyer"], "buyer_kind": found["buyer_kind"], "subject": subject,
            "title_mentions": found["mentions"].get("title", [])}


def city_comparison(sample, district_index):
    """B23.04 Left join a sample frozen before the index query; a city row absent from the district shows up."""
    if not sample.get("frozen_at") or _at(sample["frozen_at"]) >= _at(district_index["queried_at"]):
        raise Rejected("sample-not-frozen-first", sample=sample["sample_id"])
    present = {(r["issuer"], ref_key(r["ref"])) for r in district_index["rows"]}
    rows = [{"ref": r["ref"], "status": "in-district" if (sample["board"], ref_key(r["ref"])) in present
             else "missing-from-district"} for r in sample["rows"]]
    return {"sample": sample["sample_id"], "board": sample["board"], "district": district_index["district"],
            "rows": rows, "matched": [r["ref"] for r in rows if r["status"] == "in-district"],
            "missing_from_district": [r["ref"] for r in rows if r["status"] != "in-district"]}


def extension_history(base, revisions, observations):
    """B23.05 Append prior/new cutoffs and record each register's first sighting of every revision."""
    current, history = base["cutoff"], []
    for rev in revisions:
        if rev["prior"] != current:
            raise Rejected("prior-cutoff-mismatch", bid=base["bid"], rev=rev["rev"], expected=current)
        history.append({"rev": rev["rev"], "prior": rev["prior"], "new": rev["new"], "published": rev["published"]})
        current = rev["new"]
    known = {h["rev"] for h in history}
    first = {}
    for obs in observations:
        if obs["register"] not in REGISTERS:
            raise Rejected("unknown-register", register=obs["register"])
        if obs["rev"] not in known:
            raise Rejected("unknown-revision", rev=obs["rev"])
        slot = first.setdefault(obs["rev"], {})
        if obs["register"] not in slot or _at(obs["seen_at"]) < _at(slot[obs["register"]]):
            slot[obs["register"]] = obs["seen_at"]
    lag = {}
    for rev, seen in first.items():
        if len(seen) == len(REGISTERS):
            lag[rev] = int((_at(seen["eProc"]) - _at(seen["SPPP"])).total_seconds() // 3600)
    return {"bid": base["bid"], "original_cutoff": base["cutoff"], "current_cutoff": current, "history": history,
            "first_seen": first, "lag_hours_eproc_after_sppp": lag}
