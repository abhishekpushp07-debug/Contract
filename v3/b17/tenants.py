"""B17 group 2 controls: nProcure hosts, permitted office lists, channel crosswalk, notice traces and envelopes."""
import re
from datetime import date, timedelta

from rights import evaluate  # reuse the dated, per-action permission engine for each tenant's usage terms

from v3.b17.common import Rejected, at, host, ref, sha

URL = re.compile(r"https?://[^\s,;)]+", re.I)
RETRY_DAYS, NEXT_DAYS = 1, 7


def inventory_hosts(bids, probes):
    """B17.06 Group bids by the full submission hostname and record each host's own response and next dated check."""
    hosts = {}
    for bid in bids:
        found = URL.findall(bid["clause"])
        if not found:
            raise Rejected("no-submission-host", bid=bid["id"])
        name = host(found[0])
        entry = hosts.setdefault(name, {"bids": [], "buyers": []})
        entry["bids"].append(bid["id"])
        entry["buyers"].append(bid["buyer"])
    for name, entry in hosts.items():
        probe = probes.get(name)
        if probe is None:
            entry.update(state="unchecked", http=None, observed=None, next_check=None, export_request=None)
            continue
        day = date.fromisoformat(probe["observed"][:10])
        ok = probe["status"] == 200
        entry.update(state="reachable" if ok else "access-gap", http=probe["status"], observed=probe["observed"],
                     next_check=(day + timedelta(days=NEXT_DAYS if ok else RETRY_DAYS)).isoformat(),
                     export_request=None if ok else {"state": "queued", "dated": day.isoformat()})
    return {"hosts": dict(sorted(hosts.items())),
            "gaps": sorted(h for h, e in hosts.items() if e["state"] != "reachable")}


def _permitted(tenant, terms, when):
    url = "https://%s/org/list" % tenant["host"]
    asks = [{"id": tenant["id"], "resource": tenant["id"], "action": "extract", "at": when}]
    res = [{"id": tenant["id"], "url": url, "owner": tenant["id"], "class": "notice", "public": True}]
    d = evaluate(dict(terms, resources=res, requests=asks))["decisions"][0]
    return d["status"] == "allow", d["reason"]


def snapshot_offices(tenants, pages, log, terms, when):
    """B17.07 Snapshot each permitted tenant's office tree by cursor; a missing tenant or page rejects statewide completeness."""
    out, reasons = {}, []
    for t in tenants:
        allowed, why = _permitted(t, terms, when)
        if not allowed:
            out[t["id"]] = {"state": "not-permitted", "reason": why}
            reasons.append({"tenant": t["id"], "reason": "not-permitted"})
            continue
        seen, missing, offices, cursor = [], [], {}, t["first"]
        while cursor:
            page = pages.get((t["id"], cursor))
            if page is None:
                missing.append(cursor)
                break
            seen.append(cursor)
            for o in page["offices"]:
                offices[o["id"]] = {"parent": o["parent"], "name": o["name"], "aliases": list(o["aliases"]),
                                    "retrieved": page["retrieved"], "cursor": cursor}
            cursor = page["next"]
        logged = [r["cursor"] for r in log if r["tenant"] == t["id"] and r["status"] == 200]
        unlogged = [c for c in seen if c not in logged]
        uncaptured = [c for c in logged if c not in seen and c not in missing]
        for oid, o in offices.items():
            o["path"] = _path(oid, offices)
        problems = ([{"reason": "page-missing", "cursors": missing}] if missing else []) + \
                   ([{"reason": "page-not-in-log", "cursors": unlogged}] if unlogged else []) + \
                   ([{"reason": "logged-page-not-captured", "cursors": uncaptured}] if uncaptured else []) + \
                   ([{"reason": "page-count", "declared": t["declared_pages"], "captured": len(seen)}]
                    if len(seen) != t["declared_pages"] else [])
        out[t["id"]] = {"state": "complete" if not problems else "incomplete", "host": t["host"], "pages": seen,
                        "offices": dict(sorted(offices.items())), "problems": problems}
        reasons += [dict(p, tenant=t["id"]) for p in problems]
    return {"tenants": out, "statewide": "complete" if not reasons else "rejected", "reasons": reasons}


def _path(oid, offices):
    chain = [oid]
    while offices.get(chain[-1], {}).get("parent") and chain[-1] in offices and len(chain) < 20:
        chain.append(offices[chain[-1]]["parent"])
    return "/".join(reversed(chain))


