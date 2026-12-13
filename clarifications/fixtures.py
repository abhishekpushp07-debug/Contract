"""Fictional meeting records for the offline reader."""
from budget.model import digest
from clauses.fixtures import sample
from linking.fixtures import invitation, request
from manifest.fixtures import invitation as harbour

PHONE = "+1 (202) 555-0149"
URL = "https://board.example/east/meeting.json"


def question(serial, query, answer=None, *, page=1, row=1, **extra):
    record = dict(id=serial, question=query, page=page, row=row, **extra)
    if answer is not None:
        record["answer"] = answer
    return record


def packet(rows=None, *, meeting="M4", lots=("A", "B"), document=None, lines=None,
           footer=None, attachments=None, attendees=None, amended=None, signed=False, native="M4-1"):
    """Package one synthetic register transcription, optionally followed by a revision."""
    notice = dict(heading="Pre-bid conference", meeting=meeting, lines=lines or [])
    if footer is not None:
        notice["footer"] = footer
    payload = dict(notice=notice)
    data = {}
    if document is not None:
        parent = harbour()
        lots = ["1"]
        data["document"] = document
        payload["document_hash"] = document["hash"]
    else:
        parent = invitation("SEA-7", lots=lots, title="Berth works", deadline=None)
    if rows is not None:
        minutes = dict(meeting=meeting, url=URL, rows=rows)
        if attendees is not None:
            minutes["attendees"] = attendees
        if attachments is not None:
            minutes["attachments"] = attachments
        payload["minutes"] = minutes
    data["orders"] = [request(parent, lots, payload=payload, native=native,
                              observed_at="2026-04-07T13:00:00Z")]
    if amended is not None:
        if signed:
            old = digest({k: v for k, v in minutes.items() if k != "url"})
            payload["supersedes"] = dict(sha256=old, signed=True, signature_review="signed-record-28")
        minutes["rows"] = amended
        data["orders"].append(request(parent, lots, payload=payload, native="M4-2",
                                      issued_on="2026-04-07", observed_at="2026-04-07T14:00:00Z"))
    return data


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown example")
    if n == 1:
        return packet()
    if n == 2:
        return packet(lines=["Meeting shifted from 2026-08-05 to 2026-08-07"])
    if n == 3:
        return packet(lines=["Mandatory attendance for site visit only"])
    if n == 4:
        return packet(lines=["Venue: Online"], footer="Board office, 12 Harbour Lane")
    if n == 5:
        return packet([question("Q4", "Change the venue?", "not agreed", lot="A")])
    if n == 6:
        return packet([question("Q10", "Waive the bond?", "not agreed", lot="B"),
                       question("Q10(a)", "Keep the form?", "as per existing bid", lot="B", row=2)])
    if n == 7:
        return packet([question("Q6", "Which seal?", "Use the existing seal.", lot="A", row=4),
                       dict(page=1, row=5, continuation="Q6", answer="Include the date."),
                       question("Q7", "Waive the bond?", "not agreed", lot="A", row=6)])
    if n == 8:
        return packet([question("Q2", "Relax the capacity requirement?", "as per existing bid", lot="B")])
    if n == 9:
        return packet([question("Q3", "May we change the form?", "accepted for lot B")])
    if n == 10:
        return packet([question("Q4", "Approve the waiver?", "not agreed", lot="A")])
    if n == 11:
        return packet([question("Q5", "Is this final?", "decision to follow in C4", lot="B")])
    if n == 12:
        return packet([question("Q9", "Which order governs?", "Refer to C7", lot="A")], native="C6")
    if n == 13:
        return packet([question("Q5", "Which form?", "Refer to clause 3.1(ii)")],
                      document=sample(["3 Bid documents.", "3.1 Standard forms.",
                                       "3.1(ii) Submit the works certificate."]))
    if n == 14:
        return packet([question("Q8", "How to file?", "Use Form A.\nSign twice.\nSeal the envelope.", lot="B")])
    if n == 15:
        return packet([question("Q4", "What is required?", "Supply samples.", page=2, row=8, lot="A"),
                       dict(page=3, row=1, continuation="Q4", answer="Mark the size.")])
    if n == 16:
        return packet([question("Q1", "Is a sample needed for Lot B only?", "as per existing bid")])
    if n == 17:
        return packet([question("Q4", "What layout?", "See drawing D2.", lot="B")],
                      attachments=[dict(label="Drawing D2", url="https://board.example/east/D2.pdf")])
    if n == 18:
        return packet([question("Q1", "Alternate proof?", "not agreed", lot="A")],
                      amended=[question("Q1", "Alternate proof?", "decision to follow in C3", lot="A")])
    if n == 19:
        return packet([question("Q12", "Use the new form?", "no", lot="B")],
                      amended=[question("Q12", "Use the new form?", "yes", lot="B")])
    if n == 20:
        return packet(lines=["Queries close 2026-05-02", "Bids close 2026-05-06"])
    if n in (21, 24):
        data = {"attendees": [dict(phone=PHONE)]} if n == 21 else {}
        return packet([question("Q2", "Relax clause 8?", "Clause 8 is relaxed for lot 1.")],
                      document=sample(["8 Two completed works are required."]), **data)
    if n == 22:
        return packet([question("Q2", "Extend the period?", "not agreed", page=5, row=3, lot="A")])
    if n == 23:
        return packet([question("Q11", "Alternate body?", lot="B"),
                       question("Q12", "Alternate seal?", lot="B", row=2),
                       dict(page=1, row=3, candidates=["Q11", "Q12"], answer="accepted for lot B")])
    if n == 25:
        return packet([question("Q2", "Waive the stamp?", "not agreed", lot="B")],
                      amended=[question("Q2", "Waive the stamp?", "accepted for lot B", lot="B")], signed=True)
    return packet([question(f"Q{i}", f"Change form {i}?", "not agreed" if i < 9 else None, lot="A", row=i)
                   for i in range(1, 10)])
