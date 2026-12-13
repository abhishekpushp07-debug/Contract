"""Synthetic municipal records, including the original clocks and document bytes."""
from copy import deepcopy
from datetime import datetime, timedelta
from hashlib import sha256

from identity.model import encode

DUE = "2027-04-11T15:30"
REVISED = "2027-04-18T15:30"
LATER = "2027-04-25T15:30"


def stamp(i):
    return (datetime(2027, 3, 1, 12) + timedelta(days=i-1)).isoformat() + "Z"


def event(i, before=None, after=DUE, *, field="deadline", lot="A", **details):
    row = dict(id=f"C{i}", position=i, notice="M9", lot=lot, field=field, before=before,
               after=after, effective_at=stamp(i), observed_at=stamp(i))
    row.update(details)
    body = encode(row)
    return dict(row, body=body, evidence_sha256=sha256(body.encode()).hexdigest())


def stream(*events):
    return dict(source="civic", tenant="west", events=list(events))


def fixture(number):
    first = event(1)
    changed = event(2, DUE, REVISED, previous="C1")
    third = event(3, REVISED, LATER, previous="C2")
    sample = dict(stream=stream(first, changed))
    if number == 1:
        sample.update(freeze=True)
    elif number == 2:
        sample.update(as_of=[stamp(1), stamp(2)])
    elif number == 3:
        sample.update(stream=stream(event(1, after="active", field="status"),
                                    event(2, "active", "cancelled", field="status", lot="B")))
    elif number == 4:
        amendment = event(1, DUE, REVISED, id="C2")
        sample.update(stream=stream(amendment, deepcopy(amendment)))
    elif number == 5:
        sample.update(stream=stream(first, changed, third), reverse=True)
    elif number == 6:
        sample.update(stream=stream(first, third))
    elif number == 7:
        late = event(2, DUE, REVISED, previous="C1", observed_at=stamp(4))
        sample.update(stream=stream(first, late), as_of=[stamp(2), stamp(4)])
    elif number == 8:
        from diffing.fixtures import document, request
        compare = request([document(["1 Submit two copies."])], [document(["1 Submit three copies."])])
        panel = dict(comparison=compare, before_deadline=DUE, after_deadline=DUE)
        sample.update(stream=dict(reader="diffing", panel=panel))
    elif number in (9, 20):
        from timeline.fixtures import panel, cancel, active, TODAY
        source = panel("Drainage-38", ("A", "B", "C"))
        cancel(source, lot="B")
        if number == 20:
            active(source, lot="B")
            sample.update(repeat=True)
        sample.update(stream=dict(reader="timeline", panel=dict(events=source, as_of=TODAY)))
    elif number == 10:
        from retenders.fixtures import invitation
        from rounds.fixtures import resolution
        original = invitation("S21", "Park 8", "First call", {"A": dict(deadline="2026-05-12T11:00")},
                              issued="2026-04-04")
        second = invitation("S22", "Park 9", "Second call", {"A": dict(deadline="2026-05-19T11:00")},
                            issued="2026-05-04",
                            lineage="Replaces S21 | Park 8 | 2026-27 | First call | Package A -> Package A")
        cancel = resolution(original, issued="2026-04-21", effective="2026-04-22T10:00",
                            seen="2026-04-23", reason="Reissue approved")
        source = dict(invitations=[original, second], orders=[cancel], current="S22",
                      as_of="2026-05-08T11:00", known_at="2026-05-09T11:00:00Z")
        sample.update(stream=stream(event(1, "active", "cancelled", field="status"),
                                    event(2, "cancelled", "reopened", field="status", previous="C1")),
                      separate_rebid=dict(reader="retenders", panel=source))
    elif number == 11:
        sample.update(stream=stream(event(1, after="awarded", field="status"),
                                    event(2, after="INR 6000", field="award/A7"),
                                    event(3, "INR 6000", "INR 5900", field="award/A7", previous="C2")))
    elif number == 12:
        sample.update(stream=stream(event(1, "active", "cancelled", lot="D", field="status")))
    elif number == 13:
        sample.update(compare_bytes=True)
    elif number in (14, 15):
        from revisions.fixtures import notice, amend
        base = notice("Pavilion-8")
        sample.update(stream=dict(reader="revisions", panel=[base, amend(base)]))
        if number == 14:
            sample.update(repeat=True)
        else:
            sample.update(receiver="simulation")
    elif number == 16:
        sample.update(stream=stream(first, event(2, lot="B", effective_at=stamp(1)),
                                    event(3, lot="C", effective_at=stamp(1))), reverse=True)
    elif number in (17, 18):
        count = 1000 if number == 17 else 15
        data = stream(*(event(i, lot="R"+str(i)) for i in range(1, count+1)))
        sample.update(stream=data)
        if number == 17:
            sample.update(measurement=dict(start="2031-04-01T08:00:00Z", stop="2031-04-01T08:00:20Z"))
        else:
            data.update(watches=[dict(id="desk", notice="M9")])
            sample.update(stop_after=12)
    elif number == 19:
        sample.update(schema_upgrade=["V1", "V2"])
    elif number == 21:
        sample.update(stream=stream(*(event(i, DUE, REVISED, lot=str(i), linked=False)
                                      for i in range(1, 5))))
    elif number == 22:
        sample.update(card=dict(notice="M9", lot="A", field="deadline", shown="15:00"))
    elif number == 23:
        from clarifications.fixtures import packet, question
        source = packet([question("Q8", "Is a map required?", "as per existing bid", lot="B")])
        sample.update(require_coverage=["extension", "award_correction"],
                      minutes=dict(reader="clarifications", panel=source))
    elif number == 24:
        sample.update(snapshot=dict(notice="M9", lot="A"))
    elif number == 25:
        sample.update(release=dict(version="v4", tests=[
            dict(notice="M9", lot="A", field="deadline", value=REVISED)]))
    elif number == 26:
        sample.update(monthly=["2027-04-01", "2027-05-01"])
    else:
        raise ValueError("Unknown replay example")
    return sample
