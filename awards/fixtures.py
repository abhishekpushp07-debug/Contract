"""Synthetic register pages for a parks board and its drainage lots."""
from hashlib import sha256
import json

from identity.fixtures import _notice
from lifecycle.fixtures import delivery
from lots import scope


ORIGIN = "https://issuer.example/north/"


def panel(*codes):
    notice = delivery("posting", "published", "2026-04-01T08:00:00Z", "Invitation for drainage works")
    labels = [dict(label=f"Lot {code}", citation=f"Schedule, row {i}", title=f"Station {code}")
              for i, code in enumerate(codes, 1)]
    receipt = dict(url=ORIGIN + "schedule", access="official_link_only",
                   sha256=sha256(json.dumps(labels).encode()).hexdigest(),
                   observed_at="2026-04-01T10:00:00Z")
    issue = dict(id="schedule", predecessor=None, scope=scope(notice), issued_on="2026-04-01",
                 evidence=receipt, expected=list(codes), add=labels)
    close = delivery("closed", "closing", "2026-05-30T16:00:00Z", "Receipt of bids closed")
    return dict(invitation=dict(delivery=notice, events=[issue]), actions=[close], results=[],
                as_of="2026-06-15T22:00:00Z", known_at="2026-06-15T23:00:00Z")


def capture(binding, row, *, path=None, fetched="2026-06-10T09:00:00Z"):
    body = json.dumps(row, ensure_ascii=False, sort_keys=True)
    return dict(url=ORIGIN + (path or row["id"]), scope=binding, body=body,
                sha256=sha256(body.encode()).hexdigest(), observed_at=fetched, fetched_at=fetched,
                processed_at=fetched)


def result(event_id, notice, day, assertion, lot="2", *, published=None, **details):
    row = dict(id=event_id, buyer="parks", tenant="north", selector="works", reference="NW-017",
               lot=lot, effective_at=f"2026-06-{day:02}T09:00:00Z",
               published_at=f"2026-06-{published or day:02}T15:00:00Z",
               assertion=assertion, **details)
    if notice:
        row["notice"] = notice
    return row


def fixture(n):
    if n not in range(1, 27):
        raise ValueError("Unknown outcome example")
    p = panel("A", "B") if n == 2 else panel("1", "2", "3", "4") if n == 9 else panel("1", "2")
    ref = "LOA/BR/07" if n in (2, 5, 12) else "CN/46"
    statement = "Letter of acceptance" if n in (2, 5, 12) else "Award notification"
    order = result("order", statement, 2, "Contract awarded under " + ref, published=5,
                   award_reference=ref)
    rows = [order]

    if n == 2:
        order.update(lot="A", assertion="Acceptance issued for lot A")
    elif n in (3, 25):
        opening = delivery("opened", "bid_opening", "2026-06-01T11:00:00Z",
                           "Technical bids opened", scope="2")
        p["actions"].append(opening)
        if n == 3:
            rows = []
            p.update(as_of="2026-06-02T17:00:00Z", known_at="2026-06-02T17:00:00Z")
        else:
            order["effective_at"] = "2026-06-04T09:00:00Z"
    elif n in (4, 17):
        label = "Tentative rank list" if n == 17 else "L1 list"
        rows = [result("rank", label, 1, "Lowest evaluated prices, subject to approval",
                       ranking=["Fern Works", "Sedge Works"])]
    elif n == 6:
        order["assertion"] = "Order signed 2 June and posted 5 June"
    elif n == 7:
        order.update(amount="INR 75000.00", tax="excludes GST")
    elif n == 8:
        order["amount"] = "USD 1250.55"
    elif n == 9:
        order.update(lot="4", assertion="Lot 4 accepted")
    elif n == 10:
        order.update(allocations=[dict(name="Fern Works", units=30)], quantity=100, unit="pumps")
    elif n == 11:
        order.update(allocations=[dict(name="A", units=60), dict(name="B", units=40)],
                     quantity=100, unit="units")
    elif n == 12:
        rows.append(result("annul", "Annulment of award", 6, "Acceptance letter annulled",
                           predecessor="order", award_reference=ref))
    elif n == 13:
        pdf = _notice(1, dict(reference="NW-017", lot="2", award="CN/46"))
        order["document"] = dict(url=ORIGIN + "result.pdf", access="official_link_only",
                                 sha256=sha256(pdf).hexdigest())
    elif n == 14:
        order["syndicated_copy"] = "https://bulletin.example/parks/46"
    elif n == 15:
        rows = [result("listing", None, 2, "Register shows only the tender title")]
    elif n in (16, 23):
        before, after = ("₹9m", "₹10m") if n == 16 else ("INR 100", "INR 120")
        order["amount"] = before
        rows.append(result("change", "Contract value amendment", 6, "Price schedule revised",
                           predecessor="order", award_reference=ref, previous_amount=before,
                           amount=after))
    elif n == 18:
        rows.append(result("archive", "Archived result", 9, "Moved to the public archive",
                           predecessor="order", award_reference=ref))
    elif n == 19:
        order.update(assertion="Award disclosed. Sign in as a bidder to see the document.",
                     document=dict(url=ORIGIN + "protected", access="bidder_sign_in"))
    elif n == 20:
        order["allocations"] = [dict(name="Fern Works")]
        rows.append(result("vendors", "Awardee register", 6, "Vendor on the order register",
                           predecessor="order", award_reference=ref, names=["Fern Works East"]))
    elif n == 21:
        order["assertion"] = "Results for the closed competition"
    elif n == 22:
        order["assertion"] = "Official award following the close of submissions"
    elif n == 24:
        order["document"] = dict(url=ORIGIN + "removed.pdf", access="deleted")
    elif n == 26:
        order["extra"] = dict(edition="Afternoon supplement")

    binding = p["invitation"]["events"][0]["scope"]
    p["results"] = [capture(binding, row) for row in rows]
    return p
