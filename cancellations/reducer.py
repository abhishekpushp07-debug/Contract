"""Derive a detached, private view for one invitation. Never submit or send."""
from datetime import timedelta
import json

from budget.model import digest
from identity.model import MAX_INPUT, encode, key
from lifecycle.window import instant
from lots.model import bounded, plain
from network.rules import identifier
from policy.model import fields, require
from validators.metadata import utc
from .evidence import bind, corroborate


def _timing(panel, history, warnings):
    cutoff = panel.get("cutoff")
    if "cutoff" in panel:
        require(utc(cutoff) <= utc(panel["known_at"]), "Future historical cutoff")
    logs = {}
    events = {event["order"] for event in history}
    for entry in bounded(panel.get("alerts", []), "alert records", 16):
        fields(entry, "order at citation")
        require(entry["order"] in events and entry["order"] not in logs
                and utc(entry["at"]) <= utc(panel["known_at"]), "Unbound alert")
        plain(entry["citation"])
        logs[entry["order"]] = entry
    for event in history:
        log = logs.get(event["order"])
        event.update(alert=log, lag_seconds=None, late=None, timely=None)
        if log:
            require(event["kind"] in ("cancelled", "withdrawn") and log["at"] >= event["observed_at"],
                    "Alert predates evidence or has the wrong subject")
            if event["visible_at"]:
                event["lag_seconds"] = int((utc(log["at"]) - utc(event["visible_at"])).total_seconds())
            else:
                warnings.append(dict(code="unknown_visibility", order=event["order"]))
        if cutoff:
            event["late"] = event["observed_at"] > cutoff
            if event["late"]:
                warnings.append(dict(code="late_observation", order=event["order"]))
            if log:
                event["timely"] = log["at"] <= cutoff


def _listing_conflict(listing, history, as_of):
    # C062 uses the Indian civil clock. Compare at the listing observation,
    # including the exact order boundary and any intervening rescissions.
    seen = utc(listing["source"]["observed_at"]) + timedelta(minutes=330)
    local = seen.replace(tzinfo=None).isoformat(timespec="seconds")
    if local > as_of:
        return False
    standing = set()
    for action in history:
        if instant(action["effective_at"], "issuer_local", allow_day=True) > local:
            break
        if listing["lot"] not in action["lots"]:
            continue
        if action["kind"] in ("cancelled", "withdrawn"):
            standing.add(action["order"])
        elif action["kind"] == "reinstated":
            standing.discard(action["target"])
    return bool(standing)


def _lots(tree, projected, as_of, history, warnings):
    lots = {}
    for record in tree["lots"]:
        name = record["id"]
        state = projected[name]
        status = state["status"]
        require(state["lot_id"] == record["lot_id"], "Lot identity changed")
        # Only deadline changes may follow the founding event. Apply their
        # clock arithmetic exclusively to nonterminal C036 states.
        submissions = []
        for change in record["history"]:
            if "deadline" in change["after"]:
                deadline = change["after"]["deadline"]
                instant(deadline, "issuer_local")
                submissions.append(dict(event=change["event"], issued_on=change["issued_on"],
                                        citation=change["citation"], deadline=deadline,
                                        revision_id=change["revision_id"]))
        if status in ("open", "elapsed", "published") and submissions:
            status = "open" if instant(record["deadline"], "issuer_local") > as_of else "elapsed"
        # C033 retains a derived event key. A printed corrigendum number
        # alone cannot prove which revision to undo. Hold only affected
        # revised lots and keep all dates for an independently verified rebuild.
        revisions = [change["event"] for change in record["history"][1:]]
        for event in history:
            if (revisions and event["kind"] == "revision_revoked"
                    and not event["pending"] and name in event["lots"]):
                warnings.append(dict(code="deadline_rebuild_required", lot=name,
                                     order=event["order"], target=event["target"], revisions=revisions))
                if status in ("open", "elapsed", "published"):
                    status = "review"
        active = status == "open"
        lots[name] = dict(lot_id=record["lot_id"], label=record["label"], title=record["title"],
                          status=status, active=active, bid_enabled=active,
                          submission=record["deadline"] if active else None,
                          submission_history=submissions, timeline=state["timeline"])
    return lots


def _documents(tree, lots):
    result = []
    for doc in tree["documents"]:
        code = doc["lot"]
        relevant = [code] if code else sorted(lots)
        current = [lot for lot in relevant if lots[lot]["active"]]
        result.append(dict(doc, current_lots=current, historical_only=not current,
                           package_status=lots[code]["status"] if code else None))
    return result


