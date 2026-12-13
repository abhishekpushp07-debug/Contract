"""Use reviewed upstream panels to derive scoped replay streams."""
from identity.model import key
from policy.model import fields, require, rows
from .engine import digest


def _stream(scope, events):
    for i, event in enumerate(events, 1):
        event.update(position=i)
    return dict(tenant=scope["tenant"], source=scope["source_key"], events=events)


def _history(requests):
    from revisions import Ledger

    require(1 <= len(rows(requests, "requests")) <= 64, "Invalid publication count")
    scope = requests[0]["scope"]
    with Ledger() as ledger:
        for request in requests:
            require(request["scope"] == scope, "Separate unrelated revision histories")
            ledger.publish(request)
        history = ledger.timeline(scope)
        audit = ledger.audit(scope)
    events, eligible = [], {}
    before = None
    for r in history:
        events.append(dict(id=r["event_id"], notice=scope["tender_id"], lot=scope["lot"],
                           field="revision", before=before, after=r["chain"],
                           effective_at=r["effective_on"], observed_at=r["first_seen"],
                           evidence_sha256=r["request_sha256"]))
        before = r["chain"]
        eligible[r["event_id"]] = sorted(key("watch", owner) for owner in r["eligible"])
    require(not audit["notifications_sent"] and len(audit["unresolved"]) == sum(map(len, eligible.values())),
            "Unexpected delivery or missing watch")
    facts = dict(material=[r["material"] for r in history], pending=len(audit["unresolved"]),
                 warnings=[w for r in history for w in r["warnings"]])
    return _stream(scope, events), facts, eligible


def _documents(panel):
    import diffing

    fields(panel, "comparison before_deadline after_deadline")
    report = diffing.replay(panel["comparison"])
    scope = report["scope"]
    require(panel["before_deadline"] == panel["after_deadline"]
            and isinstance(panel["after_deadline"], str) and 0 < len(panel["after_deadline"]) <= 64,
            "Review deadline changes separately")
    event = dict(id=key("document", report["old_hash"], report["new_hash"]),
                 notice=scope["tender_id"], lot=scope["lot"], field="document",
                 before=report["old_hash"], after=report["new_hash"],
                 effective_at=scope["as_of"], observed_at=scope["as_of"], evidence_sha256=digest(report))
    facts = dict(clock="comparison_as_of", deadline_readings=[panel["before_deadline"], panel["after_deadline"]],
                 counts=report["counts"], warnings=report["warnings"], review=report["review"])
    return _stream(scope, [event]), facts, {}


def _lineage(panel):
    import retenders

    report = retenders.link_successor(panel)
    events, history = [], []
    scope = report["records"][report["current"]]["profile"]
    for edge in report["edges"]:
        require(edge["status"] == "verified", "Require verified lineage")
        prior, current = [report["records"][edge[k]] for k in ("predecessor", "successor")]
        for record in (prior, current):
            require(all(record["profile"][k] == scope[k] for k in ("tenant", "source_key")),
                    "Lineage crosses issuer scope")
        old = prior["lots"][edge["old_lot"]]
        new = current["lots"][edge["new_lot"]]
        events.append(dict(id=edge["id"], notice=current["tender_id"], lot=edge["new_lot"],
                           field="predecessor/" + old["lot_id"], before=None, after=prior["tender_id"],
                           effective_at=edge["available_at"], observed_at=edge["available_at"],
                           evidence_sha256=edge["citation"]["evidence"]["sha256"]))
        history.append(dict(old=old["status"], new=new["status"], edge=edge["id"]))
    return _stream(scope, events), dict(clock="available_at", lineage=history,
                                        warnings=report["warnings"], review=report["review_queue"]), {}


def _minutes(panel):
    import clarifications

    report = clarifications.parse_minutes(panel)
    scope = report["scope"]
    require(not report["applied_changes"] and not report["alerts"], "Minutes changed terms")
    events = []
    for r in report["revisions"]:
        evidence = r["evidence"]
        events.append(dict(id=evidence["order_id"], notice=scope["tender_id"], lot="register",
                           field="minutes/" + evidence["native"], before=None, after=r["sha256"],
                           effective_at=evidence["issued_on"], observed_at=evidence["observed_at"],
                           evidence_sha256=evidence["body_sha256"]))
    return _stream(scope, events), dict(applied_changes=report["applied_changes"],
                                        current=report["current_sha256"], warnings=report["warnings"]), {}


def _statuses(panel):
    import timeline

    fields(panel, "events as_of")
    result = timeline.project(**panel)
    events, states = [], {}
    for lot, record in sorted(result["lots"].items()):
        old = None
        for row in record["history"]:
            if row["status"] == old:
                continue
            events.append(dict(id=key("transition", lot, row), notice=result["scope"]["tender_id"],
                               lot=lot, field="projected_status", before=old, after=row["status"],
                               effective_at=row["at"], observed_at=result["known_at"],
                               evidence_sha256=digest([result["invitation_sha256"], row, result["timeline"]])))
            old = row["status"]
        states[lot] = record["status"]
    facts = dict(clock="projected_at_knowledge_cutoff", policy=result["policy"], states=states,
                 conflicts=result["conflict_queue"], warnings=result["source_warnings"],
                 review=result["review_required"])
    return _stream(result["issuer"], events), facts, {}


READERS = {"revisions": _history, "diffing": _documents, "retenders": _lineage,
           "clarifications": _minutes, "timeline": _statuses}


def read(data):
    fields(data, "reader panel")
    name, panel = data["reader"], data["panel"]
    require(name in READERS, "Unsupported reader")
    stream, report, eligible = READERS[name](panel)
    report.update(reader=name, panel_sha256=digest(panel),
                  review_required=bool(report["warnings"] or report.get("review")))
    return stream, report, eligible
