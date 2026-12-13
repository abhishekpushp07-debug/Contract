"""Join issuer observations to exact lot revisions and submission histories."""
from copy import deepcopy
import json

from identity.model import MAX_INPUT, encode, key
from lifecycle import project
from lots import inspect
from lots.model import bounded
from policy.model import fields, require
from rights.schema import canonical_origin
from validators.metadata import utc

from .reader import read


def _base(panel):
    invitation = panel["invitation"]
    fields(invitation, "delivery events")
    tree = inspect(invitation)
    parent = tree["parent"]
    scope, profile = parent["scope"], parent["profile"]
    lots = {lot["id"]: lot for lot in tree["lots"]}
    as_of, known = panel["as_of"], panel["known_at"]
    utc(as_of)
    utc(known)
    require(all(r["issued_on"] <= as_of[:10] and r["observed_at"] <= known
                for r in tree["evidence"].values()), "Unavailable lot revision")
    issuer = {k: profile[k] for k in ("buyer", "source_id", "tenant", "selector")}
    deliveries = [invitation["delivery"], *bounded(panel["actions"], "actions", 127)]
    schedule = project(dict(clock="utc", issuer=issuer, deliveries=deliveries,
                            lots=list(lots), as_of=as_of, known_at=known))
    timeline = schedule["timeline"]
    require(len(schedule["rounds"]) == 1 and len(timeline) == len(deliveries)
            and schedule["rounds"][0]["tender_id"] == scope["tender_id"],
            "Expected distinct available actions for one invitation")
    for observation in schedule["observations"]:
        require(observation["fields"]["reference"]["raw"] == scope["reference"]
                and observation["profile"]["source_key"] == scope["source_key"]
                and canonical_origin(observation["profile"]["url"]) == canonical_origin(profile["url"]),
                "Action outside invitation")
    require(timeline[0]["kind"] == "published" and timeline[0]["scope"] == "package"
            and parent["observation_id"] in timeline[0]["observation_ids"]
            and all(e["kind"] in ("extension", "closing", "clarification", "bid_opening",
                                  "withdrawn", "cancelled") for e in timeline[1:]),
            "Expected one original posting followed by submission actions")
    return tree, lots, schedule


def _check_revision(event, award):
    require(award and award["current_event"] == event["predecessor"]
            and award["award_reference"] == event["award_reference"],
            "Missing, stale or unrelated award predecessor")
    require(award["current_at"] < event["effective_at"]
            and award["published_at"] <= event["published_at"], "Invalid award revision order")


def _value(amount):
    """Compare amounts at the finest accepted precision (millionths)."""
    return amount["coefficient"] * 10 ** (6 + amount["exponent"])


def _window_conflict(window, events, award):
    """Replay this lot's submission evidence at signature and check later reopenings."""
    signed = award["signed_at"]
    deadlines = set(window["deadline_chain"])
    # Events are ordered by effective time with C034 predecessor order at ties.
    # Never use the current status alone to decide a historical overlap.
    current = closing = reopened = None
    for event in events:
        when = event["effective_at"]
        if when <= signed:
            if event["id"] in deadlines:
                current = event
            elif event["kind"] == "closing":
                closing = event
        elif event["id"] in deadlines and when < event["deadline"] and reopened is None:
            reopened = event

    # A close only resolves the exact interval in force when it took effect.
    # Tied opening and closing declarations have no reliable precedence.
    if (current and signed < current["deadline"]
            and (not closing or closing["effective_at"] <= current["effective_at"])):
        cause = current
        reason = ("ambiguous_window_at_signature"
                  if closing and closing["effective_at"] == current["effective_at"]
                  else "open_at_signature")
    elif reopened:
        cause = reopened
        reason = "extension_after_award"
    else:
        return None
    conflict = dict(award_event=award["initial_event"], signed_at=signed, reason=reason,
                    deadline_event=cause["id"], deadline_effective_at=cause["effective_at"],
                    deadline=cause["deadline"])
    if closing:
        conflict.update(closing_event=closing["id"], closing_at=closing["effective_at"])
    return conflict