def crosswalk(departments, buyers, routes):
    """B17.08 Match routes to departments and buyers by principal ID only; agent names never match; anti-join both ways."""
    known = set(departments) | {b["id"] for b in buyers}
    by_principal, queue = {}, []
    for r in routes:
        if r["principal"] is None:
            queue.append({"item": r["id"], "reason": "route-no-principal", "agent": r.get("agent")})
            continue
        if r["principal"] not in known:
            queue.append({"item": r["id"], "reason": "route-unknown-principal", "agent": r.get("agent")})
            continue
        by_principal.setdefault(r["principal"], []).append(r)
    confirmed = {p: sorted(r["id"] for r in rs if r["verified"]) for p, rs in by_principal.items()}
    for b in buyers:
        if not confirmed.get(b["id"]):
            queue.append({"item": b["id"], "reason": "buyer-no-confirmed-route", "agent": None})
    departments_out = {}
    for d in departments:
        own = confirmed.get(d, [])
        via = sorted(rid for b in buyers if b["department"] == d for rid in confirmed.get(b["id"], []))
        agent_only = sorted(r["id"] for r in by_principal.get(d, []) if r.get("agent") and not r["verified"])
        departments_out[d] = {"own": own, "via_buyers": via, "unconfirmed_agent": agent_only}
        if not own and not via:
            queue.append({"item": d, "reason": "via-agent-unconfirmed" if agent_only else "department-no-route",
                          "agent": by_principal[d][0].get("agent") if agent_only else None})
    return {"departments": departments_out, "routes": {r["id"]: r["principal"] for r in routes},
            "queue": sorted(queue, key=lambda q: (q["reason"], q["item"]))}


def trace_notice(site, cited, search, details):
    """B17.09 Follow one host's result to its own detail page and bind files and amendments to the cited reference."""
    page = search.get(site)
    if page is None or page["status"] != 200:
        return {"host": site, "ref": cited, "state": "access-gap", "http": page and page["status"]}
    hits = [r for r in page["results"] if ref(r["ref"]) == ref(cited)]
    if not hits:
        return {"host": site, "ref": cited, "state": "missing-record", "http": 200}
    hit = hits[0]
    if host(hit["detail"]) != site:
        return {"host": site, "ref": cited, "state": "review", "reason": "cross-tenant-detail",
                "detail_host": host(hit["detail"]), "result_id": hit["result_id"]}
    detail = details.get(hit["detail"])
    if detail is None or detail["status"] != 200:
        return {"host": site, "ref": cited, "state": "access-gap", "http": detail and detail["status"]}
    if detail["result_id"] != hit["result_id"] or ref(detail["ref"]) != ref(cited):
        return {"host": site, "ref": cited, "state": "review", "reason": "detail-mismatch",
                "detail_ref": detail["ref"], "result_id": hit["result_id"]}
    return {"host": site, "ref": cited, "state": "bound", "result_id": hit["result_id"], "issuer": detail["issuer"],
            "files": [{"name": n, "sha256": sha(b), "bytes": len(b)} for n, b in detail["files"]],
            "amendments": list(detail["amendments"])}


def trace_all(cases, search, details):
    return {site: trace_notice(site, cited, search, details) for site, cited in cases}


def envelope_rows(notice):
    """B17.10 One row per envelope and delivery method, each carrying its own deadline even when times coincide."""
    rows, seen = [], set()
    for env in notice["envelopes"]:
        if not env.get("closes"):
            raise Rejected("envelope-without-deadline", envelope=env["envelope"])
        key = "%s/%s" % (env["envelope"], env["delivery"])
        if key in seen:
            raise Rejected("duplicate-envelope-row", row=key)
        seen.add(key)
        rows.append({"row": key, "envelope": env["envelope"], "delivery": env["delivery"],
                     "closes": at(env["closes"]).isoformat(), "where": env["where"], "source": env["source"]})
    coinciding = [[a["row"], b["row"]] for i, a in enumerate(rows) for b in rows[i + 1:] if a["closes"] == b["closes"]]
    channels = {}
    for r in rows:
        channels.setdefault(r["delivery"], []).append(r["envelope"])
    return {"ref": notice["ref"], "governing": notice["governing"], "rows": rows, "coinciding": coinciding,
            "channels": dict(sorted(channels.items()))}


def qualify(submission_host, inventory, traces):
    """B17-2 A submission route qualifies only on its own exact host's reachability and bound trace."""
    inv, trace = inventory["hosts"].get(submission_host), traces.get(submission_host)
    reasons = ([] if inv and inv["state"] == "reachable" else
               ["host-not-inventoried" if inv is None else "host-" + inv["state"]]) + \
              ([] if trace and trace["state"] == "bound" else ["no-bound-trace"])
    return {"host": submission_host, "qualified": not reasons, "reasons": reasons}
