"""Expected observations for the fictional register, independent of the reader."""
from identity.model import encode


EXPECTED = {
    1: dict(instrument="formal_award", reference="CN/46", state="awarded"),
    2: dict(instrument="loa", lot="A", other="unknown"),
    3: dict(milestone="bid_opening", state="opening", award=None, count=0),
    4: dict(state="provisional_ranking", award=None, count=0, label="L1 list"),
    5: dict(reference="LOA/BR/07", invitation="NW-017"),
    6: dict(award_date="2026-06-02", publication="2026-06-05"),
    7: dict(basis="net", source="excludes GST"),
    8: dict(currency="USD", decimals=2, coefficient=125055, exponent=-2, literal="USD 1250.55"),
    9: dict(awarded=["4"], indexed=["4"], label="Lot 4", bound=True),
    10: dict(quantity=dict(allocated=30, available=100, partial=True, unit="pumps"),
             recipients=[dict(name="Fern Works", units=30)]),
    11: dict(recipients=[dict(name="A", units=60), dict(name="B", units=40)], allocated=100),
    12: dict(action="award_cancellation", annulled_by="annul", preceding="order",
             submission="closed", outstanding=None, outcome="award_cancelled"),
    13: dict(link="https://issuer.example/north/result.pdf",
             digest="08805f49c5440cd6effb0830a3f2ccac697f673cdccb0da5d008c7d3aac67af5",
             proof="receipt_only"),
    14: dict(buyer="parks", source="issuer", original="https://issuer.example/north/order",
             copy="https://bulletin.example/parks/46"),
    15: dict(state="unknown", warning="unknown_outcome", award=None),
    16: dict(count=1, observations=["₹9m", "₹10m"], amendment="amendment",
             predecessor="order", revisions=["order", "change"], current=10000000),
    17: dict(display="provisional", label="Tentative rank list", award=None,
             ranking=["Fern Works", "Sedge Works"]),
    18: dict(original="https://issuer.example/north/order", archived="https://issuer.example/north/archive",
             previous="order", history=["posting", "closed", "order", "archive"], retained=True),
    19: dict(access="bidder_sign_in", status="restricted", mirror=False, verified=False),
    20: dict(outcome="conflict", conflicts=[dict(award_event="order", other_event="vendors",
             original=["Fern Works"], other=["Fern Works East"])], review=True, current=None),
    21: dict(index=[["2", "order"]], submission="closed", advertised=[]),
    22: dict(lifecycle="awarded", history=["posting", "closed", "order"],
             declarations=["published", "closing", "formal_award"], posting="Invitation for drainage works"),
    23: dict(submission="closed", invitation=False, current="INR 120", revision="change"),
    24: dict(verified=False, proof="broken", audit=[dict(code="broken_evidence", event="order",
                                                       url="https://issuer.example/north/removed.pdf")]),
    25: dict(chronology=[["bid_opening", "2026-06-01T11:00:00Z"], ["formal_award", "2026-06-04T09:00:00Z"]],
             cited=True),
    26: dict(published_at="2026-06-05T15:00:00Z", fetched_at="2026-06-10T09:00:00Z",
             edition="Afternoon supplement"),
}


