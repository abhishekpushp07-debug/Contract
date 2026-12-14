"""B06 group 5 (GeM field audit): NPL readings, local registers, consignee geography and scope gaps."""
import re

from geocoder.source import PIN  # reuse the repository's six-digit PIN rule

from v3.b06.common import Rejected, gem_kind

_ZONES = {"IST": "+05:30"}
_FORMS = [
    (re.compile(r"^(\d{2})[-/](\d{2})[-/](\d{4}) (\d{2}):(\d{2})(?::00)?$"), "24h"),
    (re.compile(r"^(\d{2})-(\d{2})-(\d{4}) (\d{2}):(\d{2}) ([AP]M)$"), "12h"),
    (re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::00)?([+-]\d{2}:\d{2})$"), "iso"),
    (re.compile(r"^(\d{2})[-/](\d{2})[-/](\d{4})$"), "day"),
]


def normalize_time(reading):
    """B06.24 Normalise date, zone and precision of one reading before any comparison."""
    raw = reading["raw"].strip()
    for rx, form in _FORMS:
        m = rx.match(raw)
        if not m:
            continue
        g = m.groups()
        if form == "iso":
            return {"value": "%s-%s-%sT%s:%s%s" % g, "precision": "minute"}
        zone = _ZONES.get(reading.get("zone"))
        if zone is None:
            raise Rejected("zone-missing", bid=reading["bid"], source=reading["source"])
        day = "%s-%s-%s" % (g[2], g[1], g[0])
        if form == "day":
            return {"value": day, "precision": "day"}
        hour = int(g[3])
        if form == "12h":
            if not 1 <= hour <= 12:
                raise Rejected("bad-12h-time", bid=reading["bid"], raw=raw)
            hour = hour % 12 + (12 if g[5] == "PM" else 0)
        return {"value": "%sT%02d:%s%s" % (day, hour, g[4], zone), "precision": "minute"}
    raise Rejected("unreadable-time", bid=reading["bid"], raw=raw)


# ---------------------------------------------------------------- B06.21 / B06.24
def compare_readings(readings):
    """B06.21/24 Keep every source's reading per bid; compare only within a bid and never by arrival order."""
    saved = {}
    for r in readings:
        gem_kind(r["bid"])
        norm = normalize_time(r)
        slot = saved.setdefault(r["bid"], {})
        if r["source"] in slot and slot[r["source"]] != norm:
            raise Rejected("same-source-conflict", bid=r["bid"], source=r["source"])
        slot[r["source"]] = norm
    out = {}
    for bid in sorted(saved):
        norms = saved[bid]
        values = sorted({n["value"] for n in norms.values()})
        precisions = {n["precision"] for n in norms.values()}
        if len(precisions) > 1:
            state = "precision-mismatch"
        else:
            state = "agree" if len(values) == 1 else "disputed"
        out[bid] = {"readings": {s: norms[s]["value"] for s in sorted(norms)}, "values": values, "state": state,
                    "resolution": "pending-primary-verification" if state == "disputed" else None}
    return out


def resolve(compared, evidence):
    """B06-5 Only a primary verification of the same bid may settle a dispute; other bids' agreement cannot."""
    out = {b: dict(v) for b, v in compared.items()}
    refused = []
    for ev in evidence:
        target = out.get(ev["bid"])
        if ev["kind"] != "primary-verification":
            refused.append({"bid": ev["bid"], "kind": ev["kind"], "reason": "not-primary-verification"})
        elif target is None or target["state"] != "disputed":
            refused.append({"bid": ev["bid"], "kind": ev["kind"], "reason": "no-open-dispute-for-bid"})
        else:
            target.update(state="resolved", resolution={"value": ev["value"], "source": ev["source"]})
    return {"bids": out, "refused": refused,
            "disputed": sorted(b for b, v in out.items() if v["state"] == "disputed")}


def control_evidence(compared, bids):
    return [{"bid": b, "kind": "matching-control", "value": compared[b]["values"][0]} for b in bids
            if compared[b]["state"] == "agree"]


# ---------------------------------------------------------------- B06.22
def _code_on(reg, on):
    return next((c["code"] for c in reg["codes"] if c["from"] <= on and (c["to"] is None or on <= c["to"])), None)


def reconcile_local(notice, registers):
    """B06.22 Reconcile a local GeM notice by bid number on the authority's own register, dated code and office."""
    gem_kind(notice["bid"])
    candidates = [r for r in registers if r["short"] == notice["short"]]
    passed, failed = [], []
    for reg in sorted(candidates, key=lambda r: r["authority"]):
        misses = []
        if notice["bid"] not in {e["bid"] for e in reg["entries"]}:
            misses.append("bid-not-on-register")
        code = _code_on(reg, notice["on"])
        if code is None:
            misses.append("code-not-valid-on-date")
        if reg["office"] != notice["office"]:
            misses.append("office-differs")
        if misses:
            failed.append({"authority": reg["authority"], "failed": misses})
        else:
            passed.append({"authority": reg["authority"], "code": code})
    if len(passed) == 1:
        return {"notice": notice["id"], "status": "reconciled", **passed[0], "rejected_candidates": failed}
    return {"notice": notice["id"], "status": "unresolved" if not passed else "ambiguous",
            "candidates": [p["authority"] for p in passed], "rejected_candidates": failed}


# ---------------------------------------------------------------- B06.23
def _district(pins, pin):
    if not PIN.fullmatch(pin):
        raise Rejected("invalid-pin", pin=pin)
    return pins["map"].get(pin)


def geography(bid, pins):
    """B06.23 Map consignee PINs to districts per item line; derive the office district on its own."""
    office = _district(pins, bid["office"]["pin"])
    lines = []
    for d in bid["deliveries"]:
        dist = _district(pins, d["pin"])
        lines.append({"line": d["line"], "clause": d["clause"], "consignee": d["dest"], "pin": d["pin"],
                      "district": dist or "unmapped", "differs_from_office": dist is not None and dist != office})
    return {"bid": bid["bid"], "edition": pins["edition"], "office_district": office or "unmapped", "lines": lines}


# ---------------------------------------------------------------- B06.25
def scope_matrix(categories, routes, checks, buyer_examples):
    """B06.25 Cross categories with routes; absent, blocked and untested cells stay gaps despite buyer examples."""
    cells = {}
    for cat in categories:
        for route in routes:
            seen = sorted((c for c in checks if c["category"] == cat and c["route"] == route), key=lambda c: c["at"])
            if not seen:
                cells[cat + "|" + route] = {"state": "untested", "last_check": None, "last_success": None,
                                            "reason": None}
                continue
            last = seen[-1]
            ok = [c["at"] for c in seen if c["result"] == "ok"]
            cells[cat + "|" + route] = {"state": "covered" if last["result"] == "ok" else last["result"],
                                        "last_check": last["at"], "last_success": ok[-1] if ok else None,
                                        "reason": last.get("reason")}
    examples = {}
    for ex in buyer_examples:
        examples.setdefault(ex["category"], []).append(ex["doc"])
    gaps = [{"cell": k, "state": v["state"], "last_check": v["last_check"],
             "buyer_examples": sorted(examples.get(k.split("|")[0], []))}
            for k, v in sorted(cells.items()) if v["state"] != "covered"]
    return {"cells": cells, "gaps": gaps}
