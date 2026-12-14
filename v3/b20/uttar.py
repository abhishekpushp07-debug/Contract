"""B20 group 2 (Uttar Pradesh): e-tender route, PWD capture, Jal Nigam buyer, authority registers, corrigendum scope."""
import re

from values.fields import normalize
from v3.b20.common import Rejected, comparison, fold

_OFFICE_WORDS = {"executive", "engineer", "pwd", "public", "works", "department", "office", "of", "the", "u", "p",
                 "up", "uttar", "pradesh"}


def _division_tokens(text):
    return frozenset(w for w in fold(text.replace(".", "")).split() if w not in _OFFICE_WORDS)


def _resolve(text, register):
    hits = [r["division_id"] for r in register if _division_tokens(r["name"]) == _division_tokens(text)]
    return hits[0] if len(hits) == 1 else None


def trace_routes(tenders, notices, register):
    """B20.06 A dated UP tender resolves through its organisation chain to the division that signed its notice."""
    signed = {n["tender_id"]: n for n in notices}
    routes = {}
    for t in sorted(tenders, key=lambda t: t["id"]):
        n = signed.get(t["id"])
        chain = [part.strip() for part in t["org_chain"].split("||")]
        detail_div = _resolve(chain[-1], register)
        notice_div = _resolve(n["signature"], register) if n else None
        if n is None:
            status = "no-signed-notice"
        elif t["id"][:4] != n["date"][:4]:
            status = "year-mismatch"
        elif detail_div is None or notice_div is None:
            status = "unresolved-division"
        elif detail_div != notice_div:
            status = "division-mismatch"
        else:
            status = "verified"
        routes[t["id"]] = {"status": status, "detail_division": detail_div, "notice_division": notice_div,
                           "notice_date": n and n["date"], "chain_depth": len(chain)}
    return {"routes": routes, "verified": sorted(k for k, v in routes.items() if v["status"] == "verified")}


def _rupees(raw, role):
    read = normalize(raw, role, "en-IN")
    if read["state"] != "number":
        raise Rejected("unreadable-amount", role=role, raw=raw)
    return {"raw": raw, "unit": read["unit"], "rupees": read["amount"]}


def capture_pwd(pages, portal):
    """B20.07 Keep division, road limits and estimate from the signed notice with page cites; portal values only compare."""
    found = {}
    for page in pages:
        lines = page["lines"]
        for i, line in enumerate(lines):
            if m := re.match(r"Estimated cost:\s*(.+)$", line):
                found["estimate"] = dict(_rupees(m[1], "estimate"), page=page["page"])
            elif m := re.match(r"Earnest money:\s*(.+)$", line):
                found["emd"] = dict(_rupees(m[1], "emd"), page=page["page"])
            if m := re.search(r"from km\s*(\d+\.\d{3})\s*to km\s*(\d+\.\d{3})", line):
                found["road_section"] = {"raw": m[0], "from_km": m[1], "to_km": m[2], "unit": "km",
                                         "road": line.split(" from km")[0].split(": ", 1)[-1], "page": page["page"]}
            if line == "(Signed)" and i + 2 < len(lines) and lines[i + 1] == "Executive Engineer":
                found["division"] = {"raw": lines[i + 2], "page": page["page"]}
    missing = [f for f in ("division", "road_section", "estimate", "emd") if f not in found]
    if missing:
        raise Rejected("missing-signed-field", fields=missing)
    checks = {"division": fold(portal["division"]) == fold(found["division"]["raw"]),
              "road_section": (portal["from_km"], portal["to_km"]) == (found["road_section"]["from_km"],
                                                                      found["road_section"]["to_km"]),
              "estimate": portal["estimate_rupees"] == found["estimate"]["rupees"]}
    discrepancies = []
    for field, ok in checks.items():
        if not ok:
            item = {"field": field}
            if field == "estimate":
                item.update(portal=portal["estimate_rupees"], signed=found["estimate"]["rupees"],
                            note="equals-emd" if portal["estimate_rupees"] == found["emd"]["rupees"] else "differs")
            discrepancies.append(item)
    return {"contract": found, "source": "signed-notice", "portal_confirms": checks, "discrepancies": discrepancies}


def water_buyer(notices, bodies):
    """B20.08 The buyer is the body named in both the signature and bid-recipient clauses; scheme mentions are context."""
    def named(text):
        f = " " + fold(text) + " "
        return sorted(b for b, patterns in bodies.items() if any(f" {p} " in f for p in patterns))

    out = {}
    for n in sorted(notices, key=lambda n: n["id"]):
        sig, rec, scheme = named(n["signature"]), named(n["bid_recipient"]), named(n["scheme"])
        both = sorted(set(sig) & set(rec))
        buyer = both[0] if len(both) == 1 else None
        served = re.split(r" (?:under|designed by) ", fold(n["scheme"]).partition(" for ")[2])[0]
        out[n["id"]] = {"buyer": buyer, "status": "confirmed" if buyer else "unconfirmed",
                        "beneficiaries": [b for b in named(served) if b != buyer],
                        "mentioned_only": [b for b in scheme if b != buyer and b not in named(served)]}
    return out


def compare_registers(registers, focus="authority"):
    """B20.09 Union dated UP registers with origin flags; rows only in the focus register stay in the comparison."""
    union = {}
    for origin in sorted(registers):
        reg = registers[origin]
        if not reg.get("dated"):
            raise Rejected("undated-register", origin=origin)
        for row in reg["rows"]:
            k = (comparison(row["ref"]), fold(row["office"]))
            entry = union.setdefault(k, {"ref": row["ref"], "office": row["office"], "origins": []})
            if origin not in entry["origins"]:
                entry["origins"].append(origin)
    rows = sorted(union.values(), key=lambda r: (r["ref"], r["office"]))
    only = [r["ref"] for r in rows if r["origins"] == [focus]]
    return {"dated": {o: registers[o]["dated"] for o in sorted(registers)}, "union": len(rows), "rows": rows,
            f"{focus}_only": only, "outside": {o: [r["ref"] for r in rows if o not in r["origins"]]
                                               for o in sorted(registers)}}


def apply_correction(tenders, correction):
    """B20.10 Patch only the cited date of the tender matching division, year and original reference."""
    key = (correction["division"], correction["year"], comparison(correction["original_ref"]))
    hits = [t for t in tenders if (t["division"], t["year"], comparison(t["ref"])) == key]
    if len(hits) != 1:
        raise Rejected("unresolved-correction" if not hits else "ambiguous-correction", key=list(key))
    target = hits[0]
    if correction["field"] not in target["dates"]:
        raise Rejected("unknown-date-field", field=correction["field"])
    out = {}
    for t in sorted(tenders, key=lambda t: t["id"]):
        dates = dict(t["dates"])
        history = []
        if t is target:
            history.append({"correction": correction["id"], "field": correction["field"],
                            "old": dates[correction["field"]], "new": correction["new"]})
            dates[correction["field"]] = correction["new"]
        out[t["id"]] = {"division": t["division"], "ref": t["ref"], "dates": dates, "history": history}
    return {"patched": target["id"], "tenders": out}