def facts(n, decision):
    lots = decision["lots"]
    lot = lots["A" if n == 2 else "4" if n == 9 else "2"]
    current = lot["current_award"]
    indexed = decision["results_index"]
    events = decision["timeline"]
    end = events[-1]
    count = decision["current_award_count"]
    state = lot["outcome"]
    submission = lot["submission_status"]
    if n == 1:
        return dict(instrument=current["kind"], reference=current["award_reference"], state=state)
    if n == 2:
        return dict(instrument=current["kind"], lot=end["lot"], other=lots["B"]["outcome"])
    if n == 3:
        return dict(milestone=end["kind"], state=state, award=current, count=count)
    if n == 4:
        return dict(state=state, award=current, count=count, label=lot["rankings"][0]["label"])
    if n == 5:
        return dict(reference=current["award_reference"], invitation=decision["scope"]["reference"])
    if n == 6:
        return dict(award_date=current["signed_at"][:10], publication=end["published_at"][:10])
    if n == 7:
        return dict(basis=current["amount"]["basis"], source=end["tax"])
    if n == 8:
        amount = current["amount"]
        return dict(currency=amount["currency"], decimals=amount["decimals"], literal=amount["raw"],
                    coefficient=amount["coefficient"], exponent=amount["exponent"])
    if n == 9:
        return dict(awarded=[k for k, v in lots.items() if v["current_award"]],
                    indexed=[r["lot"] for r in indexed], label=lot["label"],
                    bound=end["lot_id"] == lot["lot_id"] == indexed[0]["lot_id"])
    if n == 10:
        return dict(quantity=current["quantity"], recipients=current["allocations"])
    if n == 11:
        return dict(recipients=current["allocations"], allocated=current["quantity"]["allocated"])
    if n == 12:
        return dict(action=end["kind"], annulled_by=lot["award_history"]["annulled_by"],
                    preceding=end["predecessor"], submission=submission, outstanding=current, outcome=state)
    if n == 13:
        doc = end["document"]
        return dict(link=doc["url"], digest=doc["sha256"], proof=doc["proof"])
    if n == 14:
        issuer = decision["issuer"]
        return dict(buyer=issuer["buyer"], source=issuer["source_id"],
                    original=end["evidence"]["url"], copy=end["syndicated_copy"])
    if n == 15:
        return dict(state=state, warning=lot["warnings"][0], award=current)
    if n == 16:
        amount = current["amount"]
        return dict(count=count, observations=[e["amount"]["raw"] for e in events if "amount" in e],
                    amendment=end["kind"], predecessor=end["predecessor"],
                    revisions=current["revisions"], current=amount["coefficient"] * 10**amount["exponent"])
    if n == 17:
        rank = lot["rankings"][0]
        return dict(display=rank["status"], label=rank["label"], award=current, ranking=rank["names"])
    if n == 18:
        archive = lot["archives"][0]
        return dict(original=archive["original_url"], archived=archive["url"],
                    previous=archive["original"], history=lot["timeline"],
                    retained=any(e["id"] == archive["original"] and e["evidence"]["sha256"]
                                 and e["evidence"]["url"] == archive["original_url"] for e in events))
    if n == 19:
        doc = end["document"]
        return dict(access=doc["access"], status=doc["proof"], mirror=doc["mirror_allowed"],
                    verified=doc["verified"])
    if n == 20:
        return dict(outcome=state, conflicts=lot["conflicts"], review=lot["review_required"],
                    current=current)
    if n == 21:
        return dict(index=[[r["lot"], r["event"]] for r in indexed], submission=submission,
                    advertised=decision["opportunities_index"])
    if n == 22:
        return dict(lifecycle=lot["lifecycle"], history=lot["timeline"],
                    declarations=[e["kind"] for e in events], posting=events[0]["assertion"])
    if n == 23:
        return dict(submission=submission, invitation=lot["submission_invitation"],
                    current=current["amount"]["raw"], revision=current["current_event"])
    if n == 24:
        return dict(verified=end["document"]["verified"], proof=end["document"]["proof"], audit=lot["audit"])
    if n == 25:
        return dict(chronology=[[e["kind"], e["effective_at"]] for e in events[-2:]],
                    cited=all(len(e["evidence"]["sha256"]) == 64 and e["evidence"]["url"] and
                              e["id"] in lot["timeline"] for e in events[-2:]))
    if n == 26:
        return dict(published_at=end.get("published_at"), fetched_at=end["evidence"].get("fetched_at"),
                    edition=end["extra"]["edition"])
    raise ValueError("Unknown example")


def verify(n, report):
    actual = facts(n, report)
    for field, expected in EXPECTED[n].items():
        if encode(actual[field]) != encode(expected):
            raise ValueError("Incorrect " + field)
