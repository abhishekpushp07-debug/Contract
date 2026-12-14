"""R37 cross-checks through existing offline modules (milestones projector, indexing archive replay)."""
from linking.fixtures import invitation, request
from milestones import apply_schedule_change


def milestone_lots():
    """R37 Replay the archive's two NIT-04 group 02 corrigenda through milestones; return per-lot dates."""
    notice = invitation("NIT-04/2026-27", ("01", "02"), buyer="bsbccl", tenant="bihar",
                        issued_on="2026-05-04", deadline="2026-06-10T15:00")
    event = dict(invitation=notice, orders=[], as_of="2026-06-14T17:30", known_at="2026-06-14T12:00:00Z")
    for native, prior, day, old, new in (("C1", "original", "2026-05-26", 10, 15), ("C2", "C1", "2026-06-13", 15, 22)):
        rows = [dict(label="Last Date for Submission", replaces=prior, before=f"2026-06-{old}T15:00",
                     value=f"2026-06-{new}T15:00", citation="Page 1, item 1")]
        if native == "C2":
            rows.append(dict(label="Technical opening", value="2026-06-23T15:00", citation="Page 1, item 2"))
        at = day + "T12:00:00Z"
        order = request(notice, ["02"], native=native, issued_on=day, observed_at=at,
                        payload=dict(changes=rows), citation="Schedule on page 1")["amendment"]
        event["orders"].append(dict(amendment=order, review=dict(by="reader", citation="Order " + native, at=at,
                                                                 body_sha256=order["body_sha256"], signed=False)))
    lots = apply_schedule_change(event)["lots"]
    return {lot: {"submission": [h["reading"]["raw"] for h in lots[lot]["submission_close"]["history"]],
                  "technical_opening": (lots[lot]["technical_opening"]["effective"] or {}).get("raw")}
            for lot in ("01", "02")}
