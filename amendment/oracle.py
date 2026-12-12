"""Expected facts drawn from the fictional register, independent of the parser."""
from lots import history
from .projection import changes_for


EXPECTED = {
    1: dict(candidates=1, record="change", kind="Corrigendum"),
    2: dict(native="Corr-02"),
    3: dict(reference="NIT-05/26", cited=True),
    4: dict(matches=2, review=["issuer_required"], resolved=False, untouched=True),
    5: dict(lot="07", revised=["07"], bound=True, target=["change"], sibling=[]),
    6: dict(sequence=3, previous="second", previous_sequence=2),
    7: dict(issued="2026-06-10", received="2026-06-11T10:37:00Z"),
    8: dict(attachment="https://board.example/east/schedule.pdf", linked=True),
    9: dict(deadline="2026-07-09T14:00", chain=["issue", "change"]),
    10: dict(opening="2026-07-12T16:00", fields=["opening"], deadline="2026-07-02T14:00"),
    11: dict(emd=12000, prior=10000, currency="INR", cited=True),
    12: dict(grade="M30", clause="p8, 9.2", prior="M25"),
    13: dict(old="Two similar contracts", new="One similar contract"),
    14: dict(current="v3", url="https://board.example/east/rates-v3.xlsx", prior="v2"),
    15: dict(status="clarification", fields=[], chain=["issue"], deadline="2026-07-02T14:00"),
    16: dict(previous="2026-05-12T14:00", original="2026-05-12T14:00", predecessor="issue"),
    17: dict(new="2026-05-15T14:00", amendment="change", linked=True),
    18: dict(page=4, clause="6", cited=True),
    19: dict(current="third", supersedes="second", deadline="2026-07-11T14:00"),
    20: dict(native=None, issued="2026-06-10", cited=True),
    21: dict(conflict=["effective_date_conflict"], listing="2026-06-09", order="2026-06-10",
             status="review", deadline="2026-07-02T14:00"),
    22: dict(siblings=["2026-07-02T14:00", "2026-07-02T14:00"], edited=["2"], intact=True),
    23: dict(review=["ambiguous_lot"], unresolved=True, edits=[]),
    24: dict(summary=["EMD changed from INR 10000 to INR 12000."], deadline="2026-07-02T14:00"),
    25: dict(lots=[["1", "M30", 10000, "2026-07-02T14:00"],
                   ["2", "M25", 12000, "2026-07-09T14:00"],
                   ["07", "M25", 10000, "2026-07-02T14:00"]],
             history=["issue", "dates", "change"]),
    26: dict(minutes=27, delay_seconds=1620, visible="2026-06-11T10:10:00Z", received="2026-06-11T10:37:00Z"),
}


def _cited(event, change, tree):
    doc = event.get("document", {})
    receipt = doc.get("receipt", {})
    source = tree["evidence"].get(event["id"], {})
    evidence = change.get("evidence", {})
    return bool(receipt) and all(evidence.get(k) == source.get(k) == v for k, v in receipt.items()) and (
        change.get("raw") == doc["text"].splitlines()[evidence["line"] - 1])


