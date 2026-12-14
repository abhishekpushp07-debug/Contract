"""R39 investigation: alias inventory, independent identity check, stage diagnosis, queues and access approval."""
from copy import deepcopy

from rights import evaluate  # reuse the dated, per-action permission engine for route grants

from v3.r39.core import Rejected, norm


# R39.11 ---------------------------------------------------------------------------------------------------------
def resolve_authority(name, inventory, *, state=None, office=None, on=None):
    """R39.11 Match a reported name through dated aliases and state/office context before proposing a new buyer."""
    hits = []
    for auth in inventory:
        for alias in auth["names"]:
            if norm(alias["name"]) != norm(name):
                continue
            current = alias["valid_to"] is None or (on is not None and on < alias["valid_to"])
            hits.append({"authority": auth["id"], "state": auth["state"], "offices": auth["offices"],
                         "matched": "current_name" if current else "former_name", "valid_to": alias["valid_to"]})
    if state is not None:
        hits = [h for h in hits if norm(h["state"]) == norm(state)]
    if office is not None and len(hits) > 1:
        hits = [h for h in hits if norm(office) in {norm(o) for o in h["offices"]}] or hits
    if not hits:
        return {"status": "propose_new", "authority": None}
    if len(hits) > 1:
        return {"status": "ambiguous", "candidates": sorted(h["authority"] for h in hits)}
    hit = hits[0]
    return {"status": "existing", "authority": hit["authority"], "matched": hit["matched"],
            "valid_to": hit["valid_to"]}


# R39.12 ---------------------------------------------------------------------------------------------------------
def verify_identity(authority_id, inventory, directory, submitted_url=None):
    """R39.12 Identity comes only from an independent directory entry; a submitted address stays unverified text."""
    submitted = {"text": submitted_url, "verified": False} if submitted_url else None
    entry = directory.get(authority_id)
    if entry is None:
        return {"status": "unverified", "reason": "no_independent_directory_entry", "authority": authority_id,
                "official_url": None, "citation": None, "submitted": submitted}
    names = {norm(a["name"]) for auth in inventory if auth["id"] == authority_id for a in auth["names"]}
    if norm(entry["name"]) not in names:
        return {"status": "unverified", "reason": "directory_name_mismatch", "authority": authority_id,
                "official_url": None, "citation": None, "submitted": submitted}
    if submitted:
        submitted["matches_directory"] = submitted_url.rstrip("/") == entry["official_url"].rstrip("/")
    return {"status": "verified", "reason": None, "authority": authority_id, "official_url": entry["official_url"],
            "citation": deepcopy(entry["citation"]), "submitted": submitted}


# R39.13 ---------------------------------------------------------------------------------------------------------
def classify(reference, stages):
    """R39.13 Join source, capture, parse and index by reference; name the first missing stage."""
    source = stages["expected"].get(reference)
    if source is None:
        return {"reference": reference, "reason": "missing_source", "stage": "expected_source"}
    if source in stages.get("exclusions", {}):
        return {"reference": reference, "reason": "published_exclusion", "stage": "access",
                "exclusion": deepcopy(stages["exclusions"][source])}
    for stage, reason in (("captures", "collection_failure"), ("parsed", "parse_error"), ("indexed", "indexing_lag")):
        if reference not in stages[stage]:
            return {"reference": reference, "reason": reason, "stage": stage}
    return {"reference": reference, "reason": "present", "stage": None}


# R39.14 / R39-3 -------------------------------------------------------------------------------------------------
QUEUES = {"missing_source": "source-onboarding", "collection_failure": "collection-operations",
          "parse_error": "parser-maintenance", "indexing_lag": "search-index", "published_exclusion": "rights-review",
          "identity_unverified": "authority-review"}
RECOVERABLE = {"collection_failure", "parse_error", "indexing_lag", "missing_source"}


class Investigation:
    """R39.14 Case states: every unresolved diagnosis names a reason and its owning queue; closures are typed."""

    def __init__(self):
        self.cases = {}

    def open(self, ref, at):
        self.cases.setdefault(ref, {"state": "received", "reason": None, "queue": None, "history": [],
                                    "outcome": None, "opened_at": at, "updated_at": at})
        return self.cases[ref]

    def assign(self, ref, reason, queue, at):
        case = self.cases[ref]
        if reason == "present":
            raise Rejected("nothing_to_assign")
        if reason not in QUEUES:
            raise Rejected("unknown_reason", diagnosis=reason)
        if not queue:
            raise Rejected("queue_required", diagnosis=reason)
        if queue != QUEUES[reason]:
            raise Rejected("queue_mismatch", diagnosis=reason, queue=queue)
        if case["state"] == "closed":
            raise Rejected("case_closed")
        step = {"reason": reason, "queue": queue, "at": at}
        if case["history"] and {k: v for k, v in case["history"][-1].items() if k != "at"} == \
                {"reason": reason, "queue": queue}:
            return case  # repeated diagnosis: no new transition
        case.update(state="diagnosed", reason=reason, queue=queue, updated_at=at)
        case["history"].append(step)
        return case

    def close(self, ref, outcome, at, evidence=None):
        """R39-3 A published exclusion closes only as a documented exclusion, never as a recovered gap."""
        case = self.cases[ref]
        reason = case["reason"]
        if outcome == "recovered":
            if reason == "published_exclusion":
                raise Rejected("exclusion_not_recovery")
            if reason not in RECOVERABLE:
                raise Rejected("not_diagnosed")
            if not evidence or evidence.get("status") != "verified":
                raise Rejected("recovery_unverified")
        elif outcome == "documented_exclusion":
            if not evidence or not evidence.get("reason") or not evidence.get("date"):
                raise Rejected("exclusion_undocumented")
        else:
            raise Rejected("unknown_outcome", outcome=outcome)
        case.update(state="closed", outcome=outcome, closed_at=at, updated_at=at, evidence=deepcopy(evidence))
        return case

    def coverage(self):
        """R39-3 Gap counts: an excluded gap stays open in coverage, separate from recovered gaps."""
        closed = [c for c in self.cases.values() if c["state"] == "closed"]
        return {"recovered": sum(c["outcome"] == "recovered" for c in closed),
                "excluded": sum(c["outcome"] == "documented_exclusion" for c in closed),
                "gaps_open": sum(c["outcome"] != "recovered" for c in self.cases.values())}


# R39.15 ---------------------------------------------------------------------------------------------------------
def candidate_source(identity, route):
    """R39.15 A verified department becomes a candidate source with no collection capability."""
    if identity["status"] != "verified":
        raise Rejected("identity_unverified")
    return {"source": "cand-" + identity["authority"], "authority": identity["authority"], "route": route,
            "capabilities": [], "identity_citation": identity["citation"]}


def schedule(candidate, snapshots, at, interval_minutes=60):
    """R39.15 Resolve the route's listing grant at scheduling time; the candidate itself never changes."""
    resource = {"id": candidate["source"], "url": candidate["route"], "owner": candidate["authority"],
                "class": "notice"}
    request = {"id": "listing", "at": at, "resource": resource["id"], "action": "listing",
               "interval_minutes": interval_minutes}
    decision = evaluate({"snapshots": snapshots, "resources": [resource], "requests": [request]})["decisions"][0]
    return {"source": candidate["source"], "scheduled": decision["status"] == "allow" and decision["schedule"],
            "status": decision["status"], "reason": decision["reason"], "snapshot": decision["snapshot"]}
