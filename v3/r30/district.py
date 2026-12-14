"""R30 group 2: district controls on verified worksite IDs, per-lot evidence and pending field examples."""
import re

from v3.r30.core import Rejected, words

ROLES = ("worksite", "issuer", "delivery")


def _phrase(text):
    return " ".join(words(text))


def resolve(text, state_id, registry, buildings):
    """R30.06 A registered building wins; otherwise one whole district name within the stated state."""
    if not text or not text.strip():
        return None, "blank"
    folded = f" {_phrase(text)} "
    for building in buildings:
        if f" {_phrase(building['name'])} " in folded:
            return building["district_id"], "building"
    parts = {_phrase(part) for part in re.split(r"[,;]", text)}
    found = {row["district_id"] for row in registry.values() if row["active"] and row["state_id"] == state_id
             for name in row["names"] if _phrase(name) in parts}
    if len(found) == 1:
        return found.pop(), "district_name"
    return None, "ambiguous" if found else "unresolved"


def place(lot, registry, buildings):
    """R30.06/R30.09 Resolve each assignment in its own evidence role; nothing crosses between roles."""
    placed = []
    for item in lot["assignments"]:
        if item["role"] not in ROLES:
            raise Rejected("unknown_role", role=item["role"])
        district_id, how = resolve(item.get("text"), item.get("state_id"), registry, buildings)
        placed.append(dict(item, district_id=district_id, resolved_by=how))
    return placed


def judge(lot, district_id, registry, buildings):
    """R30.06-R30.09 Decide one lot for one district: local, uncertain or excluded with a reason."""
    placed = place(lot, registry, buildings)
    sites = [a for a in placed if a["role"] == "worksite" and (a.get("text") or "").strip()]
    if not sites:
        office = any(a["role"] == "issuer" and a["district_id"] == district_id for a in placed)
        return {"lot_key": lot["lot_key"], "decision": "uncertain" if office else "excluded",
                "reason": "issuer_only_worksite_unresolved" if office else "no_worksite", "evidence": []}
    for site in sites:
        clause = site.get("clause") or {}
        if site["district_id"] == district_id and registry.get(district_id, {}).get("active"):
            if not clause.get("locator"):
                return {"lot_key": lot["lot_key"], "decision": "uncertain", "reason": "site_clause_missing",
                        "evidence": []}
            return {"lot_key": lot["lot_key"], "decision": "local", "reason": "verified_worksite",
                    "evidence": [clause["locator"]]}
    first = sites[0]
    reason = "outside_district" if first["district_id"] else "worksite_" + first["resolved_by"]
    return {"lot_key": lot["lot_key"], "decision": "excluded", "reason": reason, "evidence": [],
            "resolved": first["district_id"]}


def local_matches(lots, district_id, registry, buildings):
    """R30.06/R30.08 Lots whose own verified worksite is the district; each keeps only its own evidence."""
    decisions = [judge(lot, district_id, registry, buildings) for lot in lots]
    return {"district_id": district_id,
            "local": [d["lot_key"] for d in decisions if d["decision"] == "local"],
            "uncertain": [d["lot_key"] for d in decisions if d["decision"] == "uncertain"],
            "decisions": decisions}


def airport_site(lot, document, registry, buildings):
    """R30.07 A national airport lot is local only when a permitted document's site clause matches its index."""
    if document["access"] != "permitted":
        return {"lot_key": lot["lot_key"], "confirmed": False, "reason": "document_not_permitted"}
    clause = document["clauses"].get("work_location")
    if not clause or not clause.get("text"):
        return {"lot_key": lot["lot_key"], "confirmed": False, "reason": "site_clause_missing"}
    district_id, how = resolve(clause["text"], clause["state_id"], registry, buildings)
    if district_id != lot["indexed_district_id"]:
        return {"lot_key": lot["lot_key"], "confirmed": False, "reason": "site_mismatch", "resolved": district_id}
    return {"lot_key": lot["lot_key"], "confirmed": True, "reason": "site_clause_" + how,
            "district_id": district_id, "evidence": [clause["locator"]]}


def airport_local(lots, documents, district_id, registry, buildings):
    """R30.07 Local airport lots for a district: indexed site AND confirmed clause, never the authority name."""
    rows = [airport_site(lot, documents[lot["document_id"]], registry, buildings) for lot in lots]
    local = [r["lot_key"] for r in rows if r["confirmed"] and r["district_id"] == district_id]
    return {"local": local, "rows": rows}


def field_tally(rows):
    """R30.10 Passed, failed and pending field examples; a row without an evidence locator stays pending."""
    out = {"passed": [], "failed": [], "pending": []}
    for row in rows:
        if not row.get("evidence_locator"):
            out["pending"].append({"example_id": row["example_id"], "missing": "evidence_locator"})
        elif row["observed"] == row["expected"]:
            out["passed"].append(row["example_id"])
        else:
            out["failed"].append(row["example_id"])
    out["counts"] = {k: len(out[k]) for k in ("passed", "failed", "pending")}
    out["checked"] = out["counts"]["passed"] + out["counts"]["failed"]
    return out
