"""B29 group 2 controls: LGD successions, procurement owner vs host, PMGSY packages, jurisdiction matrix, statuses."""
from datetime import date, timedelta

from v3.b29.common import Rejected, norm, ref_key, within

STATUSES = ("active", "delegated", "dormant", "non-procuring", "unknown")
RECENT_DAYS = 365
MAX_AGE_DAYS = 7
MATRIX_AS_OF_DEFAULT = "2026-11-30"
STATUS_AS_OF_DEFAULT = "2026-12-01"
GROUP_AUTHORITIES = ("A1", "A2", "A3", "A4")


# B29.06 -----------------------------------------------------------------------------------------------
def lgd_history(units, changes, publications):
    """B29.06 Retire and create units only on dated successor decisions; resolve each publication on its date."""
    history = {}
    for unit in units:
        if unit["code"] in history:
            raise Rejected("duplicate-code", code=unit["code"])
        history[unit["code"]] = dict(unit, predecessors=[], successors=[], decisions=[])
    pending = []
    for change in sorted(changes, key=lambda c: (c["effective"] or "", c["change"])):
        for code in change["predecessors"] + change["successors"]:
            if code not in history:
                raise Rejected("unknown-code", code=code, change=change["change"])
        if not change.get("effective") or not change.get("notice"):
            reason = "successor-undated" if not change.get("effective") else "notice-missing"
            pending += [{"code": c, "change": change["change"], "reason": reason} for c in change["successors"]]
            continue
        day, ref = change["effective"], {"change": change["change"], "notice": change["notice"], "effective": change["effective"]}
        for old in change["predecessors"]:
            if old not in change["successors"]:
                history[old]["to"] = day
            history[old]["successors"] = sorted(set(history[old]["successors"]) | set(change["successors"]) - {old})
            history[old]["decisions"].append(ref)
        for new in change["successors"]:
            if history[new]["from"] is None:
                history[new]["from"] = day
            history[new]["predecessors"] = sorted(set(history[new]["predecessors"]) | set(change["predecessors"]) - {new})
            history[new]["decisions"].append(ref)
    waiting = {p["code"] for p in pending}
    undecided = sorted(c for c, u in history.items() if u["from"] is None and c not in waiting)
    pending += [{"code": c, "change": None, "reason": "new-code-without-decision"} for c in undecided]
    resolved = {}
    for pub in publications:
        unit = history.get(pub["code"])
        if unit is None:
            resolved[pub["id"]] = {"code": pub["code"], "status": "unknown-code"}
        elif unit["from"] is None:
            resolved[pub["id"]] = {"code": pub["code"], "status": "pending-decision"}
        elif within(pub["date"], unit["from"], unit["to"]):
            resolved[pub["id"]] = {"code": pub["code"], "status": "active"}
        elif pub["date"] < unit["from"]:
            resolved[pub["id"]] = {"code": pub["code"], "status": "not-yet-created"}
        else:
            resolved[pub["id"]] = {"code": pub["code"], "status": "retired-at-publication",
                                   "successors": unit["successors"]}
    return {"units": {c: history[c] for c in sorted(history)}, "pending": sorted(pending, key=lambda p: p["code"]),
            "publications": dict(sorted(resolved.items())), "retired": sorted(c for c, u in history.items() if u["to"])}


# B29.07 -----------------------------------------------------------------------------------------------
def procurement_owner(notices, offices, hosts, delegations):
    """B29.07 The signing office with delegated power owns a notice; the district board is only its host."""
    by_name = {norm(o["name"]): oid for oid, o in offices.items()}
    out = {}
    for notice in notices:
        host = hosts[notice["host"]]
        signer = by_name.get(norm(notice.get("signed_by") or ""))
        powers = [d for d in delegations if d["office"] == signer and d["power"] == "procurement"
                  and within(notice["date"], d["from"], d["to"])]
        row = {"host": notice["host"], "host_district": host["district"], "host_operator": host["operator"],
               "signatory": signer}
        if signer is None:
            row.update(owner=None, status="review", reason="unsigned-or-unknown-signatory")
        elif not powers:
            row.update(owner=None, status="review", reason="signatory-without-delegation")
        else:
            row.update(owner=signer, owner_dept=offices[signer]["dept"], basis=powers[0]["order"], status="owned")
        row["host_owns"] = row["owner"] is not None and row["owner"] == host["operator"]
        out[notice["id"]] = row
    return dict(sorted(out.items()))


# B29.08 -----------------------------------------------------------------------------------------------
def pmgsy_opportunities(rows):
    """B29.08 One package per (verified code, agency, sanction year); every index copy is attached as a source."""
    groups, unverified = {}, []
    for row in rows:
        if not row["code_verified"]:
            unverified.append({"package": row["package"], "index": row["index"], "url": row["url"]})
            continue
        key = (ref_key(row["package"]), row["agency"], row["sanction_year"])
        groups.setdefault(key, []).append({"index": row["index"], "url": row["url"], "printed": row["package"]})
    opportunities = [{"package": k[0], "agency": k[1], "sanction_year": k[2], "status": "confirmed",
                      "sources": sorted(v, key=lambda s: (s["index"], s["url"]))} for k, v in sorted(groups.items())]
    return {"confirmed": len(opportunities), "opportunities": opportunities, "unverified": unverified}


