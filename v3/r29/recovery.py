"""R29 group 5 (trust and recovery): zero-result coverage, wider suggestion, bounded retry, picker, trace."""
import copy

from v3.r29.core import Rejected, fold

FILTER_FIELDS = ("q", "department", "district", "emd_max", "estimate_min", "sort", "cursor")


def zero_explanation(requested, checked, total):
    """R29.21 Beside zero matches, list requested districts the edition never checked as unknown."""
    if total:
        return None
    checked_set = set(checked)
    covered = [d for d in requested if d in checked_set]
    unknown = [d for d in requested if d not in checked_set]
    return {"total": 0, "covered_no_match": covered, "unknown": unknown,
            "text": "No matches in checked districts" + (f"; {len(unknown)} district(s) not checked: "
                                                         + ", ".join(unknown) if unknown else "")}


def validate(filters):
    """R29.22 Only known filter fields, each a non-empty string; refuse anything else."""
    for key, value in filters.items():
        if key not in FILTER_FIELDS:
            raise Rejected("unknown_filter", key=key)
        if not isinstance(value, str) or not value.strip():
            raise Rejected("invalid_filter_value", key=key)
    return filters


def suggest_wider(filters):
    """R29.22 Clone validated filters and delete only the district and the obsolete page cursor."""
    if "district" not in validate(filters):
        return None
    wider = copy.deepcopy(filters)
    del wider["district"]
    wider.pop("cursor", None)
    return {"filters": wider, "label": "Search without the district restriction"}


class Retry:
    """R29.23 Bounded retry: the submitted query is snapshotted and retries count against its request ID."""

    def __init__(self, cap):
        if type(cap) is not int or cap < 0:
            raise Rejected("invalid_retry_cap")
        self.cap = cap
        self.requests = {}

    def submit(self, request_id, query):
        if request_id in self.requests:
            raise Rejected("duplicate_request_id", request=request_id)
        self.requests[request_id] = {"query": copy.deepcopy(query), "retries": 0, "state": "pending"}
        return self.view(request_id)

    def timed_out(self, request_id):
        entry = self.requests[request_id]
        if entry["state"] != "pending":
            raise Rejected("request_not_pending", request=request_id, state=entry["state"])
        entry["state"] = "timed_out" if entry["retries"] < self.cap else "stopped"
        return self.view(request_id)

    def retry(self, request_id):
        entry = self.requests[request_id]
        if entry["state"] != "timed_out":
            raise Rejected("retry_not_allowed", request=request_id, state=entry["state"])
        entry["retries"] += 1
        entry["state"] = "pending"
        return dict(self.view(request_id), query=copy.deepcopy(entry["query"]))

    def answered(self, request_id):
        entry = self.requests[request_id]
        if entry["state"] != "pending":
            raise Rejected("request_not_pending", request=request_id, state=entry["state"])
        entry["state"] = "answered"
        return self.view(request_id)

    def view(self, request_id):
        entry = self.requests[request_id]
        left = self.cap - entry["retries"]
        return {"request": request_id, "state": entry["state"], "retries": entry["retries"],
                "can_retry": entry["state"] == "timed_out",
                "message": {"stopped": f"Search stopped after {self.cap} retr{'y' if self.cap == 1 else 'ies'}."
                                       " Your query is kept.",
                            "timed_out": f"Search timed out. {left} retr{'y' if left == 1 else 'ies'} left."}
                .get(entry["state"])}


def department_picker(term, options):
    """R29.24 Filtered options plus a missing-department action kept outside the list and in the tab order."""
    words = fold(term).split()
    shown = [o for o in options if all(w in fold(o["label"]).split() for w in words)]
    action = {"role": "button", "text": "Department not listed? Tell us its name",
              "carries": term.strip(), "outside_list": True}
    tab_order = ["search"] + [f"option:{o['value']}" for o in shown] + ["missing-department"]
    status = f"{len(shown)} departments" if shown else "No matching department"
    return {"options": shown, "status": status, "missing_action": action, "tab_order": tab_order}


def trace(card, register):
    """R29.25 Join a sampled card to its permitted evidence by raw reference, issuer ID and lot."""
    row = next((r for r in register if r["evidence"] == card["evidence"]), None)
    if row is None:
        return {"notice": card["notice"], "status": "no_permitted_evidence", "mismatch": ["evidence"]}
    mismatch = [k for k in ("reference", "issuer", "lot") if row[k] != card[k]]
    return {"notice": card["notice"], "evidence": row["evidence"], "url": row["url"],
            "status": "matched" if not mismatch else "mismatch", "mismatch": mismatch}


def result_state(outcome, request=None, edition=None, retry=None):
    """R29-5 A failed search and a valid zero-match search render different headings, roles and actions."""
    if outcome["kind"] == "failed":
        # Retry is offered only while the bounded Retry view still allows it (R29.23).
        can_retry = bool(retry and retry.get("can_retry"))
        return {"kind": "failed", "heading": "Search failed", "role": "alert", "count": None,
                "actions": ["retry"] if can_retry else ["edit_search"],
                "detail": outcome.get("reason", "no response"), "query_kept": dict(request or {})}
    if outcome["kind"] != "ok":
        raise Rejected("unknown_outcome", kind=outcome["kind"])
    total = len(outcome["ids"])
    if total:
        return {"kind": "results", "heading": f"{total} notices", "role": "status", "count": total, "actions": []}
    requested = [request["district"]] if request and request.get("district") else []
    why = zero_explanation(requested, edition["checked_districts"] if edition else [], 0)
    suggestion = suggest_wider({k: v for k, v in (request or {}).items() if v})
    return {"kind": "zero", "heading": "0 notices", "role": "status", "count": 0,
            "actions": ["wider_search"] if suggestion else ["clear_filters"], "coverage": why,
            "suggestion": suggestion}