def _lot(lot, window, events):
    award = None
    status = "unknown"
    warnings, rankings, audit, conflicts, archives = [], [], [], [], []
    history = []
    last_opening = max((e["effective_at"] for e in events if e["kind"] in
                        ("closing", "bid_opening")), default=None)
    for event in events:
        eid, kind = event["id"], event["kind"]
        history.append(eid)
        if "document" in event:
            proof = event["document"]["proof"]
            if proof != "receipt_only":
                code = "broken_evidence" if proof == "broken" else "restricted_access"
                audit.append(dict(event=eid, code=code, url=event["document"]["url"]))
                warnings.append(code)
        if kind in ("formal_award", "loa"):
            require(award is None, "Competing award on one lot")
            require(not last_opening or last_opening <= event["effective_at"],
                    "Award predates closing or opening")
            award = dict(award_id=key("award", lot["lot_id"], event["award_reference"]),
                         kind=kind, signed_at=event["effective_at"], initial_event=eid,
                         award_reference=event["award_reference"], current_event=eid,
                         current_at=event["effective_at"], published_at=event["published_at"],
                         amount=event.get("amount"), allocations=event.get("allocations"),
                         quantity=event.get("quantity"), revisions=[eid], annulled_by=None)
            status = "awarded"
        elif kind in ("amendment", "award_cancellation", "archive", "awardee_check"):
            _check_revision(event, award)
            require(not award["annulled_by"], "Award is annulled")
            if kind == "amendment":
                before, after = award["amount"], event["amount"]
                require(before and before["raw"] == event["previous_amount"]
                        and _value(before) != _value(after) and before["currency"] == after["currency"],
                        "Stale, unchanged or incompatible amount")
                award.update(amount=after, current_event=eid, current_at=event["effective_at"],
                             published_at=event["published_at"])
                award["revisions"].append(eid)
            elif kind == "award_cancellation":
                award["annulled_by"] = eid
                status = "award_cancelled"
            elif kind == "archive":
                source = next(e for e in events if e["id"] == event["predecessor"])
                prior = source["evidence"]["url"]
                url = event["evidence"]["url"]
                require(url != prior, "Archive requires a different location")
                archives.append(dict(event=eid, url=url, original=source["id"], original_url=prior))
            elif kind == "awardee_check":
                declared = [a["name"] for a in award["allocations"] or []]
                if sorted(declared) != sorted(event["names"]):
                    conflicts.append(dict(award_event=award["initial_event"], other_event=eid,
                                          original=declared, other=event["names"]))
                    warnings.append("awardee_conflict")
        elif kind == "provisional_ranking":
            rankings.append(dict(event=eid, label=event["notice"], status="provisional",
                                 names=event["ranking"]))
            if not award:
                status = kind
        elif kind == "pending" and not award:
            status = kind
        elif kind == "unknown":
            warnings.append("unknown_outcome")
        elif kind == "bid_opening" and status == "unknown":
            status = "opening"
    if award:
        timing = _window_conflict(window, events, award)
        if timing:
            conflicts.append(timing)
            warnings.append(timing["reason"])
    if award and (conflicts or lot["status"] == "withdrawn"
                  or window["status"] in ("cancelled", "withdrawn", "open", "conflict")):
        status = "conflict"
        warnings.append("adjudication_required")
    return dict(lot_id=lot["lot_id"], label=lot["label"], timeline=history, outcome=status,
                submission_status=window["status"], submission_timeline=window["timeline"],
                lifecycle="awarded" if status == "awarded" else
                "held" if status == "conflict" else window["status"],
                submission_invitation=False, rankings=rankings, award_history=award,
                current_award=deepcopy(award) if status == "awarded" else None,
                archives=archives, conflicts=conflicts, audit=audit,
                warnings=warnings, review_required=bool(warnings) or window["review_required"])


def _classify(panel):
    tree, lots, schedule = _base(panel)
    parent = tree["parent"]
    timeline = schedule["timeline"].copy()
    seen = {e["id"] for e in timeline}
    for capture in bounded(panel["results"], "results", 128):
        row = read(capture, parent, lots, panel["as_of"], panel["known_at"])
        require(row["id"] not in seen, "Duplicate event ID")
        require(row["effective_at"] >= schedule["timeline"][0]["effective_at"],
                "Result before invitation")
        row["lots"] = [row["lot"]]
        seen.add(row["id"])
        timeline.append(row)
    # Preserve C034 tie order, then put issuer rows at the same instant in ID order.
    timeline.sort(key=lambda e: (e["effective_at"], e["id"] if "lot_id" in e else ""))
    projected, index, warnings = {}, [], []
    for code, lot in lots.items():
        events = [e for e in timeline if code in e["lots"]]
        window = schedule["rounds"][0]["lots"][code]
        result = _lot(lot, window, events)
        projected[code] = result
        warnings.extend(dict(lot=code, code=warning) for warning in result["warnings"])
        if result["current_award"]:
            current = result["current_award"]
            index.append(dict(lot=code, lot_id=lot["lot_id"], award_id=current["award_id"],
                              event=current["current_event"]))
    return dict(scope=parent["scope"], issuer=parent["profile"], as_of=panel["as_of"],
                known_at=panel["known_at"], timeline=timeline, lots=projected,
                lot_evidence=tree["evidence"], lot_histories={k: v["history"] for k, v in lots.items()},
                submission_history=schedule, results_index=index, current_award_count=len(index),
                opportunities_index=[],
                warnings=warnings, invitation_warnings=tree["warnings"],
                review_required=bool(warnings or tree["warnings"] or schedule["review_required"]),
                fetch_allowed=False, download_allowed=False, mirror_allowed=False,
                publication_allowed=False)


def classify_outcome(source_event):
    """Replay a complete, reviewed issuer panel and return a detached private view."""
    try:
        fields(source_event, "invitation actions results as_of known_at")
        frozen = encode(source_event).encode()
        require(len(frozen) <= MAX_INPUT, "Panel too large")
        return _classify(json.loads(frozen))
    except (TypeError, KeyError, RecursionError, OverflowError, AttributeError) as exc:
        raise ValueError("Malformed result panel") from exc