def _queues(panel, parent, lots, history):
    reminders, intents = [], []
    reversed_ids = {e["target"] for e in history if e["kind"] == "reinstated" and not e["pending"]}
    for name in ("reminders", "watches"):
        seen = set()
        for item in bounded(panel.get(name, []), name, 256):
            fields(item, "id parent lot")
            identifier(item["id"])
            lot = item["lot"]
            require(item["parent"] == parent and lot in lots and (item["id"], lot) not in seen,
                    "Unbound or repeated subscription")
            seen.add((item["id"], lot))
            state = lots[lot]
            actions = [e for e in history if lot in e["lots"] and not e["pending"]
                       and e["kind"] in ("cancelled", "withdrawn")]
            if name == "reminders":
                # A rescission requires rebuilding reminders. Never revive the old queue.
                invalid = bool(actions) or not state["active"]
                reminders.append(dict(item, state="invalidated" if invalid else "queued",
                                      invalidated_by=[e["order"] for e in actions], sent=False))
            elif state["status"] in ("cancelled", "withdrawn"):
                for action in actions:
                    if action["order"] not in reversed_ids:
                        intents.append(dict(watch=item["id"], parent=parent, lot=lot,
                                            order=action["order"], kind=action["kind"], sent=False,
                                            id=key("intent", item, action["evidence"]["event"])))
                        break
    return reminders, intents


def _apply(panel):
    fields(panel, "candidates orders as_of known_at", "echoes listings alerts watches reminders cutoff")
    parent, tree, projected, history, warnings = bind(panel)
    listings = corroborate(panel, parent, history)
    _timing(panel, history, warnings)
    as_of = instant(panel["as_of"], "issuer_local")
    lots = _lots(tree, projected, as_of, history, warnings)
    for listing in listings:
        lot = listing["lot"]
        listing["conflict"] = _listing_conflict(listing, history, as_of)
        if listing["conflict"]:
            warnings.append(dict(code="active_listing_conflict", lot=lot, reference=listing["reference"]))
    for event in history:
        if event["reason"] is None and event["kind"] in ("cancelled", "withdrawn", "reinstated"):
            warnings.append(dict(code="reason_unknown", order=event["order"]))
        if event["pending"]:
            warnings.append(dict(code="pending_effect", order=event["order"]))
    reminders, intents = _queues(panel, parent["parent"], lots, history)
    active = sorted(lot for lot in lots if lots[lot]["active"])
    states = {lot["status"] for lot in lots.values()}
    status = next(iter(states)) if len(states) == 1 else "mixed"
    return dict(parent=parent["parent"], scope=parent["scope"], profile=parent["profile"],
                division=parent["division"], round=parent["round"], financial_year=parent["financial_year"],
                invitation_sha256=parent["input_sha256"], receipts=tree["evidence"], title=parent["title"],
                status=status, visible_in_history=True, as_of=panel["as_of"], known_at=panel["known_at"],
                cutoff=panel.get("cutoff"), audit=history, lots=lots, active_lots=active,
                active_count=len(active), documents=_documents(tree, lots), listings=listings,
                reminders=reminders, intents=intents, warnings=warnings, register_warnings=tree["warnings"],
                review_required=bool(warnings or tree["warnings"] or any(
                    e["evidence"]["review"] or e["evidence"]["warnings"] or e["evidence"]["discovery_warnings"]
                    for e in history)), input_sha256=digest(panel), sent=False, bid_allowed=False,
                send_allowed=False, fetch_allowed=False, download_allowed=False, publication_allowed=False,
                coverage_certified=False)


def apply_cancellation(notice):
    """Rebuild one scoped invitation from reviewed offline evidence."""
    try:
        raw = encode(notice).encode()
        require(len(raw) <= MAX_INPUT, "Oversized notice")
        return json.loads(encode(_apply(json.loads(raw))))
    except (KeyError, TypeError, IndexError, AttributeError, RecursionError, OverflowError,
            StopIteration, OSError, AssertionError) as exc:
        raise ValueError("Invalid cancellation evidence") from exc


def validate(notice, decision):
    """Recompute every decision field before using a saved view."""
    expected = apply_cancellation(notice)
    require(isinstance(decision, dict) and decision.keys() == expected.keys(), "Changed sections")
    for section, value in expected.items():
        require(encode(value) == encode(decision[section]), "Changed " + section)
    return True
