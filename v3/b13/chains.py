"""B13 group 4 controls: second-call lineage, re-tender supersession, clarifications, milestone history and lot events."""
from v3.b13.common import Rejected, at, fold, ref


def link_second_call(call, notices):
    """B13.16 Link a later call only on its cited reference plus the same work ID and package; a title match never links."""
    rejected, linked = [], []
    for notice in sorted(notices, key=lambda n: (n["date"], n["id"])):
        if notice["date"] >= call["date"]:
            continue
        same_ref = ref(notice["reference"]) == ref(call["prior_reference"])
        same_title = fold(notice["title"]) == fold(call["title"])
        if same_ref:
            reasons = [r for r, ok in (("work-id-mismatch", notice["work_id"] == call["work_id"]),
                                       ("package-mismatch", notice["package"] == call["package"])) if not ok]
            if reasons:
                rejected.append({"id": notice["id"], "reasons": reasons})
            else:
                linked.append(notice["id"])
        elif same_title:
            rejected.append({"id": notice["id"], "reasons": ["title-only"]})
    if len(linked) > 1:
        raise Rejected("ambiguous-predecessor", call=call["id"], candidates=linked)
    return {"call": call["id"], "predecessor": linked[0] if linked else None,
            "state": "linked" if linked else "unlinked", "rejected": rejected}


def call_lineage(calls):
    """B13.17 Keep each call by issue date and reference; mark supersession only when the later call cites the earlier."""
    by_ref = {ref(c["reference"]): c for c in calls}
    out, links, review = {}, [], []
    for call in sorted(calls, key=lambda c: (c["issued"], c["id"])):
        out[call["id"]] = {"issued": call["issued"], "reference": call["reference"], "state": "active",
                           "replaced_by": None}
    for call in sorted(calls, key=lambda c: (c["issued"], c["id"])):
        cited = [by_ref[ref(c)] for c in call["cites"] if ref(c) in by_ref]
        for prior in cited:
            if prior["issued"] < call["issued"]:
                out[prior["id"]].update(state="superseded", replaced_by=call["id"])
                links.append({"from": prior["id"], "to": call["id"], "basis": "cites " + ref(prior["reference"])})
        for other in calls:
            if (other["issued"] < call["issued"] and other not in cited
                    and fold(other["title"]) in fold(call["title"])):
                review.append({"earlier": other["id"], "later": call["id"], "reason": "similar-title-no-reference"})
    return {"calls": out, "links": links, "review": review}


def apply_clarifications(terms, responses, clauses):
    """B13.18 Change a term only for a Yes corrigendum whose cited RFP clause governs that term; No responses change nothing."""
    current, updates, unchanged = dict(terms), [], []
    for row in sorted(responses, key=lambda r: r["q"]):
        change = row.get("change")
        governs = clauses.get(row["clause"])
        if fold(row["corrigendum"]) != "yes" or not change or governs != change["field"]:
            unchanged.append({"q": row["q"], "clause": row["clause"],
                              "reason": "corrigendum-no" if fold(row["corrigendum"]) != "yes" else
                              "no-change-stated" if not change else "clause-does-not-govern-field"})
            continue
        updates.append({"q": row["q"], "field": change["field"], "from": current[change["field"]],
                        "to": change["value"], "clause": row["clause"]})
        current[change["field"]] = change["value"]
    return {"terms": current, "updates": updates, "unchanged": unchanged,
            "deadline_extended": current["close"] != terms["close"]}


def milestone_history(versions):
    """B13.19 Build per-label revision histories for one bid; closing and opening are compared separately."""
    bids = {ref(v["bid_id"]) for v in versions}
    if len(bids) != 1:
        raise Rejected("mixed-bid-ids", bids=sorted(bids))
    numbers = [v["version"] for v in versions]
    if len(numbers) != len(set(numbers)):
        raise Rejected("duplicate-version", versions=numbers)
    history, current, changes = {}, {}, []
    for version in sorted(versions, key=lambda v: (v["published"], v["version"])):
        for label, value in sorted(version["milestones"].items()):
            at(value)
            if label in current and current[label] != value:
                changes.append({"label": label, "version": version["version"], "from": current[label], "to": value})
            if current.get(label) != value:
                history.setdefault(label, []).append({"version": version["version"],
                                                      "published": version["published"], "value": value})
            current[label] = value
    return {"bid_id": bids.pop(), "current": current, "history": history, "changes": changes}


def lot_states(events, as_of):
    """B13.20 Append dated revisions per tender and lot; a confirmed cancelled lot keeps its terms and gets no alert."""
    lots, seen = {}, set()
    for event in sorted(events, key=lambda e: (e["date"], e["seq"])):
        if event["seq"] in seen:
            continue
        seen.add(event["seq"])
        key = "%s#%s" % (event["tender"], event["lot"])
        lot = lots.setdefault(key, {"state": "open", "terms": {}, "revisions": [], "cancelled_on": None})
        if event["kind"] in ("published", "corrigendum"):
            lot["terms"] = dict(lot["terms"], **event["terms"])
            lot["revisions"].append({"seq": event["seq"], "date": event["date"], "kind": event["kind"],
                                     "terms": dict(event["terms"])})
        elif event["kind"] == "cancelled":
            lot["state"] = "cancelled" if event.get("confirmed") else "cancellation-unconfirmed"
            lot["cancelled_on"] = event["date"]
        elif event["kind"] == "result":
            lot["state"] = "result"
        else:
            raise Rejected("unknown-event", seq=event["seq"], kind=event["kind"])
    alerts, blocked, held = [], [], []
    for key in sorted(lots):
        lot = lots[key]
        live = at(lot["terms"]["close"]) > at(as_of)
        if lot["state"] == "cancelled":
            blocked.append(key)
        elif lot["state"] == "cancellation-unconfirmed":
            held.append(key)
        elif lot["state"] == "open" and live:
            alerts.append({"lot": key, "kind": "active", "close": lot["terms"]["close"]})
    return {"lots": lots, "alerts": alerts, "blocked": blocked, "held": held}


def no_correction_check(bid_id, terms, responses, clauses, published, as_of):
    """B13-4 A response that needs no correction adds no milestone version, no lot revision and no extension alert."""
    applied = apply_clarifications(terms, responses, clauses)
    base = {"bid_close": terms["close"], "bid_open": terms["opening"]}
    now = {"bid_close": applied["terms"]["close"], "bid_open": applied["terms"]["opening"]}
    versions = [{"version": 1, "published": published, "bid_id": bid_id, "milestones": base}]
    events = [{"seq": 1, "tender": bid_id, "lot": "1", "kind": "published", "date": published[:10],
               "terms": {"close": terms["close"]}}]
    if now != base:
        versions.append({"version": 2, "published": as_of, "bid_id": bid_id, "milestones": now})
        events.append({"seq": 2, "tender": bid_id, "lot": "1", "kind": "corrigendum", "date": as_of[:10],
                       "terms": {"close": now["bid_close"]}})
    history = milestone_history(versions)
    lots = lot_states(events, as_of)
    return {"applied": applied, "history": history, "lots": lots,
            "extension": any(c["label"] == "bid_close" for c in history["changes"])}
