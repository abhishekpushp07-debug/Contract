"""Fold a frozen, reviewed field history with verifiable restart boundaries."""
from collections import Counter
from datetime import date, datetime
from hashlib import sha256
import json
import re

from identity.model import encode, key, MAX_INPUT
from policy.model import fields, require, rows
from validators.metadata import utc


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def _token(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,159}", value)
            and "://" not in value, "Invalid scope or identifier")


def _value(value):
    if isinstance(value, dict):
        require(1 <= len(value) <= 16, "Invalid field structure")
        for name, item in value.items():
            _token(name)
            require(not isinstance(item, dict), "Nested field")
            _value(item)
    elif value is not None:
        require(isinstance(value, str) and 0 < len(value) <= 2048 and value.isprintable()
                and value == value.strip(), "Expected verbatim text or null")


def _effective(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return date.fromisoformat(value)
    return utc(value).date()


def _check(row):
    fields(row, "id position notice lot field before after effective_at observed_at evidence_sha256",
           "previous linked body")
    for name in ("id", "notice", "lot", "field"):
        _token(row[name])
    if "previous" in row:
        _token(row["previous"])
        require(row["id"] != row["previous"], "Self reference")
    require(type(row.get("linked", True)) is bool, "Expected reviewed association")
    require(type(row["position"]) is int and 1 <= row["position"] <= 2**31-1,
            "Invalid source position")
    _effective(row["effective_at"])
    utc(row["observed_at"])
    checksum = row["evidence_sha256"]
    require(isinstance(checksum, str) and re.fullmatch("[0-9a-f]{64}", checksum),
            "Expected source digest")
    if "body" in row:
        require(isinstance(row["body"], str) and 0 < len(row["body"].encode()) <= 65536
                and sha256(row["body"].encode()).hexdigest() == checksum, "Changed evidence")
    for name in ("before", "after"):
        _value(row[name])
    require(row["before"] != row["after"], "No change")


def _freeze(stream):
    fields(stream, "tenant source events", "watches as_of known_at")
    for name in ("tenant", "source"):
        _token(stream[name])
    records = rows(stream["events"], "events")
    require(1 <= len(records) <= 2048, "Invalid event count")
    identities, positions = {}, {}
    for event in records:
        _check(event)
        require(identities.setdefault(event["id"], event) == event, "Conflicting event ID")
        require(positions.setdefault(event["position"], event) == event, "Conflicting source position")
    ordered = sorted(identities.values(), key=lambda r: (r["effective_at"], r["position"]))
    require(len({len(r["effective_at"]) for r in ordered}) == 1, "Mixed effect precision")
    watches = rows(stream.get("watches", []), "watches")
    require(len(watches) <= 128, "Too many watches")
    subscriptions = {}
    for watch in watches:
        fields(watch, "id notice", "lot field")
        for v in watch.values():
            _token(v)
        require(subscriptions.setdefault(watch["id"], watch) == watch, "Conflicting watch scope")
    cutoff, known = stream.get("as_of"), stream.get("known_at")
    if "as_of" in stream:
        _effective(cutoff)
        require(len(cutoff) == len(ordered[0]["effective_at"]), "Mismatched clock precision")
        if "known_at" not in stream:
            require(len(cutoff) == 20, "Day-only view requires a knowledge clock")
            known = cutoff
    if "known_at" in stream:
        utc(known)
    visible = [e for e in ordered if (not cutoff or e["effective_at"] <= cutoff)
               and (not known or e["observed_at"] <= known)]
    return ordered, visible, [subscriptions[k] for k in sorted(subscriptions)]


def _slot(event):
    return event["notice"], event["lot"], event["field"]


def _deadline(value):
    if value is None:
        return True
    if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T[0-9]{2}:[0-9]{2}(?::[0-9]{2})?Z?)?", value):
        return False
    try:
        datetime.fromisoformat(value)
        return True
    except ValueError:
        return False


# Normalize only for deciding transitions. The evidence, field keys, hashes
# and exact predecessor comparisons always use the caller's original text.
_STATUS = {
    "active": "active", "open": "active", "reopened": "reopened",
    "cancelled": "cancelled", "canceled": "cancelled", "closed": "closed",
    "withdrawn": "withdrawn", "awarded": "awarded",
}
_TERMINAL = {"cancelled", "closed", "withdrawn", "awarded"}


def _status_reason(row, previous):
    if row["field"] != "status":
        return "unresolved_status_field"
    before, after = row["before"], row["after"]
    if not isinstance(after, str) or (before is not None and not isinstance(before, str)):
        return "unresolved_status"
    old = _STATUS.get(before.casefold()) if before else None
    new = _STATUS.get(after.casefold())
    # A reviewed withdrawal can be the first field change for an older
    # invitation. Retain its descriptive labels as terminal evidence only.
    if (not previous and before and re.fullmatch(r"(?:invitation|notice) [a-z ]+", before.casefold())
            and re.fullmatch(r"withdrawn by [a-z]+", after.casefold())):
        return None
    if new is None or (before is not None and old is None) or old == new:
        return "unresolved_status"
    if new == "reopened":
        if old not in {"cancelled", "closed"} or previous is None or row.get("previous") != previous["id"]:
            return "missing_reopening_lineage"
    elif old in _TERMINAL:
        if new == "active":
            return "missing_reopening_lineage"
        if not (old == "closed" and new == "awarded"):
            return "unresolved_status"
    return None


