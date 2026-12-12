"""Check the synthetic observations against independent expected facts and controls."""
from copy import deepcopy
from hashlib import sha256
import json

from .fixtures import fixture
from .scenarios import exercise


# Literal digests for the two tenants and the subsequent observation window.
# Keep this oracle separate from both the fixture factory and the work-key code.
_NORTH = "5f00705ef2d35d84a5996dca4dbdbdf3f76aa77b8b94c099ffe1020b7ac3f6f9"
_SOUTH = "57f3059f64993697c7e0fdeb4a8b6599838bdf0747f20f790b70e008b9a34a9e"
_NEXT = "7864cc9c7ef68ae58d1c084f028000387df302f070f538e3646a70667037048a"
_REVISION = dict(target="Correction-7", base=8, score=8)
_SOURCE = "src-d0fb784c030ccd5c3542093b0b7dc0b288861ba21d7ef047e92737387f481776"
_INTENT = dict(key=_NORTH, approval="Review-38", predecessor=1, created="2026-10-01T09:05:00Z")
_FILE = "8de836940a132a09c95d55dbb1568e7e9f797874d20cf82c32f1bceb379d6d38"
_DIGEST = "7d65269e9cd29dcfe8cfe1be3c3c309d8f4cfe61a2a57bb255cb710198562031"

FACTS = {
    1: dict(classes=[dict(kind="listing", target="open-1"), dict(kind="attachment", target="Schedule-7")]),
    2: dict(held=10, extra=0, waiting=1, detail_claims=[dict(target="Jetty-7", worker="details")]),
    3: dict(other=dict(listing=0, detail=0, attachment=0),
            binary=[dict(target="Plan-160MiB", request="drawing")]),
    4: dict(returned=[_NORTH, _NORTH], keys=[_NORTH]),
    5: dict(tenants=[dict(tenant="north", key=_NORTH), dict(tenant="south", key=_SOUTH)]),
    6: dict(target="Schedule-7", entry="https://harbour.example/detail/7", transient_stored=False),
    7: dict(inserted=[True, True], windows=[dict(at="2026-10-01T09:00:00Z", key=_NORTH),
                                          dict(at="2026-10-02T09:00:00Z", key=_NEXT)]),
    8: dict(rejected_missing_reference=True, state="completed",
            evidence=dict(kind="amendment", entry="https://harbour.example/detail/7", reference="Rev-2")),
    9: dict(checked="2026-10-01T09:59:00Z", early_claims=0, waiting_state="pending", at_boundary=1),
    10: dict(checked="2026-10-01T12:00:01Z", claims=0, state="expired"),
    11: dict(submissions=10, inserts=1, pending=[_NORTH], after_restart=[_NORTH, _NEXT]),
    12: dict(inserted=False, queue=[dict(key=_NORTH, state="pending", since="2026-10-01T09:00:00Z")]),
    13: dict(grants=[0, 1], owner_matches=True, loser_denied=True, winner_completed=True),
    14: dict(initial="2026-10-01T09:01:00Z", renewals=[dict(at="2026-10-01T09:00:30Z",
                                                          deadline="2026-10-01T09:01:30Z")],
             final="2026-10-01T09:01:30Z", competing_grants=0),
    15: dict(stale_rejected=["west", "east"], rotated=True, chain=[
        dict(attempt=1, previous=None, worker="west", outcome="lost"),
        dict(attempt=2, previous=1, worker="east", outcome="completed")]),
    16: dict(granted=10, additional=0, reserved=10),
    17: dict(outcomes=[dict(attempt=1, reason="timeout", outcome="failed"),
                       dict(attempt=2, reason="offline", outcome="failed"),
                       dict(attempt=3, reason="unreadable", outcome="failed")]),
    18: dict(order=[_REVISION, dict(target="Archive-2", base=0, score=0)]),
    19: dict(served=["Correction-7"] * 8, order=[dict(target="Archive-2", base=0, score=9), _REVISION]),
    20: dict(at_bound=[], alerts=[dict(queue_class="detail", oldest_wait_us=60_000_001)]),
    21: dict(state="terminal", reason="unavailable", result=None, inserted=False, claims=0, attempts=[
        dict(attempt=1, previous=None, outcome="failed", reason="timeout", ended="2026-10-01T09:00:00Z"),
        dict(attempt=2, previous=1, outcome="terminal", reason="unavailable", ended="2026-10-01T09:00:10Z")]),
    22: dict(inserted=[True, False], jobs=1, original=dict(attempt=1, outcome="failed", reason="offline"),
             granted=_INTENT, retry=dict(attempt=2, outcome="completed", previous=1, intent=_INTENT)),
    23: dict(pauses=[dict(source_key=_SOURCE, since="2026-10-01T09:00:10Z")], existing="Jetty-7",
             granted=[dict(tenant="south", target="Jetty-7")], paused_grants=0,
             states=["leased", "pending", "leased"]),
    24: dict(pending=dict(listing=2, detail=0, attachment=5, binary=0)),
    25: dict(staged=dict(attempt=1, digest=_DIGEST, size=37), before=[], inserted=True,
             evidence=dict(kind="attachment", entry="https://harbour.example/detail/7",
                           reference="sha256-" + _DIGEST), attempts=["lost", "completed"],
             revisions=[dict(key=_FILE, source_key=_SOURCE, pool="attachment", target="Schedule-7",
                             staged_attempt=1, attempt=2, digest=_DIGEST, size=37,
                             published="2026-10-01T09:00:10Z")]),
    26: dict(before=dict(source_key=None, checked="2026-10-01T09:00:00Z", drained=False,
                         pending=2, leased=1, completed=0, expired=0, terminal=0),
             after=dict(source_key=None, checked="2026-10-01T09:01:00Z", drained=True,
                        pending=0, leased=0, completed=1, expired=1, terminal=1)),
}

