"""B12 group 5 controls: blind AP holdout, cross-list confirmation, backward result tracing, restart replay, matrix."""
from copy import deepcopy
from datetime import date
from random import Random

from v3.b12.common import Rejected


def draw_holdout(registers, development, seed, general=2):
    """B12.21 Exclude development IDs, then draw a non-energy issuer, a local publication and general picks."""
    pool = sorted((r for r in registers if r["id"] not in development), key=lambda r: r["id"])
    excluded = sorted(r["id"] for r in registers if r["id"] in development)
    rng = Random(seed)
    slots, used = {}, set()
    for slot, test in (("non-energy", lambda r: r["sector"] != "energy"), ("local", lambda r: r["route"] == "local")):
        choices = [r["id"] for r in pool if test(r) and r["id"] not in used]
        slots[slot] = rng.choice(choices) if choices else None
        used.add(slots[slot])
    rest = [r["id"] for r in pool if r["id"] not in used]
    slots["general"] = sorted(rng.sample(rest, min(general, len(rest))))
    return {"seed": seed, "excluded": excluded, "slots": slots}


def accept_draw(plan, registers, development):
    """B12.21 Quarantine any reused development ID; the draw needs a non-energy issuer and a local publication."""
    by_id = {r["id"]: r for r in registers}
    picks = [plan["slots"]["non-energy"], plan["slots"]["local"]] + plan["slots"]["general"]
    quarantined = sorted(p for p in picks if p in development)
    accepted = [p for p in picks if p is not None and p not in development]
    need = {"non-energy": any(by_id[p]["sector"] != "energy" for p in accepted),
            "local": any(by_id[p]["route"] == "local" for p in accepted)}
    return {"accepted": accepted, "quarantined": quarantined, "requirements": need,
            "missing": sorted(k for k, ok in need.items() if not ok)}


def cross_list(state, project, confirmations):
    """B12.22 Deduplicate state and project-office entries only on one package code with equal or confirmed references."""
    confirmed = {(c["state"], c["project"]): c for c in confirmations}
    pairs, used = [], set()
    for s in state:
        for p in project:
            if s["division"] != p["division"]:
                continue
            if s["package"] != p["package"]:
                if (s["id"], p["id"]) in confirmed:
                    pairs.append({"state": s["id"], "project": p["id"], "decision": "kept-separate",
                                  "reason": "package-differs"})
                continue
            if s["ref"] == p["ref"]:
                decision, basis = "merged", "same-reference"
            else:
                c = confirmed.get((s["id"], p["id"]))
                ok = c is not None and c["package"] == s["package"] == p["package"]
                decision, basis = ("merged", "confirmed:" + c["doc"]) if ok else ("kept-separate", "needs-confirmation")
            pairs.append({"state": s["id"], "project": p["id"], "decision": decision,
                          ("basis" if decision == "merged" else "reason"): basis})
            if decision == "merged":
                used |= {s["id"], p["id"]}
    alone = sorted(e["id"] for e in state + project if e["id"] not in used)
    return {"pairs": pairs, "merged": sum(p["decision"] == "merged" for p in pairs), "separate": alone}


def _day(text):
    return date.fromisoformat(text)


def trace_results(results, invitations, discoveries):
    """B12.23 Trace each result to its invitation; only a discovery before close counts as timely open inventory."""
    out, absent = {}, []
    for res in results:
        inv = invitations.get(res["invitation"])
        if inv is None:
            absent.append(res["invitation"])
            inv = {"issued": res["cited_issue"], "close": res["cited_close"]}
        seen = discoveries.get(res["invitation"], {"first": res["published"], "via": "result"})
        timely = seen["via"] != "result" and _day(seen["first"]) <= _day(inv["close"])
        reasons = ([] if timely else
                   (["result-only"] if seen["via"] == "result" else []) +
                   (["after-close"] if _day(seen["first"]) > _day(inv["close"]) else []))
        out[res["invitation"]] = {"result": res["id"], "issued": inv["issued"], "close": inv["close"],
                                  "first_seen": seen["first"], "via": seen["via"],
                                  "delay_days": (_day(seen["first"]) - _day(inv["issued"])).days,
                                  "inventory": "open" if timely else "historical", "reasons": reasons}
    return {"invitations": dict(sorted(out.items())), "absent": sorted(absent),
            "timely": sorted(k for k, v in out.items() if v["inventory"] == "open")}


def replay_window(store, notices):
    """B12.24 Replay an overlapping window by tender and revision; an older revision never overwrites a newer one."""
    out = deepcopy(store)
    events, skipped = [], []
    for n in notices:
        row = out.setdefault(n["tender"], {"revision": -1, "close": None, "seen": []})
        if n["revision"] < row["revision"]:
            skipped.append({"tender": n["tender"], "revision": n["revision"], "reason": "older-than-stored"})
            continue
        if n["revision"] == row["revision"]:
            if n["close"] != row["close"]:
                raise Rejected("revision-conflict", tender=n["tender"], revision=n["revision"])
            skipped.append({"tender": n["tender"], "revision": n["revision"], "reason": "duplicate"})
            continue
        if row["close"] is not None:
            events.append({"tender": n["tender"], "revision": n["revision"], "from": row["close"], "to": n["close"]})
        row.update(revision=n["revision"], close=n["close"], seen=row["seen"] + [n["id"]])
    return {"store": out, "events": events, "skipped": skipped}


def evidence_matrix(buyers, portal, events, local, manifests):
    """B12.25 Direct credit needs a portal invitation linked to a verified event; issuer files alone qualify nothing."""
    rows = {}
    for buyer in buyers:
        invites = portal.get(buyer["id"], [])
        verified = [e for e in events if e["portal_id"] in {i["portal_id"] for i in invites} and e["verified"]]
        files = manifests.get(buyer["id"], {"files": [], "complete": False})
        credit = ("direct" if invites and verified else
                  "issuer-only" if files["files"] else "none")
        rows[buyer["id"]] = {"authority": buyer["authority"], "local_route": local.get(buyer["id"], "unchecked"),
                             "files": len(files["files"]), "files_complete": files["complete"],
                             "invitations": sorted(i["portal_id"] for i in invites),
                             "events": sorted(e["event"] for e in verified), "credit": credit}
    return {"rows": rows, "portal_qualified": any(r["credit"] == "direct" for r in rows.values()),
            "direct": sorted(k for k, r in rows.items() if r["credit"] == "direct"),
            "issuer_only": sorted(k for k, r in rows.items() if r["credit"] == "issuer-only")}


def recheck(accepted, registers, state, project, confirmations):
    """B12-5 Recheck each accepted non-energy notice through a second, independent route before it counts."""
    by_id = {r["id"]: r for r in registers}
    out = {}
    for pick in accepted:
        entry = by_id[pick]
        if entry["sector"] == "energy":
            continue
        rows = [s for s in state if s["id"] == entry["state_entry"]]
        merged = [p for p in cross_list(rows, project, confirmations)["pairs"] if p["decision"] == "merged"]
        out[pick] = {"sector": entry["sector"], "first_route": entry["route"],
                     "second_route": merged[0]["project"] if merged else None,
                     "basis": merged[0]["basis"] if merged else None,
                     "state": "confirmed-second-route" if merged else "no-second-route"}
    return {"rechecks": out, "confirmed": sorted(k for k, v in out.items() if v["state"] == "confirmed-second-route")}
