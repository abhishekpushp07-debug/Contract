"""B01 group 3 controls: event versus copy fields, upstream roots, directory and rights, amendment routes, print leads."""
import hashlib
import json
from collections import Counter
from urllib.parse import urlsplit

import rights
from v3.b01.common import Rejected, digest

EVENT_KEYS = ("issuer", "office", "year", "ref", "package", "lot", "event")


# B01.11 -----------------------------------------------------------------------------------------------
def _closing(observations):
    """B01.11 Two different closing times stay unresolved; a later capture never establishes precedence."""
    values = sorted({o["value"] for o in observations})
    if len(values) == 1:
        return {"verdict": "single", "value": values[0], "countdown": True, "observations": observations}
    return {"verdict": "unresolved", "value": None, "countdown": False,
            "observations": sorted(observations, key=lambda o: (o["value"], o["copy_id"]))}


def register_copies(copies):
    """B01.11 One event per issuer/office/reference/lot/event; host, URL and copy language live on publication records."""
    events, publications = {}, []
    for copy in copies:
        key = "|".join(str(copy[k]) for k in EVENT_KEYS)
        event = events.setdefault(key, {"key": {k: copy[k] for k in EVENT_KEYS}, "language": None,
                                        "territory": None, "cites": {}, "closing_obs": [], "conflicts": []})
        for field in ("language", "territory"):
            cited = copy.get("cited", {}).get(field)
            if cited is None:
                continue  # a mirror or national host never supplies scope by itself
            if event[field] is None:
                event[field], event["cites"][field] = cited["value"], cited["cite"]
            elif event[field] != cited["value"]:
                event["conflicts"].append(field)
        if copy.get("closing"):
            event["closing_obs"].append({"value": copy["closing"]["value"], "captured_at": copy["closing"]["captured_at"],
                                         "copy_id": copy["copy_id"]})
        publications.append({"copy_id": copy["copy_id"], "event": key, "host": urlsplit(copy["url"]).hostname,
                             "url": copy["url"], "copy_language": copy["copy_language"]})
    out = {}
    for key, event in events.items():
        closing = _closing(event["closing_obs"]) if event["closing_obs"] else None
        body = {"key": event["key"], "language": event["language"], "territory": event["territory"],
                "cites": event["cites"], "conflicts": sorted(set(event["conflicts"])), "closing": closing}
        out[key] = dict(body, digest=digest(body))
    return {"events": out, "publications": publications}


# B01.12 -----------------------------------------------------------------------------------------------
def root_of(sources, source_id):
    seen = []
    while source_id is not None:
        if source_id in seen:
            raise Rejected("upstream-cycle", path=seen)
        if source_id not in sources:
            raise Rejected("unknown-source", source_id=source_id)
        seen.append(source_id)
        source_id = sources[source_id].get("upstream")
    return seen[-1]


def independent_check(sources, buyer):
    """B01.12 A check is independent only when its upstream root differs from the notice and correction roots."""
    primary = root_of(sources, buyer["primary"])
    correction = root_of(sources, buyer["correction"]) if buyer.get("correction") else None
    check = root_of(sources, buyer["check"])
    shared = check in {primary, correction}
    return {"buyer": buyer["buyer"], "roots": {"primary": primary, "correction": correction, "check": check},
            "independent": not shared, "reason": "same-root" if shared else None}


# B01.13 -----------------------------------------------------------------------------------------------
def reconcile_directory(raw, pinned_sha256):
    """B01.13 Reconcile the pinned directory by operator host, path and use; every entry stays a candidate."""
    if hashlib.sha256(raw).hexdigest() != pinned_sha256:
        raise Rejected("unpinned-directory")
    entries = json.loads(raw)["entries"]
    rows = []
    for entry in entries:
        parts = urlsplit(entry["url"])
        rows.append({"id": entry["id"], "operator": parts.hostname, "path": parts.path,
                     "use": "discovery-only", "level": entry["kind"], "status": "candidate",
                     "rights": "unknown"})
    per_host = Counter(r["operator"] for r in rows)
    return {"entries": len(rows), "hosts": len(per_host),
            "shared_hosts": {h: sorted(r["id"] for r in rows if r["operator"] == h)
                             for h, n in sorted(per_host.items()) if n > 1},
            "rows": sorted(rows, key=lambda r: r["id"]), "eligible_recurring": []}


def add_candidates(reconciled, candidates):
    """B01.13 Direct NHAI and local gaps join as dated-terms candidates with no collection eligibility."""
    known = {r["id"] for r in reconciled["rows"]}
    added = []
    for cand in candidates:
        if cand["id"] in known:
            raise Rejected("duplicate-candidate", id=cand["id"])
        added.append({"id": cand["id"], "operator": urlsplit(cand["url"]).hostname, "kind": cand["kind"],
                      "terms": {"url": cand["terms_url"], "observed_on": cand.get("terms_observed_on")},
                      "status": "candidate", "eligible": []})
    return added