CONTROLS = {
    1: "Collapsed the listing and attachment into a single submission",
    2: "Omitted the detail worker's reservation",
    3: "Omitted the drawing from binary reservations",
    4: "Counted the same stored key twice",
    5: "Omitted the southern tenant's key",
    6: "Detached the source page from the file target",
    7: "Removed the next observation window",
    8: "Removed the amendment reference from a completed result",
    9: "Omitted the reservation count at 09:59",
    10: "Omitted the state after the hard deadline",
    11: "Repeated the concurrent insert in the pending list",
    12: "Added a second queue entry for the rediscovery",
    13: "Omitted the current owner's token check",
    14: "Duplicated the heartbeat in the renewal log",
    15: "Unlinked the second attempt from the first before rereading history",
    16: "Omitted the number of reservations held",
    17: "Removed the third failed attempt",
    18: "Removed the correction's configured priority",
    19: "Removed the waiting archive's effective score",
    20: "Removed the queue class from the oldest wait alert",
    21: "Removed the terminal reason from the persisted job decision",
    22: "Removed the approval link before reopening the retry history",
    23: "Deleted the northern tenant's pause and repeated the competing claim",
    24: "Omitted the pending file count from the class totals",
    25: "Duplicated the published revision in the recovered worker's output",
    26: "Removed the terminal job count from the final queue snapshot",
}


def _freeze(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def verify(n, decision):
    if _freeze(decision) != _freeze(FACTS[n]):
        raise AssertionError(f"Unexpected P011.{n:02} result")


def corrupt(n, panel, decision):
    if n == 1:
        listing, attachment = panel["jobs"]
        return exercise(1, dict(panel, jobs=[{**listing, **attachment}]))
    if n in (15, 22):
        return exercise(n, panel, detach_previous=True)
    if n == 23:
        return exercise(n, panel, detach_pause=True)
    out = deepcopy(decision)
    if n in (4, 11, 12, 14, 25):
        rows = out[{4: "keys", 11: "pending", 12: "queue", 14: "renewals", 25: "revisions"}[n]]
        rows.append(deepcopy(rows[0]))
    elif n in (5, 7, 17):
        out[{5: "tenants", 7: "windows", 17: "outcomes"}[n]].pop()
    elif n == 8:
        del out["evidence"]["reference"]
    elif n in (18, 19):
        del out["order"][0]["base" if n == 18 else "score"]
    elif n == 20:
        del out["alerts"][0]["queue_class"]
    elif n == 24:
        del out["pending"]["attachment"]
    elif n == 26:
        del out["after"]["terminal"]
    else:
        field = {2: "detail_claims", 3: "binary", 6: "entry", 9: "early_claims",
                 10: "state", 13: "owner_matches", 16: "reserved", 21: "reason"}[n]
        del out[field]
    return out


def prove(n):
    panel = fixture(n)
    frozen = _freeze(panel)
    decision = exercise(n, panel)
    verify(n, decision)
    if _freeze(panel) != frozen or _freeze(exercise(n, json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Changed input or failed frontier replay")
    mutant = corrupt(n, json.loads(frozen), deepcopy(decision))
    try:
        verify(n, mutant)
    except AssertionError:
        detected = CONTROLS[n]
    else:
        raise AssertionError("Undetected frontier mutation")
    return dict(kind="synthetic", case=f"P011.{n:02}", pocket=f"C011.{n - (n > 11):02}",
                fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                expected=deepcopy(FACTS[n]), decision=decision, replay="pass",
                mutation_detected=detected, result="pass")
