"""Expected public example facts. These are independent of the schedule evaluator."""


EXPECTED = {
    1: {"events": ["published"], "notice": "Invitation to submit bids"},
    2: {"milestones": ["closing", "bid_opening"], "bid_type": "Technical bids opened"},
    3: {"clarification": "Bidder questions answered in Annex A"},
    4: {"predecessor": "notice", "from": "2026-05-06T12:00:00Z", "to": "2026-05-13T12:00:00Z"},
    5: {"status": "cancelled", "origin": "declared", "issuer_order": "order", "cited": True},
    6: {"scope": "package", "lots": ["N", "S"], "statuses": ["withdrawn", "withdrawn"]},
    7: {"rounds": ["I", "II"], "previous_event": "ended", "distinct_and_linked": True},
    8: {"status": "awarded", "award": "Signed order W-03", "amount": "INR 42,010.00", "cited": True},
    9: {"native": "Tender under review", "status": "under_review"},
    10: {"status": "elapsed", "origin": "inferred", "at": "2026-05-09T15:00:00Z"},
    11: {"effective": "2026-04-03T09:00:00Z", "seen": "2026-04-04T10:00:00Z"},
    12: {"first_seen": "2026-04-04T10:00:00Z", "observations": 2},
    13: {"ids": ["notice", "A", "B"], "ties": ["2026-04-10T12:00:00Z"] * 2},
    14: {"ids": ["notice", "corr-I", "corr-II"], "supersedes": "corr-I"},
    15: {"original": "INR 42,010.00", "current": "INR 42,100.00", "corrects": "decision"},
    16: {"amendments": 1, "observations": 3},
    17: {"revisions": ["2026-05-10T12:00:00Z", "2026-05-14T12:00:00Z"],
         "current": "2026-05-14T12:00:00Z"},
    18: {"status": "open", "reopened": True, "deadline": "2026-05-13T12:00:00Z"},
    19: {"milestones": [["closing", "2026-05-06T12:00:00Z"],
                        ["bid_opening", "2026-05-06T14:00:00Z"]]},
    20: {"status": "closed", "award_state": "unknown", "award": None},
    21: {"status": "unknown", "native": "Stage Q-4"},
    22: {"status": "elapsed", "origin": "inferred", "events": ["published"]},
    23: {"status": "conflict", "origin": "held", "award": None, "review": True,
         "support": ["order", "rumour"], "cited": True},
    24: {"evidence": "change", "effective": "2026-04-03T09:00:00Z", "cited": True},
    25: {"chain": ["notice", "one", "two"], "deadline": "2026-05-14T12:00:00Z"},
    26: {"status": "cancelled", "conflict": ["issuer", "bulletin"], "review": True},
}


def _linked(report, claim):
    events = [e for e in report["timeline"] if e["id"] == claim["id"]]
    if len(events) != 1 or events[0]["evidence"] != claim.get("evidence"):
        return False
    event = events[0]
    return any(obs["observation_id"] in event["observation_ids"]
               and obs["fields"]["extra_assertion"]["evidence"] == claim["evidence"]
               and obs["metadata"]["sha256"] == claim["evidence"]["sha256"]
               and obs["metadata"]["url"] == claim["evidence"]["url"]
               for obs in report["observations"])


def facts(n, report):
    events = report["timeline"]
    types = [e["kind"] for e in events]
    ids = [e["id"] for e in events]
    rounds = report["rounds"]
    lots = rounds[-1]["lots"]
    lot = lots["N"]
    status, origin = lot["status"], lot.get("origin")
    support = lot["explanation"]
    cited = bool(support) and all(_linked(report, e) for e in support)
    last = events[-1] if events else {}
    if n == 1:
        return dict(events=types, notice=last.get("assertion"))
    if n == 2:
        return dict(milestones=types[1:], bid_type=last.get("assertion"))
    if n == 3:
        return dict(clarification=last.get("assertion") if last.get("kind") == "clarification" else None)
    if n == 4:
        return {"predecessor": last.get("predecessor"), "from": last.get("previous_deadline"),
                "to": last.get("deadline")}
    if n == 5:
        return dict(status=status, origin=origin, issuer_order=support[0]["id"], cited=cited)
    if n == 6:
        return dict(scope=last.get("scope"), lots=last["lots"],
                    statuses=[v["status"] for v in lots.values()])
    if n == 7:
        link = last.get("predecessor_tender_id")
        return dict(rounds=[r["round"] for r in rounds], previous_event=last.get("predecessor"),
                    distinct_and_linked=link == rounds[0]["tender_id"] != last["tender_id"])
    if n == 8:
        award = lot["award"]
        return dict(status=status, award=award["signed_award"], amount=award["amount"],
                    cited=cited and _linked(report, award["source"]))
    if n in (9, 21):
        return dict(native=last.get("native_state"), status=status)
    if n == 10:
        return dict(status=status, origin=origin, at=report["as_of"])
    if n == 11:
        return dict(effective=last["effective_at"], seen=last["observed_at"])
    if n == 12:
        return dict(first_seen=last.get("observed_at"), observations=len(last["observation_ids"]))
    if n == 13:
        return dict(ids=ids, ties=[e["effective_at"] for e in events[1:]])
    if n == 14:
        return dict(ids=ids, supersedes=last.get("supersedes"))
    if n == 15:
        return dict(original=events[-2]["amount"], current=lot["award"]["amount"],
                    corrects=last.get("predecessor"))
    if n == 16:
        return dict(amendments=types.count("extension"), observations=len(last["observation_ids"]))
    if n == 17:
        return dict(revisions=[e["deadline"] for e in events if e["kind"] == "extension"],
                    current=lot["deadline"])
    if n == 18:
        return dict(status=status, reopened=lot.get("reopened"), deadline=lot["deadline"])
    if n == 19:
        return dict(milestones=[[e["kind"], e["effective_at"]] for e in events[1:]])
    if n == 20:
        return dict(status=status, award_state=lot["award_state"], award=lot["award"])
    if n == 22:
        return dict(status=status, origin=lot.get("origin"), events=types)
    if n == 23:
        return dict(status=status, origin=origin, award=lot["award"], review=lot["review_required"],
                    support=[e["id"] for e in support], cited=cited)
    if n == 24:
        return dict(evidence=support[0]["id"], effective=support[0]["effective_at"], cited=cited)
    if n == 25:
        return dict(chain=lot.get("deadline_chain"), deadline=lot["deadline"])
    if n == 26:
        row, = lot["discrepancies"]
        return dict(status=status, conflict=[row["supporting"]["source_id"],
                                             row["other"].get("source_id")],
                    review=lot["review_required"])
    raise ValueError("Unknown example")


def verify(n, report):
    actual = facts(n, report)
    if actual != EXPECTED[n]:
        wrong = [key for key in EXPECTED[n] if actual.get(key) != EXPECTED[n][key]]
        raise AssertionError("Incorrect " + ", ".join(wrong))
