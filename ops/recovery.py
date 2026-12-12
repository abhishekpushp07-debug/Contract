"""Project an incident's recovery record. No action is performed here."""

from .validation import array, clock, fields, flag, key, require


# Each step has a matching verification procedure in the operator guide.
PROCEDURES = {
    "network": ("repair_connection", "replay_window", "verify"),
    "parse": ("repair_mapping", "replay_window", "verify"),
    "rights": ("review_complaint", "verify"),
    "freshness": ("check_schedule", "replay_window", "verify"),
}


def retained(evidence, now):
    fields(evidence, "citation summary expires_at reference")
    expires = clock(evidence["expires_at"])
    reference = key(evidence["reference"])
    return dict(citation=key(evidence["citation"]), summary=key(evidence["summary"]),
                expires_at=evidence["expires_at"], reference=reference if now < expires else None)


def recovery(case, notes, sources, now):
    """Only explicit, ordered checks can close a reported issue."""
    fields(notes, optional="urgent due_at retries evidence actions missing_files")
    category = case["category"]
    technical = category != "rights"
    urgency = "urgent" if flag(notes.get("urgent", False)) else "normal"
    if "due_at" in notes and clock(notes["due_at"]).date() == now.date():
        urgency = "emergency"

    timeline = [dict(event="opened", at=case["observations"][0]["at"])]
    steps = PROCEDURES[category]
    actions = notes.get("actions", {})
    fields(actions, optional="acknowledged " + " ".join(steps))
    if "acknowledged" in actions:
        timeline.append(dict(event="acknowledged", at=actions["acknowledged"]))
    done = [step for step in steps if step in actions]
    require(tuple(done) == steps[:len(done)], "Recovery actions must follow the checklist")
    timeline.extend(dict(event=step, at=actions[step]) for step in done)
    times = [clock(row["at"]) for row in timeline]
    require(times == sorted(times) and times[-1] <= now, "Out-of-order incident actions")

    pending = list(steps[len(done):])
    document = case["channel"] == "document" and technical
    missing = None
    if "missing_files" in notes:
        require(document, "Unexpected file inventory")
        missing = [key(item) for item in array(notes["missing_files"])]
        require(len(set(missing)) == len(missing), "Duplicate missing file")
    if document and missing != []:
        pending.append("reconcile_files")
    if done:
        require(clock(actions[done[0]]) >= clock(case["observations"][-1]["at"]),
                "A later failure needs a new recovery or incident")
    if technical and "verify" in actions:
        # Polls from another channel, source, or after verification cannot validate recovery.
        last_failure = clock(case["observations"][-1]["at"])
        if not all(any(last_failure < tick and clock(actions["replay_window"]) <= tick <= times[-1]
                       for tick in source["successes"][case["channel"]]) for source in sources):
            pending.append("confirm_poll")
    if not case["owner"]:
        pending.append("assign_owner")
    if not pending:
        status = "restored"
        timeline.append(dict(event="restored", at=actions["verify"]))
    else:
        status = "conditional" if "verify" in actions else "open"

    blocked = not technical or any(source["retrieval"] != "allowed" for source in sources)
    attempts = []
    for request in array(notes.get("retries", [])):
        fields(request, "id responder")
        attempts.append(dict(id=key(request["id"]), responder=key(request["responder"])))
    require(len({row["id"] for row in attempts}) == len(attempts), "Duplicate request ID")
    assignments = []
    if attempts and not blocked and case["owner"] and status != "restored":
        assignments.append(dict(owner=case["owner"], requests=[row["id"] for row in attempts]))

    alerts = []
    if status != "restored":
        for source in sources:
            until = source["channels"][case["channel"]]["suppressed_until"]
            if not (technical and until) and source["roles"]["on_call"]:
                alerts.append(dict(source=source["id"], recipient=source["roles"]["on_call"]))
    return dict(urgency=urgency, alerts=alerts, status=status, pending=pending, missing_files=missing,
                timeline=timeline, retrieval_blocked=blocked, requests=attempts, retries=assignments,
                evidence=retained(notes["evidence"], now) if "evidence" in notes else None)
