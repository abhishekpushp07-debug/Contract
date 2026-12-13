"""Independent example facts, one specific corrupted decision, and serialized replay."""
from copy import deepcopy
import json

from budget.model import digest
from identity.model import encode
from policy.model import require
from .fixtures import PHONE, fixture
from .minutes import parse_minutes, validate


def _facts(n, decision):
    first = decision["revisions"][0]
    rows, event = first["questions"], first["event"]
    q = rows[0] if rows else None
    if n == 1:
        return [event["heading"], event["kind"]], ["Pre-bid conference", "pre_bid"]
    if n == 2:
        return [event["previous_date"], event["meeting_date"], event["bid_close"]], [
            "2026-08-05", "2026-08-07", None]
    if n == 3:
        return event["attendance"], dict(activity="site_visit", required=True)
    if n == 4:
        return event["venue"], "online"
    if n == 5:
        return [first["linked_meeting"], event["meeting"], event["kind"]], ["M4", "M4", "pre_bid"]
    if n == 6:
        return [[x["id"], x["answer"]] for x in rows], [
            ["Q10", "not agreed"], ["Q10(a)", "as per existing bid"]]
    if n == 7:
        return [[x["id"], [r["row"] for r in x["fragments"]], x["answer"]] for x in rows], [
            ["Q6", [4, 5], "Use the existing seal.\nInclude the date."], ["Q7", [6], "not agreed"]]
    if n == 8:
        return [q["answer"], q["status"], q["accepted_lot"], decision["alerts"]], [
            "as per existing bid", "unchanged", None, []]
    if n == 9:
        return [q["status"], q["accepted_lot"], sorted(decision["scope"]["lots"])], [
            "accepted", "B", ["A", "B"]]
    if n == 10:
        return [q["answer"], q["status"], q["accepted_lot"]], ["not agreed", "declined", None]
    if n == 11:
        return [q["status"], q["corrigendum"]["target"], q["accepted_lot"]], ["deferred", "C4", None]
    if n == 12:
        return [first["evidence"]["native"], q["corrigendum"]], [
            "C6", dict(target="C7", relation="reference", verified=False)]
    if n == 13:
        link = q["clause"]
        passage, = [s for s in decision["terms"]["passages"] if s["id"] == link["section_id"]]
        return [link["number"], passage["raw"], link["pages"]], [
            "3.1(ii)", "3.1(ii) Submit the works certificate.", [1]]
    if n == 14:
        return q["answer"], "Use Form A.\nSign twice.\nSeal the envelope."
    if n == 15:
        return [q["id"], [f["page"] for f in q["fragments"]], q["answer"], first["unpaired"]], [
            "Q4", [2, 3], "Supply samples.\nMark the size.", []]
    if n == 16:
        return [q["lot"], sorted(decision["scope"]["lots"])], ["B", ["A", "B"]]
    if n == 17:
        return first["attachments"], [
            dict(item=1, role="supplementary_drawing", label="Drawing D2", url="https://board.example/east/D2.pdf")]
    if n == 18:
        later = decision["revisions"][1]
        delta, = decision["comparisons"]
        observed = dict(kind=delta["kind"], same_url=delta["same_url"] and first["url"] == later["url"],
                        changed=delta["before"] != delta["after"],
                        bound=delta["before"] == first["sha256"] and delta["after"] == later["sha256"],
                        current=decision["current_sha256"])
        return observed, dict(kind="new_minutes_revision", same_url=True, changed=True, bound=True, current=None)
    if n == 19:
        change, = decision["comparisons"][0]["changes"]
        return [change["id"], change["before"], change["after"]], ["Q12", "no", "yes"]
    if n == 20:
        return [event["query_close"], event["bid_close"]], ["2026-05-02", "2026-05-06"]
    if n == 21:
        return [first["private_contacts_omitted"], PHONE in encode(decision), len(decision["alerts"])], [
            True, False, 1]
    if n == 22:
        return [q["fragments"], first["url"]], [
            [dict(page=5, row=3, raw="not agreed")], "https://board.example/east/meeting.json"]
    if n == 23:
        return [first["audit"]["review"], [x["answer"] for x in rows], first["unpaired"]], [
            ["Q11", "Q12"], [None, None], [dict(page=1, row=3, candidates=["Q11", "Q12"],
                                               answer="accepted for lot B")]]
    if n == 24:
        return [[a["kind"], a["lot"], a["question"], a["sent"]] for a in decision["alerts"]], [
            ["material_clarification", "1", "Q2", False]]
    if n == 25:
        later = decision["revisions"][1]
        link = later["supersedes"]
        return dict(before=q["answer"], after=later["questions"][0]["answer"],
                    forward=first["superseded_by"] == later["sha256"], back=link["sha256"] == first["sha256"],
                    signed=link["signed"], review=link["signature_review"],
                    current=decision["current_sha256"] == later["sha256"]), dict(
                        before="not agreed", after="accepted for lot B", forward=True, back=True,
                        signed=True, review="signed-record-28", current=True)
    return first["audit"], dict(queries=9, replies=8, unanswered=["Q9"], review=[])


