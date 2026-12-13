"""Deterministic effective-time projection for one private invitation."""
from itertools import groupby
import json

from identity.model import encode, MAX_INPUT
from policy.model import fields, require
from validators.metadata import utc

from .evidence import collect


STATUS = {"active": "open", "close": "closed", "cancelled": "cancelled",
          "withdrawn": "withdrawn", "award": "awarded", "reopen": "open"}
TERMINAL = {"cancelled", "withdrawn", "awarded"}
POLICIES = {"V3": 2, "V4": 3}


def _lot(code, roster, original, timeline, as_of, minimum):
    deadline = original["reading"]["utc"] if original else None
    events = [row for row in timeline if code in row["lots"] and not row["pending"]]
    indexed = {row["id"]: row for row in events}
    status, basis, reason = "unknown", [], "no_confirmed_milestone"
    history, comparisons, warnings, conflicts, decisions, rejected = [], [], [], [], [], []
    pending = []

    def conflict(ids, cause):
        nonlocal status, reason, basis
        basis = sorted(set(ids))
        status, reason = "unknown", "unresolved_conflict"
        conflicts.append(dict(events=basis, cause=cause, resolved_by=None))

    def expire(at):
        nonlocal status, reason
        if status == "open" and deadline and deadline <= at:
            status, reason = "estimated_closed", "deadline_elapsed_without_confirmation"
            history.append(dict(at=deadline, events=basis, status=status, reason=reason))

    for when, entries in groupby(events, key=lambda row: row["effective_at"]):
        rows = list(entries)
        expire(when)
        actions, extensions = [], []
        for row in rows:
            kind, key = row["kind"], row["id"]
            if row["rank"] < minimum:
                comparisons.append(dict(event=key, rank=row["rank"], role=row["role"],
                                        reason="below_issuer_threshold"))
            elif row["role"] == "issuer_detail" and (
                    any(indexed[i]["rank"] > row["rank"] for i in basis)
                    or any(other["rank"] > row["rank"]
                           and (other["kind"] in STATUS or other["kind"] == "extend") for other in rows)):
                comparisons.append(dict(event=key, rank=row["rank"], role=row["role"],
                                        reason="higher_authority_present"))
            elif kind == "publish":
                if deadline:
                    require(deadline > when, "Submission deadline precedes publication")
                    status, basis, reason = "open", [key], "published_submission_window"
            elif kind == "extend":
                extensions.append(key)
                # An active scope ruling can settle the cancellation while
                # the old window is elapsed. Only the later effective schedule
                # supplies a fresh deadline for that resolved lot.
                settled_active = (reason == "active_without_current_window"
                                  and deadline is not None and deadline <= when
                                  and bool(decisions)
                                  and indexed[decisions[-1]["winner"]]["kind"] == "active")
                if status in ("open", "estimated_closed") or settled_active:
                    deadline = row["deadline"]
                    require(deadline > when, "Extension already elapsed at activation")
                    status, basis, reason = "open", [key], "effective_extension"
                elif status in TERMINAL or status == "closed":
                    conflict(basis + [key], "extension_against_final_decision")
                else:
                    warnings.append(dict(event=key, code="unsupported_extension"))
            elif kind == "opening" and "proposed_status" in row:
                rejected.append(dict(event=key, transition=[status, row["proposed_status"]],
                                     reason="opening_is_not_an_award"))
            elif kind == "revised":
                pending.append(key)
                warnings.append(dict(event=key, code="pending_classification"))
            elif kind in ("incomplete", "result"):
                warnings.append(dict(event=key, code=row.get("instrument", kind)))
            elif kind in STATUS:
                actions.append(row)

        if actions:
            ids = [row["id"] for row in actions]
            kinds = {row["kind"] for row in actions}
            new_states = {STATUS[k] for k in kinds}
            if reason == "unresolved_conflict":
                conflict(basis + ids, "additional_contested_evidence")
            elif extensions and new_states != {"open"}:
                conflict(extensions + ids, "contradictory_window")
            elif len(new_states) != 1 or ("reopen" in kinds and len(kinds) > 1):
                conflict(ids, "equal_authority")
            elif "reopen" in kinds:
                require(len(actions) == 1 and status == "closed"
                        and actions[0]["predecessor"] in basis, "Unbound reopening")
                deadline = actions[0]["deadline"]
                status, basis, reason = "open", ids, "explicit_reopening"
            else:
                target, = new_states
                # A fresh listing is never an implicit rescission. An award
                # signed during a supported open window also needs review.
                if ((status in TERMINAL and status != target)
                        or (target == "open" and status in ("closed", "estimated_closed"))
                        or (target == "awarded" and status == "open")):
                    conflict(basis + ids, "incompatible_transitions")
                else:
                    status, basis, reason = target, ids, "issuer_declaration"
                    if status == "closed":
                        deadline = None

        for row in rows:
            if row["kind"] != "adjudicate":
                continue
            winner = row["winner"]
            require(reason == "unresolved_conflict" and set(row["contested"]) == set(basis)
                    and {indexed[i]["kind"] for i in basis} == {"active", "cancelled"}
                    and all(indexed[i]["effective_at"] < when
                            and indexed[i]["available_at"] <= row["observed_at"] for i in basis),
                    "Decision must resolve the exact earlier conflict")
            decisions.append({k: row[k] for k in ("id", "operator", "assertion", "citation",
                                                  "page", "winner", "contested", "evidence")})
            for entry in conflicts:
                if entry["resolved_by"] is None:
                    entry["resolved_by"] = row["id"]
            status = STATUS[indexed[winner]["kind"]]
            basis, reason = [winner, row["id"]], "adjudicated_scope"
        # A scope decision establishes which notice governs. It cannot
        # supply a new deadline or backdate a second expiry to the old one.
        if status == "open" and ((deadline and deadline <= when)
                                or (not deadline and reason == "adjudicated_scope")):
            status, reason = "unknown", "active_without_current_window"
        history.append(dict(at=when, events=[r["id"] for r in rows], status=status, reason=reason))
    expire(as_of)
    if status == "estimated_closed":
        warnings.append(dict(code="closure_unconfirmed", at=deadline))
    if status == "unknown":
        warnings.append(dict(code=reason))
    review = bool(warnings or rejected or reason == "unresolved_conflict")
    return dict(lot_id=roster["lot_id"], label=roster["label"], status=status, history=history,
                reason=dict(code=reason, events=basis, minimum_rank=minimum),
                original_deadline=original, deadline=deadline if status in ("open", "estimated_closed") else None,
                estimated=status == "estimated_closed", conflicts=conflicts, comparisons=comparisons,
                rejected=rejected, pending_classification=pending, adjudications=decisions,
                warnings=warnings, review_required=review)


