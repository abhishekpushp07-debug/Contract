"""Fictional register entries and copies for a parks board."""
from copy import deepcopy
from hashlib import sha256

from awards.fixtures import capture
from cancellations.fixtures import order
from identity.model import encode
from lifecycle.fixtures import delivery
from linking.fixtures import invitation
from lots import scope
from milestones.fixtures import amend, revision, ZONE


SOURCE = dict(buyer="parks", source_id="issuer", tenant="north", selector="north")
TODAY = "2026-05-18T16:00:00Z"
TOMORROW = "2026-05-19T09:00:00Z"
CANCEL = "2026-05-18T09:00:00Z"
INITIAL = "2026-06-10T15:00"
AFTER = "2026-06-18T18:00:00Z"


def panel(reference="T11", lots=("A", "B"), deadline=INITIAL):
    notice = invitation(reference, lots, buyer="parks", source="issuer", tenant="north",
                        title="Park drainage", deadline=deadline)
    event_id = "posting-" + sha256(reference.encode()).hexdigest()[:12]
    posting = delivery(event_id, "published", "2026-04-01T08:00:00Z",
                       "Notice inviting tenders for park drainage", source=SOURCE, reference=reference)
    notice["delivery"] = posting
    notice["events"][0]["scope"] = scope(posting)
    return dict(invitation=notice, timezone=deepcopy(ZONE), records=[], policy="V4")


def statement(events, id, kind, lot, effective, observed, assertion, *, role="issuer_notice",
              citation="Order register, page 1", **details):
    binding = events["invitation"]["events"][0]["scope"]
    source = "district" if role == "official_mirror" else "issuer"
    row = dict(id=id, scope=binding, buyer="parks", tenant="north", lot=lot, source_id=source,
               role=role, kind=kind, effective_at=effective, assertion=assertion,
               citation=citation, **details)
    body = encode(row)
    receipt = dict(scope=binding, url=f"https://{source}.example/north/{id}",
                   observed_at=observed, fetched_at=observed, processed_at=observed,
                   sha256=sha256(body.encode()).hexdigest(), body=body)
    events["records"].append(dict(type="statement", capture=receipt))


def cancel(events, *, lot="A", seen="2026-05-18T14:07:00Z", effective="2026-05-18T14:30"):
    amendment = order(events["invitation"], [lot], "Cancel only Lot " + lot,
                      native="C2", effective=effective, seen=seen, citation="Signed C2, page 6",
                      reason=dict(page=6, excerpt="Administrative sanction has been withdrawn."))
    events["records"].append(dict(type="cancellation", order=amendment))


def extend(events):
    schedule = dict(invitation=events["invitation"], orders=[])
    row = revision("2026-06-15T15:00", INITIAL, citation="Signed schedule, page 7")
    entry = amend(schedule, [row], issued="2026-05-18", signed=True)
    events["records"].append(dict(type="schedule", order=entry, effective_at=TOMORROW,
                                  citation="Revised timing takes effect 19 May at 09:00 UTC, p. 7"))


def award(events, *, signed="2026-06-16T09:00:00Z", published="2026-06-16T12:00:00Z",
          seen="2026-06-17T10:00:00Z"):
    binding = events["invitation"]["events"][0]["scope"]
    row = dict(id="contract", buyer="parks", tenant="north", selector="north", lot="A",
               reference=binding["reference"], notice="Award notification", award_reference="AC/52",
               assertion="Contract AC/52 awarded for Lot A", effective_at=signed, published_at=published)
    events["records"].append(dict(type="result", capture=capture(binding, row, fetched=seen)))


def active(events, lot="A", at=CANCEL, role="issuer_notice", seen="2026-05-18T14:10:00Z"):
    statement(events, "active-" + lot, "active", lot, at, seen, "Bids remain open for Lot " + lot,
              role=role, citation="Signed notice R1, page 2" if role == "issuer_notice" else "Index row 2")