def _alter(n, decision):
    first = decision["revisions"][0]
    event, rows = first["event"], first["questions"]
    q = rows[0] if rows else None
    if n == 1:
        event["kind"] = "technical_opening"
    elif n == 2:
        event.update(meeting_date=None, bid_close="2026-08-07")
    elif n == 3:
        event["attendance"]["activity"] = "all_bidders_meeting"
    elif n == 4:
        event["venue"] = "Board office, 12 Harbour Lane"
    elif n == 5:
        first["linked_meeting"] = None
        event["kind"] = "new_tender_event"
    elif n == 6:
        rows[0] = dict(rows.pop(), id=10)
    elif n == 7:
        rows[1]["fragments"].insert(0, q["fragments"].pop())
    elif n == 8:
        q.update(status="accepted", accepted_lot="B", answer="accepted relaxation")
    elif n == 9:
        q["accepted_lot"] = "all_lots"
    elif n == 10:
        q.update(status="accepted", accepted_lot="A")
    elif n == 11:
        q["status"] = "final_decision"
    elif n == 12:
        q["corrigendum"]["target"] = "C6"
    elif n == 13:
        q["clause"].update(number="3", section_id=decision["terms"]["passages"][0]["id"])
    elif n == 14:
        q["answer"] = q["answer"].splitlines()[0]
    elif n == 15:
        first["unpaired"].append(q["fragments"].pop())
    elif n == 16:
        q["lot"] = "whole_tender"
    elif n == 17:
        first["attachments"].clear()
    elif n == 18:
        change = decision["comparisons"][0]
        change["kind"] = "unchanged_document"
    elif n == 19:
        decision["comparisons"][0]["changes"].clear()
    elif n == 20:
        event["bid_close"] = event["query_close"]
    elif n == 21:
        decision["alerts"][0]["phone"] = PHONE
    elif n == 22:
        q["fragments"] = [dict(url=first["url"], raw=q["answer"])]
    elif n == 23:
        q.update(answer=first["unpaired"][0]["answer"], accepted_lot="B", status="accepted")
    elif n == 24:
        decision["alerts"].clear()
    elif n == 25:
        decision["revisions"].pop(0)
    else:
        first["audit"].update(replies=9, unanswered=[])


# Expected first divergence in the independent source validation.
_DEFECTS = (
    ("technical opening", "event.kind"), ("shifted bid close", "event.meeting_date"),
    ("compulsory meeting", "event.attendance.activity"), ("footer venue", "event.venue"),
    ("new tender", "event.kind"), ("numeric overwrite", "questions"),
    ("continuation moved to Q7", "questions.0.fragments"), ("rewritten as approved", "questions.0.answer"),
    ("all lots accepted", "questions.0.accepted_lot"), ("refusal approved", "questions.0.status"),
    ("premature final decision", "questions.0.status"), ("nearest order", "questions.0.corrigendum.target"),
    ("generic section", "questions.0.clause.section_id"), ("truncated answer", "questions.0.answer"),
    ("orphan continuation", "questions.0.fragments"), ("whole tender", "questions.0.lot"),
    ("lost drawing", "attachments"), ("unchanged document", "/comparisons.0.kind"),
    ("undifferentiated update", "/comparisons.0.changes"), ("swapped deadline", "event.bid_close"),
    ("contact in alert", "/alerts.0"), ("document only", "questions.0.fragments.0"),
    ("first candidate approved", "questions.0.answer"), ("dropped alert", "/alerts"),
    ("discarded original", "/revisions"), ("nine completed", "audit.replies"),
)


def prove(n):
    packet = fixture(n)
    serialized = encode(packet)
    decision = parse_minutes(packet)
    actual, expected = _facts(n, decision)
    require(encode(actual) == encode(expected) and not decision["applied_changes"], "Wrong observations")
    altered = deepcopy(decision)
    _alter(n, altered)
    reason, field = _DEFECTS[n-1]
    path = field[1:] if field.startswith("/") else "revisions.0." + field
    try:
        validate(packet, altered)
    except ValueError as error:
        require(str(error) == "Mismatch at decision." + path, "Unexpected rejection")
    else:
        raise AssertionError("Missed defect")
    saved = json.loads(serialized)
    require(encode(decision) == encode(parse_minutes(saved)), "Different saved interpretation")
    return dict(case=f"P067.{n:02}", pocket=f"C067.{n-int(n > 6):02}",
                fixture=saved, input_sha256=digest(saved), decision=decision, expected=expected,
                mutation_detected=reason + " at " + path, result="pass", replay="pass")
