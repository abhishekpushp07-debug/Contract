"""Project issuer declarations, time-derived windows and disputed claims per lot."""
from policy.model import require

from .model import bind
from .window import effective_key, project_window


_NATIVE = {"tender under review": "under_review", "open": "open", "closed": "closed",
           "cancelled": "cancelled", "withdrawn": "withdrawn", "awarded": "award_claim"}
_TERMINAL = {"cancelled", "withdrawn", "awarded"}


def _state(event):
    kind = event["kind"]
    if kind == "status":
        return _NATIVE.get(" ".join(event["native_state"].casefold().split()), "unknown")
    if kind in ("award", "award_correction"):
        return "awarded"
    if kind == "closing":
        return "closed"
    return kind


def _cite(event):
    return {k: event[k] for k in ("id", "source_id", "tenant", "effective_at", "evidence")}


def _schedule(events, panel):
    keys = ("id", "effective_at", "observed_at", "processed_at", "deadline", "evidence",
            "predecessor", "previous_deadline")
    revisions = []
    for event in events:
        if "deadline" in event:
            item = {k: event[k] for k in keys if k in event}
            if event["kind"] == "retender":
                del item["predecessor"]  # This is the first deadline of a new tender.
            revisions.append(item)
    return project_window(revisions, as_of=panel["as_of"], known_at=panel["known_at"],
                          clock=panel["clock"])


def _awards(events):
    award = None
    for event in events:
        if event["kind"] == "award":
            require(award is None, "Conflicting award notices")
            award = event
        elif event["kind"] == "award_correction":
            require(award and award["id"] == event["predecessor"]
                    and award["amount"] == event["previous_amount"], "Incorrect award predecessor")
            award = event
    return award


def _decide(events, schedule, clock):
    """Return state, basis and the precise set of supporting timeline rows."""
    issuer = [e for e in events if e["role"] == "issuer"]
    terminal = [e for e in issuer if _state(e) in _TERMINAL]
    claims = [e for e in events if _state(e) == "award_claim"]
    if terminal:
        final = terminal[-1]
        if (len({_state(e) for e in terminal}) > 1
                or (claims and _state(final) != "awarded")):
            return "conflict", "held", terminal + claims
        first_terminal = effective_key(terminal[0], clock)
        contrary = [e for e in issuer if effective_key(e, clock) >= first_terminal
                    and (_state(e) == "open" or e["kind"] == "extension")]
        if contrary:
            return "conflict", "held", [final, *contrary]
        return _state(final), "declared", [final]
    if claims:
        return "unknown", "unsupported_award", claims
    # An actual closing is a separate issuer action. A portal label is
    # replaceable by a later label for this same issuer, tender and lot.
    closing = [e for e in issuer if e["kind"] == "closing"]
    if closing:
        return "closed", "declared", closing[-1:]
    current = next((e for e in issuer if e["id"] == schedule["event_id"]), None)
    labels = [e for e in issuer if e["kind"] == "status"
              and (not current or effective_key(e, clock) >= effective_key(current, clock))]
    if labels:
        label = labels[-1]
        latest_time = effective_key(label, clock)
        tied = [e for e in labels if effective_key(e, clock) == latest_time]
        if len({_state(e) for e in tied}) > 1:
            return "conflict", "held", tied
        mapped = _state(label)
        if mapped == "unknown":
            return "unknown", "unmapped", [label]
        if mapped != "open" or schedule["status"] != "elapsed":
            return mapped, "declared", [label]
    if current:
        return schedule["status"], "inferred", [current]
    notices = [e for e in issuer if e["kind"] in ("published", "retender")]
    if notices:
        return "published", "declared", notices
    return "unknown", "no_declaration", []


def _lot(events, panel):
    publications = [e for e in events if e["kind"] in ("published", "retender")]
    require(len(publications) <= 1, "Repeated invitation in one round")
    replaced = [e["supersedes"] for e in events if "supersedes" in e]
    require(len(set(replaced)) == len(replaced), "Competing supersessions")
    schedule = _schedule(events, panel)
    award = _awards(events)
    clock = panel["clock"]
    status, origin, support = _decide(events, schedule, clock)
    reasons = []
    if status in ("unknown", "conflict"):
        reasons.append(origin)
    if any(_state(e) == "award_claim" for e in events) and not award:
        reasons.append("unverified_award")
    if any(_state(e) == "unknown" for e in events):
        reasons.append("unknown_native_state")
    discrepancies = []
    latest_by_source = {}
    for event in events:
        if event["kind"] == "status":
            latest_by_source[event["evidence"]["source_key"]] = event
    last_support = max((effective_key(e, clock) for e in support), default=None)
    for label in latest_by_source.values():
        if (support and _state(label) != status and label not in support
                and (label["role"] == "mirror" or effective_key(label, clock) >= last_support)):
            discrepancies.append(dict(status=status, supporting=_cite(support[0]),
                                      other_status=_state(label), other=_cite(label)))
    if discrepancies:
        reasons.append("status_discrepancy")
    confirmed = None
    if status == "awarded" and award:
        confirmed = dict(amount=award["amount"], signed_award=award["signed_award"],
                         source=_cite(award))
    return dict(status=status, origin=origin, deadline=schedule["deadline"],
                reopened=status == "open" and schedule["reopened"],
                deadline_chain=schedule["chain"], award=confirmed,
                award_state="confirmed" if confirmed else "unknown",
                explanation=[_cite(e) for e in support],
                timeline=[e["id"] for e in events],
                discrepancies=discrepancies, warnings=reasons, review_required=bool(reasons))


def project(panel):
    """Replay one scoped invitation and its rounds using the supplied clocks."""
    timeline, observations, warnings = bind(panel)
    by_tender = {}
    for event in timeline:
        by_tender.setdefault(event["tender_id"], []).append(event)
    rounds = []
    for tender, events in by_tender.items():
        lots = {}
        for lot in sorted(panel["lots"]):
            relevant = [e for e in events if lot in e["lots"]]
            lots[lot] = _lot(relevant, panel)
        rounds.append(dict(tender_id=tender, round=events[0]["round"], lots=lots))
    if not timeline:
        warnings.append(dict(code="no_effective_evidence"))
    return dict(clock=panel["clock"], as_of=panel["as_of"], known_at=panel["known_at"],
                observations=observations, timeline=timeline, rounds=rounds, warnings=warnings,
                review_required=bool(warnings) or any(lot["review_required"]
                    for row in rounds for lot in row["lots"].values()),
                fetch_allowed=False, publication_allowed=False)
