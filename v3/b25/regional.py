"""B25 group 5 (regional): Kannada/Telugu aliases, per-platform reuse, compound lot keys, services, completeness."""
from decimal import Decimal

from rights import evaluate  # reuse the dated, per-host and per-action permission engine

from v3.b25.common import Rejected, ref_key

LOT_KEY = ("state", "buyer", "project", "lot")
SERVICE_WORDS = ("cleaning", "housekeeping", "security", "catering", "laundry", "manpower")
WORKS_WORDS = ("repair", "construction", "civil", "renovation", "resurfacing")
PLACES = Decimal("0.0001")


def _translit(text):
    return " ".join(text.casefold().replace("-", " ").split())


def alias_index(aliases):
    """B25.21 Aliases combine only under a verified office code; transliteration look-alikes wait for review."""
    offices, unverified, by_translit = {}, [], {}
    for alias in aliases:
        code = alias.get("office_code") if alias.get("verified") is True else None
        if code:
            offices.setdefault(code, set()).add(alias["spelling"])
        else:
            unverified.append(alias["spelling"])
        by_translit.setdefault(_translit(alias["translit"]), set()).add(code or "unverified:" + alias["spelling"])
    pending = [{"translit": t, "candidates": sorted(c)} for t, c in sorted(by_translit.items()) if len(c) > 1]
    return {"offices": {c: sorted(s) for c, s in sorted(offices.items())}, "office_count": len(offices),
            "pending_review": pending, "unverified": sorted(unverified)}


def parse_feed(payload):
    """B25.22 Parse the shared pipe-separated listing format; any malformed line rejects the whole feed."""
    rows = []
    for line in payload.strip().splitlines():
        parts = line.split("|")
        if len(parts) != 3 or not all(p.strip() for p in parts):
            raise Rejected("malformed-feed-line", line=line[:40])
        rows.append({"tender_id": parts[0].strip(), "buyer": parts[1].strip(), "closes": parts[2].strip()})
    return rows


def permitted_streams(inputs, terms, when):
    """B25.22 Decide reuse per input host and action before parsing; a shared format never shares a grant."""
    resources = [{"id": i["id"], "url": i["url"], "owner": i["owner"], "class": "listing"} for i in inputs]
    asks = [{"id": i["id"], "resource": i["id"], "action": "metadata", "at": when} for i in inputs]
    decisions = {d["id"]: d for d in evaluate(dict(terms, resources=resources, requests=asks))["decisions"]}
    out = {}
    for item in inputs:
        d = decisions[item["id"]]
        row = {"platform": item["platform"], "format": item["format"], "status": d["status"], "reason": d["reason"]}
        row["rows"] = parse_feed(item["payload"]) if d["status"] == "allow" else None
        out[item["id"]] = row
    return {"inputs": out, "available": sorted(k for k, v in out.items() if v["status"] == "allow"),
            "withheld": {k: v["reason"] for k, v in sorted(out.items()) if v["status"] != "allow"}}


def lot_schedules(observations):
    """B25.23 Lots key on state, buyer, project and lot; schedule changes compare only within that key."""
    lots = {}
    for obs in sorted(observations, key=lambda o: (o["seen"], o["id"])):
        missing = [f for f in LOT_KEY if not obs.get(f)]
        if missing:
            raise Rejected("incomplete-lot-key", observation=obs["id"], missing=missing)
        key = "|".join((obs["state"], obs["buyer"], ref_key(obs["project"]), ref_key(obs["lot"])))
        slot = lots.setdefault(key, {"state": obs["state"], "buyer": obs["buyer"], "project": obs["project"],
                                     "lot": obs["lot"], "closes": None, "changes": [], "observations": []})
        if slot["closes"] is not None and slot["closes"] != obs["closes"]:
            slot["changes"].append({"from": slot["closes"], "to": obs["closes"], "seen": obs["seen"]})
        slot["closes"] = obs["closes"]
        slot["observations"].append(obs["id"])
    return {"lots": dict(sorted(lots.items())), "count": len(lots)}


def _kind(scope):
    text = scope.casefold()
    service, works = any(w in text for w in SERVICE_WORDS), any(w in text for w in WORKS_WORDS)
    return "service" if service and not works else ("works" if works and not service else None)


def service_sample(invitations):
    """B25.24 Service invitations qualify by their own scope; works at the same facility neither absorb nor block them."""
    services, works, held = [], [], []
    for inv in invitations:
        kind = _kind(inv["scope"])
        if kind is None:
            held.append({"ref": inv["ref"], "reason": "unclassified-scope"})
        else:
            (services if kind == "service" else works).append(inv)
    works_refs = {(w["facility"], ref_key(w["ref"])) for w in works}
    qualified = []
    for s in services:
        if (s["facility"], ref_key(s["ref"])) in works_refs:
            held.append({"ref": s["ref"], "reason": "shares-works-reference"})
        else:
            qualified.append(s)
    facilities = {}
    for inv in qualified + works:
        slot = facilities.setdefault(inv["facility"], {"services": [], "works": []})
        slot["services" if inv in qualified else "works"].append(inv["ref"])
    return {"qualified": sorted(s["ref"] for s in qualified), "works": sorted(w["ref"] for w in works),
            "held": held, "facilities": {f: {k: sorted(v) for k, v in s.items()} for f, s in sorted(facilities.items())}}


def state_completeness(frames, results):
    """B25.25 Weighted completeness per state over frozen buyer weights; missing buyers keep their weight."""
    out, known = {}, set()
    for state, frame in sorted(frames.items()):
        if not frame.get("frozen_at"):
            raise Rejected("weights-not-frozen", state=state)
        weights = {b: Decimal(w) for b, w in frame["weights"].items()}
        if sum(weights.values()) != Decimal(1):
            raise Rejected("weights-do-not-sum-to-one", state=state)
        found = {r["buyer"]: r for r in results if r["state"] == state}
        known.update((state, b) for b in weights)
        rows, total, covered, missing = [], Decimal(0), Decimal(0), []
        for buyer in sorted(weights):
            res = found.get(buyer)
            if res is None:
                missing.append(buyer)
                rows.append({"buyer": buyer, "weight": str(weights[buyer]), "ratio": None, "contribution": None})
                continue
            ratio = Decimal(res["found"]) / Decimal(res["sampled"])
            part = weights[buyer] * ratio
            total += part
            covered += weights[buyer]
            rows.append({"buyer": buyer, "weight": str(weights[buyer]), "ratio": str(ratio.quantize(PLACES)),
                         "contribution": str(part.quantize(PLACES))})
        missing_weight = sum((weights[b] for b in missing), Decimal(0))
        out[state] = {"rows": rows, "weighted_total": str(total.quantize(PLACES)),
                      "covered_weight": str(covered.quantize(PLACES)), "missing": missing,
                      "missing_weight": str(missing_weight.quantize(PLACES)),
                      "reconciles": covered + missing_weight == Decimal(1)
                      and total == sum((weights[r["buyer"]] * Decimal(found[r["buyer"]]["found"])
                                        / Decimal(found[r["buyer"]]["sampled"]) for r in rows
                                        if r["ratio"] is not None), Decimal(0))}
    unmatched = sorted("%s:%s" % (r["state"], r["buyer"]) for r in results if (r["state"], r["buyer"]) not in known)
    return {"states": out, "unmatched_results": unmatched}