def _reason(row, previous, conflict, blocked):
    if not row.get("linked", True):
        return "unlinked"
    if conflict:
        return "equal_time_conflict"
    if blocked:
        return "unresolved_predecessor"
    if "previous" in row and (not previous or previous["id"] != row["previous"]):
        return "missing_predecessor"
    if previous and previous["after"] != row["before"]:
        return "before_mismatch"
    if row["field"] == "deadline" and not all(_deadline(row[k]) for k in ("before", "after")):
        return "unresolved_deadline"
    if row["field"].casefold() == "status":
        return _status_reason(row, previous)
    return None


def _match(event, subscription):
    return all(subscription.get(k, event[k]) == event[k] for k in ("notice", "lot", "field"))


def _fold(scope, ordered, end, watches, eligibility):
    # A chunk boundary must never pick a temporary winner in a known tie.
    ties = Counter((_slot(e), e["effective_at"]) for e in ordered if e.get("linked", True))
    latest, blocked, timeline, matches, unresolved = {}, set(), [], [], []
    for cursor, event in enumerate(ordered[:end], 1):
        slot = _slot(event)
        old = latest.get(slot)
        tie = ties[slot, event["effective_at"]] > 1
        reason = _reason(event, old, tie, slot in blocked)
        event_hash = digest(event)
        event_id = key("event", scope, event_hash)
        prior = old["revision_id"] if old else None
        revision = None if reason else key("revision", event_id, prior)
        delta = (utc(event["observed_at"]).date() - _effective(event["effective_at"])).days
        record = {k: v for k, v in event.items() if k != "body"}
        record.update(cursor=cursor, event_id=event_id, revision_id=revision, predecessor=prior,
                      event_sha256=event_hash, unresolved=reason, discovery_days=delta,
                      before_sha256=digest([scope, slot, event["before"]]),
                      after_sha256=digest([scope, slot, event["after"]]))
        timeline.append(record)
        if reason:
            unresolved.append(dict(id=event["id"], reason=reason))
            if reason != "unlinked":
                blocked.add(slot)
            continue
        latest[slot] = record
        recipients = [w["id"] for w in watches if _match(record, w)]
        recipients.extend(eligibility.get(event["id"], []))
        require(len(matches) + len(recipients) <= 4096, "Too many matches")
        for recipient in recipients:
            matches.append(dict(cursor=cursor, event_id=event_id, watch=recipient,
                                intent_id=key("intent", event_id, recipient), suppressed=True))
    state = {}
    for slot, r in sorted(latest.items()):
        if slot not in blocked:
            notice, lot, field = slot
            state.setdefault(notice, {}).setdefault(lot, {})[field] = r["after"]
    return timeline, matches, unresolved, state


def _token_at(corpus, timeline, matches, end):
    prefix = dict(corpus_sha256=corpus, cursor=end,
                  events_sha256=digest(timeline[:end]),
                  matches_sha256=digest([m for m in matches if m["cursor"] <= end]))
    return dict(prefix, checkpoint_sha256=digest(prefix))


def _run(stream, checkpoint):
    raw = encode(stream).encode()
    require(len(raw) <= MAX_INPUT, "Stream too large")
    data = json.loads(raw)
    require(data == stream, "Use JSON types and string keys")
    upstream, eligibility = None, {}
    if isinstance(data, dict) and "reader" in data:
        from .readers import read
        data, upstream, eligibility = read(data)
    ordered, visible, watches = _freeze(data)
    scope = dict(tenant=data["tenant"], source=data["source"])
    corpus = digest(dict(stream=dict(data, events=ordered, watches=watches),
                         upstream=upstream, eligibility=eligibility, schema=1))
    start, end = 0, len(visible)
    if checkpoint is not None:
        require(isinstance(checkpoint, dict), "Invalid checkpoint")
        if set(checkpoint) == {"through"}:
            end = checkpoint["through"]
        else:
            fields(checkpoint, "corpus_sha256 cursor events_sha256 matches_sha256 checkpoint_sha256")
            start = checkpoint["cursor"]
        require(type(end) is int and type(start) is int and 0 <= start <= end <= len(visible),
                "Invalid checkpoint range")
    timeline, matches, unresolved, state = _fold(scope, visible, end, watches, eligibility)
    if checkpoint is not None and "cursor" in checkpoint:
        require(checkpoint == _token_at(corpus, timeline, matches, start),
                "Checkpoint does not match the frozen history")
    gaps = []
    prev = 0
    for p in sorted(r["position"] for r in ordered):
        if p != prev + 1:
            gaps.append([prev + 1, p-1])
        prev = p
    require(raw == encode(stream).encode(), "Stream changed during replay")
    return dict(scope=scope, corpus_sha256=corpus, input_sha256=sha256(raw).hexdigest(),
                checkpoint=_token_at(corpus, timeline, matches, end),
                timeline=timeline, matches=matches, state=state, unresolved=unresolved,
                gaps=gaps, deferred=len(ordered)-len(visible), remaining=len(visible)-end,
                duplicates=len(data["events"])-len(ordered), upstream=upstream,
                new_events=[row["event_id"] for row in timeline[start:]],
                new_matches=[m["intent_id"] for m in matches if m["cursor"] > start],
                review_required=bool(gaps or unresolved or (upstream and upstream["review_required"])),
                access="private", dispatch="suppressed", external_sends=0, send_allowed=False, fetch_allowed=False,
                download_allowed=False, publication_allowed=False, publisher_authenticated=False,
                coverage_certified=False)


def replay(stream, checkpoint=None):
    """Reconstruct history and return only unseen IDs in new_events and new_matches."""
    try:
        return _run(stream, checkpoint)
    except (KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError) as exc:
        raise ValueError("Malformed replay input") from exc


def validate(stream, checkpoint, decision):
    """Check an entire saved decision, including prior and suffix identities."""
    require(encode(decision) == encode(replay(stream, checkpoint)), "Replay decision drift")
    return True