def project(events, as_of):
    """Rebuild one invitation. The default knowledge boundary equals the effective cutoff."""
    try:
        raw = encode(events).encode()
        require(len(raw) <= MAX_INPUT, "Oversize event panel")
        data = json.loads(raw)
        fields(data, "invitation timezone records", "known_at policy")
        known = data.get("known_at", as_of)
        utc(as_of)
        utc(known)
        policy = data.get("policy", "V4")
        require(policy in POLICIES, "Unsupported precedence version")
        source, roster, deadlines, history = collect(data, as_of, known)
        lots, queue = {}, []
        for code, entry in sorted(roster.items()):
            state = _lot(code, entry, deadlines.get(code), history, as_of, POLICIES[policy])
            lots[code] = state
            if state["reason"]["code"] == "unresolved_conflict":
                queue.append(dict(lot=code, priority="critical", events=state["reason"]["events"]))
        review = bool(source["source_warnings"] or any(l["review_required"] for l in lots.values()))
        report = dict(source, as_of=as_of, known_at=known, policy=policy, lots=lots, timeline=history,
                      conflict_queue=queue, review_required=review, bid_allowed=False,
                      send_allowed=False, publication_allowed=False, download_allowed=False,
                      mirror_allowed=False, fetch_allowed=False, coverage_certified=False)
        return json.loads(encode(report))
    except (KeyError, TypeError, IndexError, AttributeError, RecursionError, OverflowError,
            StopIteration, OSError, AssertionError) as exc:
        raise ValueError("Invalid timeline evidence") from exc


def compare(previous, current):
    """Return status changes between two views of the same roster."""
    require(previous["parent"] == current["parent"] and previous["scope"] == current["scope"]
            and previous["lots"].keys() == current["lots"].keys(), "Different rosters")
    changes = []
    for code, lot in sorted(previous["lots"].items()):
        new = current["lots"][code]
        require(lot["lot_id"] == new["lot_id"], "Changed lot identity")
        if lot["status"] != new["status"]:
            changes.append(dict(lot=code, before=lot["status"], after=new["status"],
                                events=new["reason"]["events"]))
    return changes


def refresh(index, events, as_of):
    """Produce a patch for one existing tender. Never rebuild another tender."""
    view = project(events, as_of)
    parent = view["parent"]
    require(parent in index, "Unknown tender")
    delta = compare(index[parent], view)
    return dict(recomputed=[parent], replacement=view, changes=delta)


def audit(views):
    """Count contradictory states once per distinct audited lot."""
    seen, clashes = set(), []
    for view in views:
        for code, lot in sorted(view["lots"].items()):
            key = lot["lot_id"]
            require(key not in seen, "Repeated lot in audit")
            seen.add(key)
            if lot["conflicts"]:
                clashes.append(dict(parent=view["parent"], lot=code, lot_id=key))
    require(seen, "Empty audit")
    return dict(audited=len(seen), contradictions=len(clashes), contested=clashes,
                percent=100 * len(clashes) / len(seen))


def validate(events, as_of, report):
    require(encode(project(events, as_of)) == encode(report), "Changed timeline projection")
    return True
