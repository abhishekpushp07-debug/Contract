"""B20 group 1 (Bihar): eProc2 per-operation probes, BSPTCL controls, 38 district boards, BSBCCL joins, PR blind spots."""
import re
from collections import Counter

from v3.b20.common import Rejected, comparison, fold

OPERATIONS = ("list", "detail", "files", "amendments", "cancellations", "archive")


def qualify_eproc2(probes, window):
    """B20.01 Qualify each eProc2 operation only from its own in-window probes, each tied to its own dated artifact."""
    ops = {op: [] for op in OPERATIONS}
    outside, used = [], {}
    for p in sorted(probes, key=lambda p: (p["op"], p["item"], p["at"])):
        if p["op"] not in ops:
            raise Rejected("unknown-operation", op=p["op"])
        day = p["at"][:10]
        if p["window"] != window["id"] or not window["start"] <= day <= window["end"]:
            outside.append(f'{p["op"]}:{p["item"]}')
            continue
        art = p.get("artifact")
        outcome = p["outcome"]
        if outcome == "ok":
            if not art or art["captured_on"] != day:
                outcome = "no-dated-artifact"
            elif art["sha256"] in used:
                outcome = "artifact-reused"
            else:
                used[art["sha256"]] = f'{p["op"]}:{p["item"]}'
        ops[p["op"]].append({"item": p["item"], "outcome": outcome,
                             "artifact": art["sha256"][:12] if outcome == "ok" else None})
    result = {}
    for op, items in ops.items():
        if not items:
            status = "unverified"
        elif all(i["outcome"] == "ok" for i in items):
            status = "verified"
        elif any(i["outcome"] == "denied" for i in items):
            status = "denied"
        else:
            status = "unverified"
        result[op] = {"status": status, "items": items}
    verified = [op for op in OPERATIONS if result[op]["status"] == "verified"]
    return {"window": window["id"], "operations": result, "verified": verified,
            "not_verified": [op for op in OPERATIONS if op not in verified],
            "qualified": len(verified) == len(OPERATIONS), "outside_window": outside}


def _nit_key(issuer, year, nit):
    return f"{issuer.upper()}|{year}|NIT|{int(nit)}"


def _gem_key(gem_id):
    return "GEM|" + comparison(gem_id).upper().replace(" ", "")


def index_bsptcl(invitations, gem_bids, events, candidates):
    """B20.02 Attach BSPTCL events by signed issuer/year/NIT or full GeM ID; listing tags never re-home an event."""
    index = {}
    for inv in invitations:
        k = _nit_key(inv["issuer"], inv["year"], inv["nit"])
        if k in index:
            raise Rejected("duplicate-invitation", key=k)
        index[k] = {"deadline": inv["deadline"], "status": "open", "events": []}
    for gem_id in gem_bids:
        index[_gem_key(gem_id)] = {"deadline": None, "status": "open", "events": []}
    mismatches = []
    for ev in sorted(events, key=lambda e: e["id"]):
        cites = ev["cites"]
        k = _gem_key(cites["gem"]) if "gem" in cites else _nit_key(ev["issuer"], cites["year"], cites["nit"])
        if k not in index:
            raise Rejected("unknown-invitation", event=ev["id"], key=k)
        tag = re.findall(r"\d+", ev["listing_tag"])
        signed = re.findall(r"\d+", cites.get("gem", cites.get("nit", "")))
        if tag and signed and int(tag[-1]) != int(signed[-1]):
            mismatches.append({"event": ev["id"], "listing": tag[-1], "signed": signed[-1]})
        entry = index[k]
        entry["events"].append(ev["id"])
        if ev["kind"] == "extension":
            entry["deadline"] = ev["new_deadline"]
        elif ev["kind"] == "cancellation":
            entry["status"] = "cancelled"
    controls = sorted(k for k, v in index.items() if v["events"])
    sample, excluded = [], []
    for c in sorted(candidates, key=lambda c: c["id"]):
        k = _gem_key(c["gem"]) if "gem" in c else _nit_key(c["issuer"], c["year"], c["nit"])
        (excluded if k in controls else sample).append(c["id"])
    return {"index": index, "controls": controls, "listing_mismatches": mismatches,
            "unseen_sample": sample, "excluded_controls": excluded}


def resolve_districts(roster, observations, window):
    """B20.03 Give every district separate current and archive outcomes; an archive serving the current page fails."""
    if len(roster) != 38 or len({d["key"] for d in roster}) != 38:
        raise Rejected("roster-not-38", count=len(roster))
    obs = {}
    for o in observations:
        slot = (o["district"], o["kind"])
        if slot in obs:
            raise Rejected("duplicate-observation", district=o["district"], kind=o["kind"])
        obs[slot] = o
    outcomes, counts = {}, {"current": Counter(), "archive": Counter()}
    for d in sorted(roster, key=lambda d: d["key"]):
        row = {}
        for kind in ("current", "archive"):
            o = obs.get((d["key"], kind))
            if o is None:
                outcome = "not-observed"
            elif not window["start"] <= o["on"] <= window["end"]:
                outcome = "outside-window"
            elif o["status"] != 200:
                outcome = "unavailable"
            elif kind == "archive" and (o["final"] == row["current"]["final"] or o["sha"] == row["current"]["sha"]):
                outcome = "returns-current"
            else:
                outcome = "board"
            row[kind] = {"outcome": outcome, "final": o and o["final"], "on": o and o["on"], "sha": o and o["sha"]}
            counts[kind][outcome] += 1
        outcomes[d["label"]] = row
    return {"districts": len(outcomes), "checks": 2 * len(outcomes), "outcomes": outcomes,
            "counts": {k: dict(sorted(v.items())) for k, v in counts.items()}}