def operation_status(panel, resource, action, at):
    """B01.13 One permission decision for one operation at one instant (delegates to rights.evaluate)."""
    request = {"id": "op", "at": at, "resource": resource, "action": action}
    return rights.evaluate(dict(panel, requests=[request]))["decisions"][0]["status"]


def collection_plan(panel, resource, runs, redistribution=("mirror", "derivative")):
    """B01.13 Recurring collection needs a grant for every planned run; redistribution needs its own grant."""
    requests = [{"id": f"run{i}", "at": at, "resource": resource, "action": "retrieve"}
                for i, at in enumerate(runs)]
    requests += [{"id": f"re-{act}", "at": runs[0], "resource": resource, "action": act} for act in redistribution]
    decisions = {d["id"]: d for d in rights.evaluate(dict(panel, requests=requests))["decisions"]}
    run_status = [[decisions[f"run{i}"]["status"], decisions[f"run{i}"]["reason"]] for i in range(len(runs))]
    blocked = [i for i, (status, _) in enumerate(run_status) if status != "allow"]
    recurring = "eligible" if len(runs) > 1 and not blocked else "ineligible"
    return {"runs": run_status, "recurring": recurring,
            "first_blocked_run": blocked[0] if blocked else None,
            "redistribution": {act: decisions[f"re-{act}"]["status"] for act in redistribution},
            "redistribution_eligible": all(decisions[f"re-{a}"]["status"] == "allow" for a in redistribution)}


def deposit_conditions(listing, extract_status):
    """B01.13 Documented deposit alternatives stay separate conditions, and only where processing is granted."""
    if extract_status != "allow":
        return {"status": "withheld", "conditions": []}
    return {"status": "extracted",
            "conditions": [{"condition_id": f"{listing['ref']}#deposit-{i + 1}", "text": alt}
                           for i, alt in enumerate(listing["deposit_alternatives"])]}


# B01.14 -----------------------------------------------------------------------------------------------
def amendment_matrix(buyers, routes):
    """B01.14 Amendment coverage is established only by a cited clause or observed correction; otherwise unknown."""
    matrix = {}
    for buyer in buyers:
        bid = buyer["buyer"]
        invitation = routes.get((bid, "invitation"))
        amend = routes.get((bid, "amendment"))
        inv_status = "verified" if invitation and invitation.get("verified") else "unverified"
        if amend is None:
            status, reason = "unknown", "no-route"
        elif amend.get("support") not in ("clause", "observed-correction") or not amend.get("cite"):
            status, reason = "unknown", "no-supporting-citation"
        elif invitation and amend.get("resolves_to") in (invitation["url"], invitation.get("list_url")):
            status, reason = "unknown", "redirects-to-invitation-list"
        else:
            status, reason = "established", amend["support"]
        matrix[bid] = {"invitation": inv_status, "amendment": status, "reason": reason}
    return {"matrix": matrix,
            "summary": {"established": sum(m["amendment"] == "established" for m in matrix.values()),
                        "unknown": sum(m["amendment"] == "unknown" for m in matrix.values())}}


# B01.15 -----------------------------------------------------------------------------------------------
def group_clippings(clippings):
    """B01.15 Print copies merge into one lead only when PR number, issuer and bid reference all agree."""
    leads = {}
    for clip in sorted(clippings, key=lambda c: (c["edition"], c["district"], c["issue_date"], c["clip_id"])):
        key = "|".join((clip["pr"], clip["issuer"], clip["bid_ref"]))
        lead = leads.setdefault(key, {"pr": clip["pr"], "issuer": clip["issuer"], "bid_ref": clip["bid_ref"],
                                      "citations": []})
        lead["citations"].append({"clip_id": clip["clip_id"], "edition": clip["edition"],
                                  "district": clip["district"], "issue_date": clip["issue_date"]})
    return {"leads": leads, "count": len(leads)}


# B01-3 ------------------------------------------------------------------------------------------------
def count_opportunities(registered, leads):
    """B01-3 Print leads join the registered event by issuer and reference; citations add up, opportunities do not."""
    opportunities = {}
    for key, event in registered["events"].items():
        opportunities[key] = {"citations": sorted(p["copy_id"] for p in registered["publications"]
                                                  if p["event"] == key), "print": []}
    unmatched = []
    for lead_key, lead in leads["leads"].items():
        hits = [k for k, e in registered["events"].items()
                if e["key"]["issuer"] == lead["issuer"] and e["key"]["ref"] == lead["bid_ref"]]
        if len(hits) == 1:
            opportunities[hits[0]]["print"] += [c["clip_id"] for c in lead["citations"]]
        else:
            unmatched.append(lead_key)
    return {"opportunities": len(opportunities) + len(unmatched), "detail": opportunities,
            "unmatched_leads": unmatched,
            "citations": sum(len(o["citations"]) + len(o["print"]) for o in opportunities.values())}
