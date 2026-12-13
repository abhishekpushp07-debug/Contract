"""Check a clean projection, a specific wrong interpretation and a fresh replay."""
from copy import deepcopy
from hashlib import sha256

from identity.model import encode
from policy.model import require

from .fixtures import fixture
from .oracle import EXPECTED, verify
from .projection import classify_outcome


def _mutate(n, report):
    lots = report["lots"]
    lot = lots["A" if n == 2 else "4" if n == 9 else "2"]
    current = lot["current_award"]
    events = report["timeline"]
    last = events[-1]
    if n == 1:
        current["kind"] = "provisional_ranking"
        return "instrument"
    if n == 2:
        current["kind"] = "letter_of_invitation"
        return "instrument"
    if n == 3:
        lot.update(outcome="awarded", current_award=dict(initial_event="opened"))
        return "state"
    if n == 4:
        lot.update(outcome="awarded", current_award=dict(initial_event="rank"))
        return "state"
    if n == 5:
        current["award_reference"] = report["scope"]["tender_id"]
        return "reference"
    if n == 6:
        current["signed_at"] = last["published_at"]
        return "award_date"
    if n == 7:
        current["amount"]["basis"] = "gross"
        return "basis"
    if n == 8:
        current["amount"].update(currency="INR", decimals=0, coefficient=1251, exponent=0,
                                 raw="INR 1251")
        return "currency"
    if n == 9:
        for other in lots.values():
            other.update(current_award=deepcopy(current), outcome="awarded")
        return "awarded"
    if n == 10:
        current["quantity"].update(allocated=100, partial=False)
        current["allocations"][0]["units"] = 100
        return "quantity"
    if n == 11:
        current["allocations"] = [dict(name="A", units=100)]
        return "recipients"
    if n == 12:
        lot["submission_status"] = "cancelled"
        return "submission"
    if n == 13:
        last["document"]["url"] = "https://ranking.example/blog/46"
        return "link"
    if n == 14:
        report["issuer"].update(buyer="bulletin", source_id="bulletin")
        return "buyer"
    if n == 15:
        lot["outcome"] = "pending"
        return "state"
    if n == 16:
        report["current_award_count"] += 1
        return "count"
    if n == 17:
        lot["rankings"][0]["status"] = "successful_bidder"
        return "display"
    if n == 18:
        events[:] = [event for event in events if event["id"] != "order"]
        return "retained"
    if n == 19:
        last["document"]["mirror_allowed"] = True
        return "mirror"
    if n == 20:
        mismatch = lot["conflicts"][0]
        if mismatch["original"][0] in mismatch["other"][0]:
            lot.update(outcome="awarded", current_award=lot["award_history"], conflicts=[],
                       review_required=False)
        return "outcome"
    if n == 21:
        report["opportunities_index"].append(dict(lot="2", status="active"))
        return "advertised"
    if n == 22:
        events[0] = deepcopy(last)
        return "declarations"
    if n == 23:
        lot["submission_invitation"] = True
        return "invitation"
    if n == 24:
        last["document"]["verified"] = True
        return "verified"
    if n == 25:
        events[-2:] = reversed(events[-2:])
        return "chronology"
    if n == 26:
        del last["published_at"], last["evidence"]["fetched_at"]
        last["timestamp"] = "today"
        return "published_at"
    raise ValueError("Unknown example")


def prove(n):
    panel = fixture(n)
    digest = sha256(encode(panel).encode()).hexdigest()
    report = classify_outcome(deepcopy(panel))
    verify(n, report)
    broken = deepcopy(report)
    reason = "Incorrect " + _mutate(n, broken)
    try:
        verify(n, broken)
    except ValueError as error:
        require(str(error) == reason, "Unexpected failure in negative control")
    else:
        raise AssertionError("Missed outcome mutation")
    replay = classify_outcome(deepcopy(panel))
    verify(n, replay)
    require(encode(report) == encode(replay), "Outcome replay drift")
    return dict(case=f"P068.{n:02}", pocket=f"C068.{n - (n > 3):02}", fixture=panel,
                input_sha256=digest, expected=deepcopy(EXPECTED[n]), decision=report,
                mutation_detected=reason, replay="pass", result="pass")