_CITED = re.compile(r"(?:NIT|Notice)\s*No\.?\s*[:\-]?\s*([A-Z]+-\d+/\d{4}-\d{2})", re.I)


def join_orders(registers, orders):
    """B20.04 Join each order to the invitation it cites on legal buyer, year and reference across agency registers."""
    index, by_ref = {}, {}
    for agency in registers:
        for inv in agency["invitations"]:
            k = (fold(agency["buyer"]), inv["year"], comparison(inv["ref"]))
            if k in index:
                raise Rejected("duplicate-invitation-key", buyer=agency["buyer"], ref=inv["ref"])
            index[k] = {"buyer": agency["buyer"], "sector": agency["sector"], "ref": inv["ref"], "work": inv["work"]}
            by_ref.setdefault(comparison(inv["ref"]), []).append(agency["buyer"])
    links, unlinked, shared = {}, [], {}
    for o in sorted(orders, key=lambda o: o["id"]):
        found = _CITED.search(o["text"])
        if not found:
            unlinked.append({"order": o["id"], "reason": "no-cited-reference"})
            continue
        ref = comparison(found[1])
        year = re.search(r"(\d{4}-\d{2})$", ref)[1]
        hit = index.get((fold(o["issuer"]), year, ref))
        if hit is None:
            unlinked.append({"order": o["id"], "reason": "no-invitation-for-buyer", "ref": ref})
            continue
        links[o["id"]] = {"buyer": hit["buyer"], "sector": hit["sector"], "ref": hit["ref"], "work": hit["work"]}
        others = sorted(b for b in by_ref[ref] if fold(b) != fold(o["issuer"]))
        if others:
            shared[o["id"]] = others
    return {"links": links, "unlinked": unlinked, "same_reference_elsewhere": shared}


def blind_spots(adverts, gem, municipal, sealed, eproc2):
    """B20.05 Count each PR advert once across languages and anti-join the combined independent sample to eProc2."""
    groups = {}
    for ad in adverts:
        k = (comparison(ad["pr_id"]), fold(ad["issuer"]))
        g = groups.setdefault(k, {"pr_id": ad["pr_id"], "issuer": ad["issuer"], "ref": ad["ref"], "languages": []})
        if comparison(g["ref"]) != comparison(ad["ref"]):
            raise Rejected("pr-edition-conflict", pr=ad["pr_id"], refs=[g["ref"], ad["ref"]])
        if ad["lang"] in g["languages"]:
            raise Rejected("duplicate-edition", pr=ad["pr_id"], lang=ad["lang"])
        g["languages"] = sorted(g["languages"] + [ad["lang"]])
    sample = [("pr", g["issuer"], g["ref"]) for g in groups.values()]
    sample += [("gem", b["issuer"], b["id"]) for b in gem]
    sample += [("municipal", m["issuer"], m["ref"]) for m in municipal]
    sample += [("sealed", s["issuer"], s["ref"]) for s in sealed]
    on_portal = {(fold(e["issuer"]), comparison(e["ref"])) for e in eproc2}
    matched, spots = [], {"gem": [], "municipal": [], "pr": [], "sealed": []}
    for channel, issuer, ref in sorted(sample):
        if (fold(issuer), comparison(ref)) in on_portal:
            matched.append(f"{issuer}|{ref}")
        else:
            spots[channel].append(f"{issuer}|{ref}")
    return {"pr_groups": len(groups), "adverts": len(adverts), "sample": len(sample),
            "editions": {g["pr_id"]: g["languages"] for g in sorted(groups.values(), key=lambda g: g["pr_id"])},
            "matched": matched, "blind_spots": spots}


def change_coverage(qualification, bsptcl):
    """B20-1 eProc2 change coverage follows only eProc2's own amendment probes; buyer-site extensions never count."""
    buyer_site = sorted(e for v in bsptcl["index"].values() for e in v["events"])
    amend = qualification["operations"]["amendments"]["status"]
    return {"eproc2_change_coverage": "verified" if amend == "verified" else "unproven",
            "basis": "eproc2-amendment-probes", "amendment_probe_status": amend,
            "buyer_site_events": buyer_site, "buyer_site_counts_toward_eproc2": False,
            "complete_claim_allowed": amend == "verified" and qualification["qualified"]}
