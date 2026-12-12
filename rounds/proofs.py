"""Check source facts, a deliberately broken projection and a fresh replay."""
from copy import deepcopy
from hashlib import sha256

from identity.model import encode

from .fixtures import fixture
from .oracle import EXPECTED, verify
from .projection import _prepare, _project, trace


def _control(n, source, decision):
    if n > 3:
        action, wanted, altered = _lineage_control(n, source, decision)
    elif n == 3:
        prepared = _prepare(source)
        timeline = prepared[0]["timeline"]
        publication, withdrawal = timeline
        # Simulate a faulty reducer merging both records under the publication ID.
        timeline[:] = [dict(withdrawal, **publication)]
        altered = _project(prepared, source["as_of"], source["known_at"])
        action, wanted = "merged publication and withdrawal", "Missing independent withdrawal"
    else:
        altered = deepcopy(decision)
        primary, = [r for r in altered["rounds"] if r["register"]["parent"]["profile"]["buyer"] == "parks"]
        if n == 1:
            del primary["lots"]["02"]["status"]
            action, wanted = "removed one cancelled status", "Missing cancellation"
        else:
            del primary["lots"]["1"]["active"]
            action, wanted = "removed a sibling's active flag", "Missing active sibling"
    try:
        verify(n, altered)
    except (AssertionError, ValueError) as error:
        if str(error) != wanted:
            raise
        return action + " (" + wanted + ")"
    raise AssertionError("Negative control escaped")


def prove(n):
    source = fixture(n)
    frozen = encode(source)
    decision = trace(source)
    verify(n, decision)
    detected = _control(n, source, decision)
    replay = deepcopy(source)
    replay["invitations"].reverse()
    replay["orders"].reverse()
    replay.get("sightings", []).reverse()
    second = trace(replay)
    verify(n, second)
    if encode(decision) != encode(second) or encode(source) != frozen:
        raise AssertionError("Unstable replay")
    return dict(case=f"P036.{n:02}", pocket=f"C036.{n - int(n > 9):02}", fixture=source,
                input_sha256=sha256(frozen.encode()).hexdigest(), expected=EXPECTED[n],
                decision=decision, mutation_detected=detected, result="pass", replay="pass")


def _lineage_control(n, source, decision):
    if n in (4, 6, 14):
        prepared = _prepare(source)
        old, new = sorted(prepared, key=lambda r: r["timeline"][0]["effective_at"])
        if n == 14:
            new["register"]["documents"].extend(old["register"]["documents"])
            action, wanted = "combined old and fresh manifests", "Incorrect manifest"
        else:
            prepared = [dict(old, **new)]
            action = "merged both invitations into the latest record"
            wanted = "Incorrect rounds, separate" if n == 4 else "Incorrect references, distinct"
        return action, wanted, _project(prepared, source["as_of"], source["known_at"])
    report = deepcopy(decision)
    by_ref = {r["register"]["parent"]["scope"]["reference"]: r for r in report["rounds"]}
    old, new = by_ref["NIT-07"], by_ref.get("NIT 12")
    if n in (9, 11, 16, 20, 24, 25):
        row = by_ref["NIT 15"] if n == 25 else new
        del row["predecessor"]
        read = {9: "citation", 11: "closing date", 16: "BOQ label", 20: "partial scope",
                24: "two-way navigation", 25: "unrelated road"}[n]
        action, wanted = "dropped predecessor before reading " + read, "Missing predecessor binding"
    elif n == 5:
        del new["reference"]["source"]
        action, wanted = "detached new reference evidence", "Incorrect cited"
    elif n == 7:
        new["candidate"]["wording"] = "Second retender"
        action, wanted = "normalized printed wording", "Incorrect wording"
    elif n == 8:
        del new["tender_id"]
        action, wanted = "removed canonical identity", "Incorrect canonical"
    elif n == 10:
        del old["replacements"]
        action, wanted = "removed forward navigation", "Incorrect next, forward"
    elif n == 12:
        del new["authority"]
        action, wanted = "removed supported authority", "Incorrect buyer, supported"
    elif n == 13:
        del new["register"]["lots"][0]["specification"]
        action, wanted = "removed narrowed road length", "Incorrect current"
    elif n == 15:
        del old["manifest"][0]["current"]
        action, wanted = "removed historical file disposition", "Incorrect previous_current"
    elif n == 17:
        del old["timeline"][1]["observations"]
        action, wanted = "detached reason from order receipts", "Incorrect cited"
    elif n == 18:
        old["timeline"][1]["first_seen_at"] = ""
        action, wanted = "blanked first observation time", "Incorrect seen"
    elif n == 19:
        del old["lots"]["2"]["status"]
        action, wanted = "removed status after revocation", "Incorrect status"
    elif n == 21:
        del new["candidate"]["status"]
        action, wanted = "removed uncertainty", "Incorrect status"
    elif n == 22:
        report["review_queue"][0]["candidates"].pop()
        action, wanted = "removed one possible predecessor", "Incorrect candidates"
    elif n == 23:
        report["watch_events"].append(deepcopy(report["watch_events"][0]))
        action, wanted = "duplicated watch observation", "Incorrect events"
    elif n == 26:
        report["open"].append(deepcopy(report["open"][0]))
        action, wanted = "duplicated open observation", "Incorrect search"
    else:
        raise ValueError("Unknown example")
    return action, wanted, report