def close(events, lot="A", at=CANCEL):
    statement(events, "close-" + lot, "close", lot, at, "2026-05-18T14:11:00Z",
              "Submissions closed for Lot " + lot, citation="Signed notice R2, page 4")


def fixture(n):
    events = panel(deadline=None if n in (2, 11, 18) else INITIAL)
    data = dict(events=events, as_of=TODAY)
    if n == 1:
        extend(events)
        award(events)
        data.update(as_of=AFTER)
    elif n == 2:
        statement(events, "opened", "opening", "A", CANCEL, TODAY, "Technical cover opened",
                  proposed_status="awarded")
    elif n in (3, 9):
        extend(events)
        if n == 9:
            data["next_as_of"] = TOMORROW
    elif n in (4, 6, 8, 20):
        award(events)
        data.update(as_of=AFTER)
        if n == 4:
            data.update(as_of="2026-06-17T18:00:00Z")
        elif n == 6:
            statement(events, "copy", "award_copy", "A", "2026-06-16T12:00:00Z", AFTER,
                      "District gazette republishes AC/52", role="official_mirror")
        elif n == 8:
            close(events)
            data.update(as_of="2026-06-14T12:00:00Z")
        elif n == 20:
            data.update(as_of="2026-06-16T15:00:00Z", previous=deepcopy(events))
            events.update(known_at=AFTER)
    elif n in (5, 7, 10, 14, 17, 19, 21, 22, 23, 24):
        if n in (21, 24):
            data["previous"] = deepcopy(events)
        cancel(events)
        if n in (5, 10):
            at = "2026-05-18T11:00:00Z" if n == 5 else "2026-04-20T14:00:00Z"
            active(events, role="official_mirror", at=at)
        if n == 14:
            active(events, role="portal_listing", at="2026-05-04T08:00:00Z")
            events["records"].append(deepcopy(events["records"][-1]))
        if n == 19:
            active(events, role="official_mirror", at="2026-04-20T14:00:00Z")
            close(events, "B")
            data["permutations"] = [[0, 1, 2], [2, 0, 1], [1, 2, 0]]
        if n in (22, 23):
            active(events)
        if n == 23:
            statement(events, "review", "adjudicate", "A", "2026-05-18T15:00:00Z", TODAY,
                      "Page 6 names Lot A in the cancellation. The open listing covers the other lots.",
                      operator="desk-3", contested=["C2", "active-A"], winner="C2", page=6,
                      citation="Signed determination, page 6")
        if n == 24:
            data["other"] = panel("T12")
    elif n == 11:
        statement(events, "partial", "incomplete", "A", CANCEL, TODAY, "Status column unavailable")
    elif n == 12:
        data["as_of"] = "2026-06-10T09:30:00Z"
    elif n == 13:
        close(events)
        statement(events, "again", "reopen", "A", "2026-05-18T15:00:00Z", TODAY,
                  "Receipt of submissions for A is reopened", predecessor="close-A",
                  deadline="2026-06-12T15:00:00Z", citation="Signed order 15, clause 7")
    elif n == 15:
        statement(events, "revision", "revised", "A", CANCEL, TODAY, "Revised")
    elif n == 16:
        active(events)
        close(events)
    elif n == 18:
        active(events, role="issuer_detail")
        data["previous"] = dict(events, policy="V3")
    elif n == 25:
        sample = []
        for start in range(0, 200, 16):
            lots = [str(i + 1) for i in range(start, min(start + 16, 200))]
            group = panel("T-" + str(start), lots)
            if start == 0:
                for code in lots[:4]:
                    active(group, code)
                    close(group, code)
            sample.append(group)
        data = dict(audit=sample, as_of=TODAY)
    elif n == 26:
        cancel(events, seen="2026-05-18T17:30:00Z")
        data["requested_at"] = "2026-05-18T18:31:00Z"
    else:
        raise ValueError("Unknown example")
    return data
