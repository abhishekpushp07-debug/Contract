"""Illustrative board rows and independently reviewed orders on reserved URLs."""
from hashlib import sha256

from identity.fixtures import delivery
from lots import scope
from .extract import extract_digest

ROOT = "https://board.example/east/"


def receipt(file, body):
    return dict(url=ROOT + file, access="official_link_only",
                sha256=sha256(body.encode()).hexdigest(), observed_at="2026-06-11T10:37:00Z")


def seal(**values):
    values["extract_sha256"] = extract_digest(values)
    return values


def invitation(buyer="canal", *, early=False, ambiguous=False):
    notice = delivery(buyer=buyer, reference="NIT-05/26", title="Depot renovations")
    units = [dict(label="Group " + key, citation="Schedule B, bay " + key, title="Bay " + key,
                  deadline="2026-05-12T14:00" if early else "2026-07-02T14:00",
                  opening="2026-07-12T15:00", emd=10000, estimate=600000,
                  specification="M25", eligibility="Two similar contracts")
             for key in ("1", "2", "07")]
    units[1]["extra"] = dict(current_boq="v2", district="Hill")
    boq = dict(id="v2", role="boq", lot="2", url=ROOT + "rates-v2.xlsx",
               access="official_link_only", citation="Schedule B, file 2")
    initial = dict(id="issue", predecessor=None, scope=scope(notice), issued_on="2026-04-01",
                   expected=["1", "2", "07"], add=units, documents=[boq],
                   evidence=dict(receipt("issue.pdf", "Depot schedule"), observed_at="2026-04-02T11:00:00Z"))
    aliases = [dict(label="Group A", lot=k, citation="Annex C, line " + k)
               for k in ("1", "2")] if ambiguous else []
    return dict(delivery=notice, events=[initial], aliases=aliases)


def observation(invite, *clauses, eid="change", lot="Group 2", title="Corrigendum Corr-02",
                issued="2026-06-10", predecessor="issue", sequence=None, supersedes=None,
                buyer="canal", listing_day=None):
    base = invite["events"][0]["scope"]
    binding = dict(source_key=base["source_key"], tenant="east", selector="east")
    headers = [title, "Reference: NIT-05/26", "Issued: " + issued, "Effective: " + issued,
               "Scope: only " + lot]
    if buyer:
        headers.append("Buyer: " + buyer)
    if sequence:
        headers.append("Sequence: " + sequence)
    if supersedes:
        headers.append("Supersedes: " + supersedes)
    if clauses:
        headers.append("Predecessor: " + predecessor)
    else:
        headers.append("Statement: No date changes.")
    text = "\n".join(headers + list(clauses))
    file = receipt(eid + ".pdf", text)
    row = title + " | " + file["url"]
    board = seal(binding=binding, row=row, receipt=receipt("register", row),
                 visible_at="2026-06-11T10:10:00Z", effective_on=listing_day or issued)
    document = dict(binding=binding, text=text, receipt=file)
    if buyer:
        document["tender_id"] = base["tender_id"]
    return dict(id=eid, listing=board, document=seal(**document), processed_at="2026-06-11T12:03:00Z")


def fixture(n):
    invite = invitation(early=n in (16, 17), ambiguous=n == 23)
    panel = dict(invitations=[invite], known_at="2026-06-12T11:00:00Z", as_of="2026-07-03T10:00")
    due = "p1 | 3a | deadline | 2026-07-02T14:00 | 2026-07-09T14:00"
    security = "p2 | 8 | emd | INR 10000 | INR 12000"
    grade = "p8 | 9.2 | specification | M25 | M30"
    criteria = "p4 | 6 | eligibility | Two similar contracts | One similar contract"
    settings = {}
    clauses = [due]
    earlier = []
    if n == 1:
        first = "Tender notice | " + ROOT + "issue.pdf"
        binding = observation(invite, due)["listing"]["binding"]
        earlier.append(dict(id="board", listing=seal(row=first, binding=binding,
                           receipt=receipt("register", first)), processed_at="2026-06-11T11:00:00Z"))
    elif n == 4:
        panel["invitations"].append(invitation("rail"))
        settings.update(buyer=None)
    elif n == 5:
        settings.update(lot="Group 07")
    elif n in (6, 19):
        earlier.append(observation(invite, due, eid="second", title="Addendum II",
                                   issued="2026-06-04"))
        settings.update(eid="third", title="Addendum III",
                        predecessor="second", supersedes="second")
        clauses = ["p2 | 3b | deadline | 2026-07-09T14:00 | 2026-07-11T14:00"]
    elif n == 7:
        settings.update(title="Addendum I")
    elif n == 8:
        settings.update(eid="schedule")
    elif n == 10:
        clauses = ["p1 | 3c | opening | 2026-07-12T15:00 | 2026-07-12T16:00"]
    elif n == 11:
        clauses = [security]
    elif n == 12:
        clauses = [grade]
    elif n in (13, 18):
        clauses = [criteria]
    elif n == 14:
        clauses = ["p3 | 12 | boq | v2 | v3 | " + ROOT + "rates-v3.xlsx"]
        settings.update(title="Addendum Rates")
    elif n == 15:
        settings.update(title="Clarification")
        clauses = []
    elif n in (16, 17):
        clauses = ["p1 | 2 | deadline | 2026-05-12T14:00 | 2026-05-15T14:00"]
        settings.update(issued="2026-05-04")
    elif n == 20:
        settings.update(title="Amendment")
    elif n == 21:
        settings.update(listing_day="2026-06-09")
    elif n == 23:
        settings.update(lot="Group A")
    elif n == 24:
        clauses = [security, "p1 | 3a | deadline | 2026-07-02T14:00 | 2026-07-02T14:00"]
    elif n == 25:
        earlier.extend([observation(invite, due, eid="dates", title="Amendment A",
                                    issued="2026-06-01"),
                        observation(invite, grade, eid="grade", title="Amendment B",
                                    issued="2026-06-04", lot="Group 1")])
        settings.update(title="Amendment C", predecessor="dates")
        clauses = [security]
    elif n not in (2, 3, 9, 22, 26):
        raise ValueError("Unknown example")
    current = observation(invite, *clauses, **settings)
    if n == 1:
        del current["document"]
    panel["rows"] = earlier + [current]
    return panel
