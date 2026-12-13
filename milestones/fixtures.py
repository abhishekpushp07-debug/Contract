"""Reserved-domain examples. No publisher access or delivery."""
from datetime import timedelta
from hashlib import sha256

from conflicts import claim_digest
from linking.fixtures import invitation, request
from validators.metadata import stamp, utc

from .evidence import commit_digest

LABEL = "Last Date for Submission"
INITIAL = "2026-06-05T15:00"
CHANGE = "2026-06-09T15:00"
ZONE = dict(name="Asia/Kolkata", evidence=dict(kind="official", source="Register legend, page 1",
                                             observed_at="2026-04-02T11:00:00Z"))


def schedule(deadline=INITIAL, lots=("A",)):
    return dict(invitation=invitation("CW-2026/7", lots, deadline=deadline),
                orders=[], timezone=dict(ZONE, evidence=ZONE["evidence"].copy()),
                known_at="2026-05-01T12:00:00Z", as_of="2026-05-01T17:30")


def amend(event, changes, native="C1", targets=("A",), issued="2026-04-06",
          at=None, signed=False, committed=False, citation="Page 1, correction table"):
    at = at or issued + "T12:00:00Z"
    amendment = request(event["invitation"], targets, native=native, issued_on=issued, observed_at=at,
                        citation=citation, payload=dict(changes=changes))["amendment"]
    review = dict(by="desk", at=stamp(utc(at) + timedelta(minutes=1)), signed=signed,
                  citation="Checked schedule, " + native, body_sha256=amendment["body_sha256"])
    order = dict(amendment=amendment, review=review)
    if committed:
        order["commit"] = dict(id="stored-" + native, at=stamp(utc(at) + timedelta(minutes=2)),
                               sha256=commit_digest(event["invitation"], order))
    event["orders"].append(order)
    return order


def revision(value=CHANGE, before=INITIAL, prior="original", **options):
    return dict(label=LABEL, before=before, value=value, replaces=prior, **options)


def _mirror(event):
    original = event["invitation"]["events"][0]
    profile = event["invitation"]["delivery"]["profile"]
    source = dict(id="copy", role="official_mirror", buyer=profile["buyer"], tenant=profile["tenant"],
                  selector=profile["selector"], url="https://archive.example/tenders/7",
                  mandate=["deadline"], lots=["A"], reviewed_at="2026-04-02T12:00:00Z",
                  citation="Directory, related websites")
    receipt = dict(url=source["url"], access="official_link_only", observed_at="2026-04-14T11:00:00Z",
                   sha256=sha256(INITIAL.encode()).hexdigest())
    claim = dict(id="echo", source=source["id"], scope=original["scope"], lot="A", field="deadline",
                 receipt=receipt, processed_at="2026-04-14T12:00:00Z", issued_on=original["issued_on"],
                 effective_on=original["issued_on"], citation="Table 1", value=INITIAL)
    claim["extract_sha256"] = claim_digest(claim, source)
    event.update(sources=[source], claims=[claim])


def fixture(n):
    event = schedule()
    if n <= 9:
        if n in (1, 5, 6, 7, 8, 9):
            event = schedule(None)
        label, value = {
            1: (LABEL, "2026-06-12T15:00"),
            2: ("Technical cover opens", "15:30"),
            3: ("Financial bid opening date", "to be notified"),
            4: ("Pre-bid conference", "5 May"),
            5: (LABEL, "from 7 June to 9 June"),
            6: (LABEL, "9 June 15:00"),
            7: (LABEL, "16:00 IST"),
            8: (LABEL, "15:00:30"),
            9: (LABEL, "8 July"),
        }[n]
        amend(event, [dict(label=label, value=value, citation="Schedule, revised column")])
    elif n in (10, 14, 19):
        first = "2026-06-06T15:00"
        amend(event, [revision(first)])
        amend(event, [revision(CHANGE, first, "C1")], native="C2", issued="2026-04-07",
              citation="Page 1, C2 explicitly replaces C1")
        if n == 19:
            amend(event, [revision("2026-06-14T15:00", CHANGE, "C2")], native="C3", issued="2026-04-08")
    elif n == 11:
        amend(event, [revision(condition="subject to activation notice")])
    elif n in (12, 13, 23):
        old, new = {
            12: ("2026-06-20T15:00", "2026-06-18T15:00"),
            13: ("2026-06-05T14:00", "2026-06-05T16:00"),
            23: ("2026-05-08T15:00", "2026-05-10T15:00"),
        }[n]
        event = schedule(old)
        amend(event, [revision(new, old)], committed=True)
        if n == 23:
            event["reminder_minutes"] = 1440
    elif n == 15:
        for native, day, at in (("U1", "07", "07"), ("U2", "09", "08")):
            amend(event, [revision(f"2026-06-{day}T15:00", undated=True)], native=native,
                  at=f"2026-04-{at}T12:00:00Z", citation="Register appendix, undated proposal " + native)
    elif n == 16:
        amend(event, [revision()], signed=True)
        _mirror(event)
    elif n == 17:
        amend(event, [revision("2026-06-07T15:00", citation="Cover sheet"),
                      revision(citation="Table 4")])
    elif n == 18:
        event = schedule(lots=("A", "B"))
        amend(event, [revision()], targets=("A",))
    elif n in (20, 21, 22, 24, 26):
        at = {24: "2026-06-06T10:00:00Z", 26: "2026-05-02T10:00:00Z"}.get(n)
        order = amend(event, [revision()], committed=True, at=at)
        if n == 22:
            event["orders"] = [dict(order, feed=name) for name in ("notice", "index", "changes")]
        if n in (20, 24):
            event.update(known_at="2026-06-06T12:00:00Z", as_of="2026-06-06T17:30")
    elif n == 25:
        wrong = "2026-06-05T18:00"
        amend(event, [revision(wrong)], committed=True)
        amend(event, [revision(INITIAL, wrong, "C1", revoke=True)], native="C2",
              issued="2026-04-07", committed=True)
    else:
        raise ValueError("Unknown example")
    return event