def facts(n, report, lookup=changes_for):
    observed = report["candidates"]
    event = observed[-1]
    invite = report["invitations"][0]
    tree = invite["tree"]
    lots = {lot["id"]: lot for lot in tree["lots"]}
    lot = lots["2"]
    edited = [k for k, v in lots.items() if len(v["history"]) > 1]
    chain = invite["windows"]["2"]["chain"]
    changed = event.get("changes", [])
    change = changed[0] if changed else {}
    names = [c["field"] for c in changed]
    doc = event.get("document", {})
    receipt = doc.get("receipt", {})
    listing = event["listing"]
    cited = _cited(event, change, tree)
    if n == 1:
        return dict(candidates=len(observed), record=event["id"], kind=event["kind"])
    if n == 2:
        return dict(native=event["native"])
    if n == 3:
        return dict(reference=event["reference"], cited=cited and "Reference: NIT-05/26" in doc["text"])
    if n == 4:
        return dict(matches=event["reference_matches"], review=event.get("review"),
                    resolved="scope" in event, untouched=all(
                        not i["tree"]["lots"][1]["history"][1:] for i in report["invitations"]))
    if n == 5:
        tender = tree["parent"]["scope"]["tender_id"]
        return dict(lot=event["lot"], revised=edited,
                    bound=change["lot_id"] == event["lot_id"] == lots["07"]["lot_id"],
                    target=[v["event"] for v in lookup(report, tender, "07")],
                    sibling=[v["event"] for v in lookup(report, tender, "2")])
    if n == 6:
        return dict(sequence=event["sequence"], previous=event["predecessor"],
                    previous_sequence=observed[0]["sequence"])
    if n == 7:
        return dict(issued=event["issued_on"], received=receipt["observed_at"])
    if n == 8:
        url = receipt.get("url")
        return dict(attachment=url, linked=cited and listing["row"].endswith(" | " + url))
    if n == 9:
        return dict(deadline=lot.get("deadline"), chain=chain)
    if n == 10:
        return dict(opening=lot["opening"], fields=names, deadline=lot["deadline"])
    if n == 11:
        return dict(emd=lot["emd"], prior=change["before"], currency=change.get("currency"),
                    cited=cited and change["raw"].endswith("INR 10000 | INR 12000"))
    if n == 12:
        return dict(grade=lot["specification"], clause=change["evidence"].get("citation"),
                    prior=change["before"])
    if n == 13:
        return dict(old=change["before"], new=change["after"])
    if n == 14:
        current = lot["extra"].get("current_boq")
        selected = [d["url"] for d in tree["documents"] if d["lot"] == "2" and d["id"] == current]
        return dict(current=current, url=selected[0] if len(selected) == 1 else None, prior=change["before"])
    if n == 15:
        return dict(status=event["status"], fields=[c["field"] for c in event.get("changes", [])]
                    if "changes" in event else None, chain=chain, deadline=lot["deadline"])
    if n == 16:
        initial, replacement = history(tree, "2")
        return dict(previous=replacement["before"]["deadline"], original=initial["after"]["deadline"],
                    predecessor=replacement["predecessor"])
    if n == 17:
        return dict(new=change["after"], amendment=change.get("event"),
                    linked=cited and change.get("event") == lot["history"][-1]["event"])
    if n == 18:
        return dict(page=change["page"], clause=change["clause"], cited=cited)
    if n == 19:
        return dict(current=invite["current_sources"]["2"].get("deadline"),
                    supersedes=event["supersedes"], deadline=lot["deadline"])
    if n == 20:
        return dict(native=event["native"], issued=event["issued_on"], cited=cited)
    if n == 21:
        return dict(conflict=event.get("review"), listing=listing["effective_on"], order=event["effective_on"],
                    status=event["status"], deadline=lot["deadline"])
    if n == 22:
        return dict(siblings=[lots[k]["deadline"] for k in ("1", "07")], edited=edited,
                    intact=all(lots[k]["history"][0]["after"]["deadline"] == lots[k]["deadline"]
                               for k in ("1", "07")))
    if n == 23:
        return dict(review=event.get("review"), unresolved="lot" not in event, edits=edited)
    if n == 24:
        return dict(summary=event.get("summary"), deadline=lot["deadline"])
    if n == 25:
        return dict(lots=[[k, v["specification"], v.get("emd"), v["deadline"]] for k, v in lots.items()],
                    history=[e["event"] for e in lot["history"]])
    if n == 26:
        return dict(minutes=event["delay_minutes"], delay_seconds=event["delay_seconds"], visible=listing["visible_at"],
                    received=listing["receipt"]["observed_at"])
    raise ValueError("Unknown example")


def verify(n, report, lookup=changes_for):
    actual = facts(n, report, lookup)
    if actual != EXPECTED[n]:
        wrong = [k for k, v in EXPECTED[n].items() if actual.get(k) != v]
        raise AssertionError("Incorrect " + ", ".join(wrong))