# B29.09 -----------------------------------------------------------------------------------------------
def jurisdiction_matrix(requirements, observations, as_of, max_age=MAX_AGE_DAYS):
    """B29.09 Each required language-class-filing cell needs its own fresh observation; English health is not enough."""
    floor = (date.fromisoformat(as_of) - timedelta(days=max_age)).isoformat()
    fresh = {o["channel"] for o in observations if o["status"] == "healthy" and floor <= o["observed_on"] <= as_of}
    out = {}
    for req in requirements:
        row = out.setdefault(req["jurisdiction"], {"required": 0, "satisfied": [], "exposed": []})
        row["required"] += 1
        cell = "%s/%s/%s" % (req["language"], req["class"], req["filing"])
        if req["channel"] in fresh:
            row["satisfied"].append(cell)
        else:
            row["exposed"].append({"cell": cell, "channel": req["channel"], "reason": "no-fresh-observation"})
    for jur, row in out.items():
        english = [r["channel"] for r in requirements if r["jurisdiction"] == jur and r["language"] == "en"]
        row["english_healthy"] = all(ch in fresh for ch in english)
        row["status"] = "complete" if not row["exposed"] else "gap"
    return dict(sorted(out.items()))


# B29.10 -----------------------------------------------------------------------------------------------
def authority_status(prior, notices, evidence, as_of, authorities):
    """B29.10 Dated status per authority; only mandate evidence makes an authority non-procuring."""
    floor = (date.fromisoformat(as_of) - timedelta(days=RECENT_DAYS)).isoformat()
    current, transitions = {}, []
    for a in authorities:
        ev = evidence.get(a)
        recent = sorted(n["id"] for n in notices if n["authority"] == a and floor <= n["date"] <= as_of)
        before = (prior.get(a) or {}).get("status")
        if ev and ev["kind"] == "non-procuring-mandate" and ev.get("document"):
            status, reason, source = "non-procuring", "mandate-evidence", ev["document"]
        elif ev and ev["kind"] == "delegation" and ev.get("document"):
            status, reason, source = "delegated", "delegated-to-" + ev["delegate"], ev["document"]
        elif recent:
            status, reason, source = "active", "recent-notices", recent[-1]
        elif before in ("active", "dormant"):
            status, reason, source = "dormant", "no-recent-notices", "sample to " + as_of
        else:
            status, reason, source = "unknown", "no-dated-evidence", None
        current[a] = {"status": status, "reason": reason, "source": source}
        if status != before:
            transitions.append({"authority": a, "from": before, "to": status, "on": as_of, "reason": reason,
                                "source": source})
    return {"as_of": as_of, "status": current, "transitions": transitions}


def propose_transition(current, proposal):
    """B29.10 A manual move to non-procuring needs a mandate document; an empty sample is never enough."""
    if proposal["to"] not in STATUSES:
        raise Rejected("unknown-status", status=proposal["to"])
    if proposal["to"] == "non-procuring" and not proposal.get("mandate_document"):
        raise Rejected("mandate-evidence-missing", authority=proposal["authority"], claimed=proposal.get("reason"))
    return dict(current, **{proposal["authority"]: {"status": proposal["to"], "reason": proposal.get("reason"),
                                                    "source": proposal["mandate_document"]}})


# B29-2 ------------------------------------------------------------------------------------------------
def _issuer_at(units, code, day):
    unit = units.get(code)
    if unit is None or unit["from"] is None:
        return {"code": code, "status": "unresolved"}
    if within(day, unit["from"], unit["to"]):
        return {"code": code, "status": "active"}
    if day < unit["from"]:
        return {"code": code, "status": "not-yet-created"}
    return {"code": code, "status": "retired", "successors": unit["successors"]}


def group_check(fx):
    """B29-2 Issue and publication dates resolve separately; retired codes keep their buyer and add no tender."""
    lgd = lgd_history(fx["units"], fx["changes"], fx["publications"])
    owners = procurement_owner(fx["notices"], fx["offices"], fx["hosts"], fx["delegations"])
    packages = pmgsy_opportunities(fx["pmgsy"])
    matrix = jurisdiction_matrix(fx["requirements"], fx["observations"], MATRIX_AS_OF_DEFAULT)
    status = authority_status(fx["prior"], fx["authority_notices"], fx["evidence"], STATUS_AS_OF_DEFAULT,
                              GROUP_AUTHORITIES)
    units = lgd["units"]
    lineage = {}
    for code, unit in units.items():
        for succ in unit["successors"]:
            lineage[succ] = lineage.get(code, code)
    tenders = {}
    for row in fx["listings"]:
        root = lineage.get(row["code"], row["code"])
        key = (ref_key(row["ref"]), root)
        issuer = _issuer_at(units, row["code"], row["issued"])
        host = _issuer_at(units, row["code"], row["published"])
        entry = tenders.setdefault(key, {"ref": key[0], "lineage_root": root, "listings": [], "issuer": None})
        entry["listings"].append({"listing": row["listing"], "code": row["code"], "issue_check": issuer["status"],
                                  "publication_check": host["status"]})
        if issuer["status"] == "active" and entry["issuer"] is None:
            entry["issuer"] = {"code": row["code"], "basis": "issue-date " + row["issued"]}
    buyers = sorted(c for c, u in units.items() if u["from"] is not None)
    return {"tenders": len(tenders), "tender_rows": [tenders[k] for k in sorted(tenders)],
            "buyers": buyers, "retired_buyers_kept": [c for c in lgd["retired"] if c in buyers],
            "pending_codes": [p["code"] for p in lgd["pending"]],
            "owners": {k: v["owner"] for k, v in owners.items()}, "packages": packages["confirmed"],
            "matrix_gaps": {j: [e["cell"] for e in r["exposed"]] for j, r in matrix.items()},
            "status": {a: s["status"] for a, s in status["status"].items()}}

